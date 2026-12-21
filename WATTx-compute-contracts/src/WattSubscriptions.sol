// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IERC20Like {
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function balanceOf(address a) external view returns (uint256);
}

/**
 * @title WattSubscriptions
 * @notice GH0ST_B0Y EV-LLM subscriptions paid in WATT, with the revenue shared out
 *         to the people whose hardware actually serves the models.
 *
 * Fairness rules, enforced by the contract rather than promised by an operator:
 *  - A subscription is a plain on-chain fact: `activeUntil(user)`. Anyone (the
 *    oracle, a node, the user) can check it; nobody can revoke a paid period.
 *  - Plan prices and revenue shares only change through a public 7-day timelock,
 *    and a change never touches money already paid in.
 *  - At least MIN_PROVIDER_BPS (70%) of every payment is reserved for compute
 *    hosts. The owner has no function that can move that reserve anywhere else.
 *  - Revenue is booked to the 30-day epochs the subscription actually covers, so a
 *    12-month payment pays hosts over the 12 months they serve it, not up front.
 *  - Host payouts per epoch are a Merkle root of (host, amount) computed from
 *    served work; the contract caps the root at that epoch's host pool. A guardian
 *    can veto a bad root during a challenge window; after that hosts claim
 *    directly. Unclaimed or unassigned WATT rolls forward into the next open
 *    epoch's host pool — it never returns to the owner.
 *  - Part of each payment can be burned (bounded by MAX_BURN_BPS); the rest is
 *    a treasury share for running the oracle network.
 */
contract WattSubscriptions {
    // ── constants ────────────────────────────────────────────────────────────
    uint256 public constant EPOCH = 30 days;
    uint256 public constant TIMELOCK = 7 days;
    uint256 public constant CHALLENGE_WINDOW = 2 days;
    uint256 public constant ROOT_GRACE = 30 days;      // after an epoch ends, time to post its root
    uint256 public constant CLAIM_WINDOW = 180 days;   // after a root finalizes, time to claim
    uint16 public constant MIN_PROVIDER_BPS = 7000;
    uint16 public constant MAX_BURN_BPS = 2000;
    uint8 public constant MAX_PERIODS = 12;
    address public constant BURN = 0x000000000000000000000000000000000000dEaD;

    IERC20Like public immutable token;
    uint256 public immutable genesis;

    // ── roles ────────────────────────────────────────────────────────────────
    address public owner;
    address public reporter;   // posts per-epoch payout roots (the oracle)
    address public guardian;   // may veto a root during its challenge window
    address public treasury;

    // ── plans + shares ───────────────────────────────────────────────────────
    struct Plan { uint128 price; bool active; }          // price in token wei per 30-day period
    struct PendingPlan { uint128 price; bool active; uint64 eta; }
    mapping(uint8 => Plan) public plans;
    mapping(uint8 => PendingPlan) public pendingPlans;

    uint16 public providerBps;
    uint16 public burnBps;
    struct PendingShares { uint16 providerBps; uint16 burnBps; uint64 eta; }
    PendingShares public pendingShares;

    // ── subscriptions ────────────────────────────────────────────────────────
    mapping(address => uint64) public activeUntil;
    mapping(address => uint8) public planOf;

    // ── epoch accounting ─────────────────────────────────────────────────────
    struct Epoch {
        uint128 providerPool;   // WATT reserved for hosts in this epoch
        uint128 burnAmt;        // released when the epoch is closed
        uint128 treasuryAmt;    // released when the epoch is closed
        uint128 rootTotal;      // sum of the posted root
        uint128 claimed;
        bytes32 root;
        uint64 rootPostedAt;
        bool closed;            // burn + treasury released
        bool settled;           // leftover rolled forward (or swept)
    }
    mapping(uint256 => Epoch) public epochs;
    mapping(uint256 => mapping(address => bool)) public hasClaimed;
    uint256 public treasuryOwed;

    uint256 private _lock = 1;

    // ── events ───────────────────────────────────────────────────────────────
    event Subscribed(address indexed user, uint8 indexed planId, uint8 periods, uint256 paid, uint64 activeUntil, uint256 firstEpoch);
    event PlanProposed(uint8 indexed planId, uint128 price, bool active, uint64 eta);
    event PlanApplied(uint8 indexed planId, uint128 price, bool active);
    event SharesProposed(uint16 providerBps, uint16 burnBps, uint64 eta);
    event SharesApplied(uint16 providerBps, uint16 burnBps);
    event EpochClosed(uint256 indexed epoch, uint256 burned, uint256 toTreasury);
    event RootPosted(uint256 indexed epoch, bytes32 root, uint256 total);
    event RootVetoed(uint256 indexed epoch, bytes32 root);
    event Claimed(uint256 indexed epoch, address indexed host, uint256 amount);
    event RolledForward(uint256 indexed fromEpoch, uint256 indexed toEpoch, uint256 amount);
    event TreasuryWithdrawn(address indexed to, uint256 amount);
    event RoleChanged(bytes32 indexed role, address indexed account);

    error NotOwner();
    error NotReporter();
    error NotGuardian();
    error BadArgs();
    error PlanInactive();
    error PriceAboveMax();
    error TooEarly();
    error AlreadyDone();
    error RootTooLarge();
    error BadProof();
    error TransferFailed();
    error Reentrant();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier nonReentrant() { if (_lock != 1) revert Reentrant(); _lock = 2; _; _lock = 1; }

    constructor(address token_, address owner_, address reporter_, address guardian_, address treasury_,
                uint16 providerBps_, uint16 burnBps_, uint128[] memory initialPrices) {
        if (token_ == address(0) || owner_ == address(0) || treasury_ == address(0)) revert BadArgs();
        _checkShares(providerBps_, burnBps_);
        token = IERC20Like(token_);
        genesis = block.timestamp;
        owner = owner_;
        reporter = reporter_;
        guardian = guardian_;
        treasury = treasury_;
        providerBps = providerBps_;
        burnBps = burnBps_;
        // Launch plans (ids 1..n) without waiting out the timelock; every later change is timelocked.
        for (uint256 i; i < initialPrices.length; ++i) {
            plans[uint8(i + 1)] = Plan(initialPrices[i], initialPrices[i] > 0);
            emit PlanApplied(uint8(i + 1), initialPrices[i], initialPrices[i] > 0);
        }
    }

    // ── views ────────────────────────────────────────────────────────────────
    function currentEpoch() public view returns (uint256) { return (block.timestamp - genesis) / EPOCH; }
    function epochEnd(uint256 e) public view returns (uint256) { return genesis + (e + 1) * EPOCH; }
    function isActive(address user) external view returns (bool) { return activeUntil[user] > block.timestamp; }
    function rootFinal(uint256 e) public view returns (bool) {
        Epoch storage ep = epochs[e];
        return ep.root != bytes32(0) && block.timestamp >= ep.rootPostedAt + CHALLENGE_WINDOW;
    }

    // ── subscribe ────────────────────────────────────────────────────────────
    /// @param maxPricePerPeriod guards against a plan price change landing between quote and tx.
    function subscribe(uint8 planId, uint8 periods, uint256 maxPricePerPeriod) external nonReentrant {
        Plan memory p = plans[planId];
        if (!p.active || p.price == 0) revert PlanInactive();
        if (periods == 0 || periods > MAX_PERIODS) revert BadArgs();
        if (p.price > maxPricePerPeriod) revert PriceAboveMax();

        uint256 total = uint256(p.price) * periods;
        uint256 first = currentEpoch();
        uint128 prov = uint128(uint256(p.price) * providerBps / 10_000);
        uint128 burnA = uint128(uint256(p.price) * burnBps / 10_000);
        uint128 tres = p.price - prov - burnA;
        for (uint256 i; i < periods; ++i) {
            Epoch storage ep = epochs[first + i];
            ep.providerPool += prov;
            ep.burnAmt += burnA;
            ep.treasuryAmt += tres;
        }

        uint64 base = activeUntil[msg.sender] > block.timestamp ? activeUntil[msg.sender] : uint64(block.timestamp);
        uint64 until = base + uint64(EPOCH) * periods;
        activeUntil[msg.sender] = until;
        planOf[msg.sender] = planId;

        _pull(msg.sender, total);
        emit Subscribed(msg.sender, planId, periods, total, until, first);
    }

    // ── epoch lifecycle ──────────────────────────────────────────────────────
    /// Anyone: once an epoch has ended, burn its burn share and book its treasury share.
    function closeEpoch(uint256 e) external nonReentrant {
        if (block.timestamp < epochEnd(e)) revert TooEarly();
        Epoch storage ep = epochs[e];
        if (ep.closed) revert AlreadyDone();
        ep.closed = true;
        treasuryOwed += ep.treasuryAmt;
        uint256 b = ep.burnAmt;
        emit EpochClosed(e, b, ep.treasuryAmt);
        if (b > 0) _push(BURN, b);
    }

    /// Reporter: post the host payout root for an ended epoch. `total` may not exceed its pool.
    function postRoot(uint256 e, bytes32 root, uint256 total) external {
        if (msg.sender != reporter) revert NotReporter();
        if (block.timestamp < epochEnd(e)) revert TooEarly();
        Epoch storage ep = epochs[e];
        if (ep.root != bytes32(0) || ep.settled) revert AlreadyDone();
        if (root == bytes32(0) || total == 0) revert BadArgs();
        if (total > ep.providerPool) revert RootTooLarge();
        ep.root = root;
        ep.rootTotal = uint128(total);
        ep.rootPostedAt = uint64(block.timestamp);
        emit RootPosted(e, root, total);
    }

    /// Guardian: reject a root during its challenge window so the reporter can repost.
    function vetoRoot(uint256 e) external {
        if (msg.sender != guardian) revert NotGuardian();
        Epoch storage ep = epochs[e];
        if (ep.root == bytes32(0) || rootFinal(e)) revert AlreadyDone();
        emit RootVetoed(e, ep.root);
        ep.root = bytes32(0);
        ep.rootTotal = 0;
        ep.rootPostedAt = 0;
    }

    /// Host: claim this epoch's payout. Leaf = keccak256(bytes.concat(keccak256(abi.encode(e, host, amount)))).
    function claim(uint256 e, address host, uint256 amount, bytes32[] calldata proof) external nonReentrant {
        Epoch storage ep = epochs[e];
        if (!rootFinal(e)) revert TooEarly();
        if (ep.settled || block.timestamp > ep.rootPostedAt + CHALLENGE_WINDOW + CLAIM_WINDOW) revert AlreadyDone();
        if (hasClaimed[e][host]) revert AlreadyDone();
        bytes32 leaf = keccak256(bytes.concat(keccak256(abi.encode(e, host, amount))));
        if (!_verify(proof, ep.root, leaf)) revert BadProof();
        if (uint256(ep.claimed) + amount > ep.rootTotal) revert RootTooLarge();
        hasClaimed[e][host] = true;
        ep.claimed += uint128(amount);
        emit Claimed(e, host, amount);
        _push(host, amount);
    }

    /**
     * Anyone: move an epoch's unpaid host WATT into the current (open) epoch's pool.
     * Allowed when (a) no root was posted within ROOT_GRACE of the epoch's end, or
     * (b) the claim window of its root has passed. Leftover = pool − claimed.
     */
    function rollForward(uint256 e) external {
        Epoch storage ep = epochs[e];
        if (ep.settled) revert AlreadyDone();
        uint256 cur = currentEpoch();
        if (e >= cur) revert TooEarly();
        if (ep.root == bytes32(0)) {
            if (block.timestamp < epochEnd(e) + ROOT_GRACE) revert TooEarly();
        } else {
            if (block.timestamp <= ep.rootPostedAt + CHALLENGE_WINDOW + CLAIM_WINDOW) revert TooEarly();
        }
        ep.settled = true;
        uint128 left = ep.providerPool - ep.claimed;
        epochs[cur].providerPool += left;
        emit RolledForward(e, cur, left);
    }

    /// Unassigned part of a finalized root (pool − rootTotal) can roll forward right away.
    function rollUnassigned(uint256 e) external {
        Epoch storage ep = epochs[e];
        if (!rootFinal(e) || ep.settled) revert TooEarly();
        uint128 spare = ep.providerPool - ep.rootTotal;
        if (spare == 0) revert AlreadyDone();
        ep.providerPool = ep.rootTotal;
        uint256 cur = currentEpoch();
        epochs[cur].providerPool += spare;
        emit RolledForward(e, cur, spare);
    }

    // ── treasury ─────────────────────────────────────────────────────────────
    function withdrawTreasury() external nonReentrant {
        uint256 amt = treasuryOwed;
        if (amt == 0) revert AlreadyDone();
        treasuryOwed = 0;
        emit TreasuryWithdrawn(treasury, amt);
        _push(treasury, amt);
    }

    // ── timelocked governance ────────────────────────────────────────────────
    function proposePlan(uint8 planId, uint128 price, bool active) external onlyOwner {
        uint64 eta = uint64(block.timestamp + TIMELOCK);
        pendingPlans[planId] = PendingPlan(price, active, eta);
        emit PlanProposed(planId, price, active, eta);
    }

    function applyPlan(uint8 planId) external {
        PendingPlan memory pp = pendingPlans[planId];
        if (pp.eta == 0) revert BadArgs();
        if (block.timestamp < pp.eta) revert TooEarly();
        plans[planId] = Plan(pp.price, pp.active);
        delete pendingPlans[planId];
        emit PlanApplied(planId, pp.price, pp.active);
    }

    /// Owner may switch a plan OFF immediately (e.g. a mispriced plan); turning on/repricing is timelocked.
    function pausePlan(uint8 planId) external onlyOwner {
        plans[planId].active = false;
        emit PlanApplied(planId, plans[planId].price, false);
    }

    function proposeShares(uint16 providerBps_, uint16 burnBps_) external onlyOwner {
        _checkShares(providerBps_, burnBps_);
        uint64 eta = uint64(block.timestamp + TIMELOCK);
        pendingShares = PendingShares(providerBps_, burnBps_, eta);
        emit SharesProposed(providerBps_, burnBps_, eta);
    }

    function applyShares() external {
        PendingShares memory ps = pendingShares;
        if (ps.eta == 0) revert BadArgs();
        if (block.timestamp < ps.eta) revert TooEarly();
        providerBps = ps.providerBps;
        burnBps = ps.burnBps;
        delete pendingShares;
        emit SharesApplied(ps.providerBps, ps.burnBps);
    }

    function setReporter(address a) external onlyOwner { reporter = a; emit RoleChanged("reporter", a); }
    function setGuardian(address a) external onlyOwner { guardian = a; emit RoleChanged("guardian", a); }
    function setTreasury(address a) external onlyOwner { if (a == address(0)) revert BadArgs(); treasury = a; emit RoleChanged("treasury", a); }
    function transferOwnership(address a) external onlyOwner { if (a == address(0)) revert BadArgs(); owner = a; emit RoleChanged("owner", a); }

    // ── internals ────────────────────────────────────────────────────────────
    function _checkShares(uint16 p, uint16 b) private pure {
        if (p < MIN_PROVIDER_BPS || b > MAX_BURN_BPS || uint256(p) + b > 10_000) revert BadArgs();
    }

    function _verify(bytes32[] calldata proof, bytes32 root, bytes32 leaf) private pure returns (bool) {
        bytes32 h = leaf;
        for (uint256 i; i < proof.length; ++i) {
            bytes32 p = proof[i];
            h = h < p ? keccak256(abi.encodePacked(h, p)) : keccak256(abi.encodePacked(p, h));
        }
        return h == root;
    }

    function _pull(address from, uint256 amt) private {
        uint256 before = token.balanceOf(address(this));
        (bool ok, bytes memory r) = address(token).call(abi.encodeCall(IERC20Like.transferFrom, (from, address(this), amt)));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TransferFailed();
        if (token.balanceOf(address(this)) - before != amt) revert TransferFailed(); // no fee-on-transfer surprises
    }

    function _push(address to, uint256 amt) private {
        (bool ok, bytes memory r) = address(token).call(abi.encodeCall(IERC20Like.transfer, (to, amt)));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TransferFailed();
    }
}
