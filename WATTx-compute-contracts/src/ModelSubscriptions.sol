// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IERC20M {
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function balanceOf(address a) external view returns (uint256);
    function decimals() external view returns (uint8);
}

interface IWPOL {
    function deposit() external payable;
}

interface IPriceFeed {
    function decimals() external view returns (uint8);
    function latestRoundData() external view returns (uint80 roundId, int256 answer, uint256 startedAt, uint256 updatedAt, uint80 answeredInRound);
}

/**
 * @title ModelSubscriptions
 * @notice GH0ST_B0Y EV-LLM: a monthly subscription to one model, priced in US dollars and
 *         paid in a stablecoin or another listed coin. Compute hosts are paid in the coin
 *         the subscriber paid with.
 *
 * Rules the contract enforces (nobody has to be trusted for these):
 *  - Price: the amount charged is computed on-chain from Chainlink's USD price for the
 *    coin, so nobody can pay less than the plan's dollar price. Stale, zero or incomplete
 *    price rounds are refused. The dollar price changes only through a public 7-day timelock.
 *  - Coins: a coin (and its price feed) can only be added through the 7-day timelock.
 *    The owner can switch a coin off immediately, never redirect money already paid.
 *  - A paid subscription is an on-chain fact: activeUntil(user, model). It can't be revoked.
 *  - At least MIN_PROVIDER_BPS (70%) of every payment is reserved for hosts. Revenue is
 *    booked to the 30-day epochs a subscription covers, per coin.
 *  - Host payouts per epoch and coin are a Merkle root of (host, amount) computed from served,
 *    audited work and posted by the reporter (the oracle). The root can't exceed that epoch's
 *    host pool; a guardian can veto it during a 2-day window; then hosts claim directly.
 *    Unclaimed or unassigned host money rolls into a later epoch's host pool. It never
 *    returns to the owner.
 *
 * Native POL is wrapped to WPOL; hosts are paid WPOL for those payments.
 */
contract ModelSubscriptions {
    // ── constants ────────────────────────────────────────────────────────────
    uint256 public constant EPOCH = 30 days;
    uint256 public constant TIMELOCK = 7 days;
    uint256 public constant CHALLENGE_WINDOW = 2 days;
    uint256 public constant ROOT_GRACE = 30 days;
    uint256 public constant CLAIM_WINDOW = 180 days;
    uint16 public constant MIN_PROVIDER_BPS = 7000;
    uint8 public constant MAX_PERIODS = 12;
    uint8 public constant USD_DECIMALS = 8;             // usdPrice is in 1e-8 dollars
    uint256 public constant MAX_USD_PRICE = 1000e8;      // sanity cap per period

    address public immutable wpol;
    uint256 public immutable genesis;

    // ── roles ────────────────────────────────────────────────────────────────
    address public owner;
    address public reporter;
    address public guardian;
    address public treasury;

    // ── pricing + shares (timelocked) ────────────────────────────────────────
    uint256 public usdPrice;            // per model per 30-day period, 8 decimals ($5 = 5e8)
    uint16 public providerBps;
    struct PendingParams { uint256 usdPrice; uint16 providerBps; uint64 eta; }
    PendingParams public pendingParams;

    // ── coins (adding is timelocked) ─────────────────────────────────────────
    struct Coin { address feed; uint32 maxAge; uint8 decimals; uint8 feedDecimals; bool active; }
    struct PendingCoin { address feed; uint32 maxAge; uint64 eta; }
    mapping(address => Coin) public coins;
    mapping(address => PendingCoin) public pendingCoins;

    // ── models ───────────────────────────────────────────────────────────────
    mapping(uint32 => bool) public modelActive;

    // ── subscriptions ────────────────────────────────────────────────────────
    mapping(address => mapping(uint32 => uint64)) public activeUntil;

    // ── per-epoch, per-coin accounting ───────────────────────────────────────
    struct Pool {
        uint128 providerPool;
        uint128 treasuryAmt;
        uint128 rootTotal;
        uint128 claimed;
        bytes32 root;
        uint64 rootPostedAt;
        bool closed;
        bool settled;
    }
    mapping(uint256 => mapping(address => Pool)) public pools;
    mapping(uint256 => mapping(address => mapping(address => bool))) public hasClaimed;
    mapping(address => uint256) public treasuryOwed;

    uint256 private _lock = 1;

    // ── events ───────────────────────────────────────────────────────────────
    event Subscribed(address indexed user, uint32 indexed modelId, address indexed coin, uint8 periods,
                     uint256 paid, uint256 usdValue, uint64 activeUntil, uint256 firstEpoch);
    event ModelSet(uint32 indexed modelId, string name, bool active);
    event CoinProposed(address indexed coin, address feed, uint32 maxAge, uint64 eta);
    event CoinApplied(address indexed coin, address feed, uint32 maxAge);
    event CoinDisabled(address indexed coin);
    event ParamsProposed(uint256 usdPrice, uint16 providerBps, uint64 eta);
    event ParamsApplied(uint256 usdPrice, uint16 providerBps);
    event EpochClosed(uint256 indexed epoch, address indexed coin, uint256 toTreasury);
    event RootPosted(uint256 indexed epoch, address indexed coin, bytes32 root, uint256 total);
    event RootVetoed(uint256 indexed epoch, address indexed coin, bytes32 root);
    event Claimed(uint256 indexed epoch, address indexed coin, address indexed host, uint256 amount);
    event RolledForward(uint256 indexed fromEpoch, uint256 indexed toEpoch, address indexed coin, uint256 amount);
    event TreasuryWithdrawn(address indexed coin, address to, uint256 amount);
    event RoleChanged(bytes32 indexed role, address indexed account);

    error NotOwner();
    error NotReporter();
    error NotGuardian();
    error BadArgs();
    error CoinInactive();
    error ModelInactive();
    error BadPrice();
    error AboveMax();
    error TooEarly();
    error AlreadyDone();
    error RootTooLarge();
    error BadProof();
    error TransferFailed();
    error Reentrant();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier nonReentrant() { if (_lock != 1) revert Reentrant(); _lock = 2; _; _lock = 1; }

    /// Launch coins (with their feeds) are set here without the timelock; later additions are timelocked.
    constructor(address wpol_, address owner_, address reporter_, address guardian_, address treasury_,
                uint256 usdPrice_, uint16 providerBps_,
                address[] memory coins_, address[] memory feeds_, uint32[] memory maxAges_) {
        if (wpol_ == address(0) || owner_ == address(0) || treasury_ == address(0)) revert BadArgs();
        if (coins_.length != feeds_.length || coins_.length != maxAges_.length) revert BadArgs();
        _checkParams(usdPrice_, providerBps_);
        wpol = wpol_;
        genesis = block.timestamp;
        owner = owner_;
        reporter = reporter_;
        guardian = guardian_;
        treasury = treasury_;
        usdPrice = usdPrice_;
        providerBps = providerBps_;
        for (uint256 i; i < coins_.length; ++i) _setCoin(coins_[i], feeds_[i], maxAges_[i]);
    }

    // ── views ────────────────────────────────────────────────────────────────
    function currentEpoch() public view returns (uint256) { return (block.timestamp - genesis) / EPOCH; }
    function epochEnd(uint256 e) public view returns (uint256) { return genesis + (e + 1) * EPOCH; }
    function isActive(address user, uint32 modelId) external view returns (bool) {
        return activeUntil[user][modelId] > block.timestamp;
    }
    function rootFinal(uint256 e, address coin) public view returns (bool) {
        Pool storage p = pools[e][coin];
        return p.root != bytes32(0) && block.timestamp >= p.rootPostedAt + CHALLENGE_WINDOW;
    }

    /// Amount of `coin` (its own decimals) that pays for `periods` months, rounded up.
    function quote(address coin, uint8 periods) public view returns (uint256 amount, uint256 usdValue) {
        Coin memory c = coins[coin];
        if (!c.active) revert CoinInactive();
        (uint80 roundId, int256 answer,, uint256 updatedAt, uint80 answeredInRound) = IPriceFeed(c.feed).latestRoundData();
        if (answer <= 0 || updatedAt == 0 || answeredInRound < roundId || block.timestamp - updatedAt > c.maxAge) revert BadPrice();
        usdValue = usdPrice * periods;
        // amount = usdValue/1e8 dollars ÷ (answer/10^feedDecimals dollars per coin) × 10^decimals
        uint256 num = usdValue * (10 ** c.decimals) * (10 ** c.feedDecimals);
        uint256 den = uint256(answer) * (10 ** USD_DECIMALS);
        amount = (num + den - 1) / den;
    }

    // ── subscribe ────────────────────────────────────────────────────────────
    /// Pay with an ERC-20. `maxAmount` caps what is pulled if the price moves before the tx lands.
    function subscribe(address coin, uint32 modelId, uint8 periods, uint256 maxAmount) external nonReentrant {
        (uint256 amount, uint256 usdValue) = _start(coin, modelId, periods);
        if (amount > maxAmount) revert AboveMax();
        _pull(coin, msg.sender, amount);
        _finish(coin, modelId, periods, amount, usdValue);
    }

    /// Pay with native POL; it's wrapped to WPOL. Any excess is refunded.
    function subscribeNative(uint32 modelId, uint8 periods) external payable nonReentrant {
        (uint256 amount, uint256 usdValue) = _start(wpol, modelId, periods);
        if (msg.value < amount) revert AboveMax();
        IWPOL(wpol).deposit{value: amount}();
        _finish(wpol, modelId, periods, amount, usdValue);
        uint256 refund = msg.value - amount;
        if (refund > 0) {
            (bool ok,) = msg.sender.call{value: refund}("");
            if (!ok) revert TransferFailed();
        }
    }

    function _start(address coin, uint32 modelId, uint8 periods) private view returns (uint256, uint256) {
        if (!modelActive[modelId]) revert ModelInactive();
        if (periods == 0 || periods > MAX_PERIODS) revert BadArgs();
        return quote(coin, periods);
    }

    function _finish(address coin, uint32 modelId, uint8 periods, uint256 amount, uint256 usdValue) private {
        uint256 first = currentEpoch();
        uint256 per = amount / periods;
        for (uint256 i; i < periods; ++i) {
            uint256 part = i == 0 ? per + (amount - per * periods) : per; // remainder to the first month
            uint128 prov = uint128(part * providerBps / 10_000);
            Pool storage p = pools[first + i][coin];
            p.providerPool += prov;
            p.treasuryAmt += uint128(part) - prov;
        }
        uint64 cur = activeUntil[msg.sender][modelId];
        uint64 base = cur > block.timestamp ? cur : uint64(block.timestamp);
        uint64 until = base + uint64(EPOCH) * periods;
        activeUntil[msg.sender][modelId] = until;
        emit Subscribed(msg.sender, modelId, coin, periods, amount, usdValue, until, first);
    }

    // ── epoch lifecycle ──────────────────────────────────────────────────────
    function closeEpoch(uint256 e, address coin) external {
        if (block.timestamp < epochEnd(e)) revert TooEarly();
        Pool storage p = pools[e][coin];
        if (p.closed) revert AlreadyDone();
        p.closed = true;
        treasuryOwed[coin] += p.treasuryAmt;
        emit EpochClosed(e, coin, p.treasuryAmt);
    }

    function postRoot(uint256 e, address coin, bytes32 root, uint256 total) external {
        if (msg.sender != reporter) revert NotReporter();
        if (block.timestamp < epochEnd(e)) revert TooEarly();
        Pool storage p = pools[e][coin];
        if (p.root != bytes32(0) || p.settled) revert AlreadyDone();
        if (root == bytes32(0) || total == 0) revert BadArgs();
        if (total > p.providerPool) revert RootTooLarge();
        p.root = root;
        p.rootTotal = uint128(total);
        p.rootPostedAt = uint64(block.timestamp);
        emit RootPosted(e, coin, root, total);
    }

    function vetoRoot(uint256 e, address coin) external {
        if (msg.sender != guardian) revert NotGuardian();
        Pool storage p = pools[e][coin];
        if (p.root == bytes32(0) || rootFinal(e, coin)) revert AlreadyDone();
        emit RootVetoed(e, coin, p.root);
        p.root = bytes32(0);
        p.rootTotal = 0;
        p.rootPostedAt = 0;
    }

    /// Leaf = keccak256(bytes.concat(keccak256(abi.encode(e, coin, host, amount)))).
    function claim(uint256 e, address coin, address host, uint256 amount, bytes32[] calldata proof) external nonReentrant {
        Pool storage p = pools[e][coin];
        if (!rootFinal(e, coin)) revert TooEarly();
        if (p.settled || block.timestamp > p.rootPostedAt + CHALLENGE_WINDOW + CLAIM_WINDOW) revert AlreadyDone();
        if (hasClaimed[e][coin][host]) revert AlreadyDone();
        bytes32 leaf = keccak256(bytes.concat(keccak256(abi.encode(e, coin, host, amount))));
        if (!_verify(proof, p.root, leaf)) revert BadProof();
        if (uint256(p.claimed) + amount > p.rootTotal) revert RootTooLarge();
        hasClaimed[e][coin][host] = true;
        p.claimed += uint128(amount);
        emit Claimed(e, coin, host, amount);
        _push(coin, host, amount);
    }

    function rollForward(uint256 e, address coin) external {
        Pool storage p = pools[e][coin];
        if (p.settled) revert AlreadyDone();
        uint256 cur = currentEpoch();
        if (e >= cur) revert TooEarly();
        if (p.root == bytes32(0)) {
            if (block.timestamp < epochEnd(e) + ROOT_GRACE) revert TooEarly();
        } else {
            if (block.timestamp <= p.rootPostedAt + CHALLENGE_WINDOW + CLAIM_WINDOW) revert TooEarly();
        }
        p.settled = true;
        uint128 left = p.providerPool - p.claimed;
        pools[cur][coin].providerPool += left;
        emit RolledForward(e, cur, coin, left);
    }

    function rollUnassigned(uint256 e, address coin) external {
        Pool storage p = pools[e][coin];
        if (!rootFinal(e, coin) || p.settled) revert TooEarly();
        uint128 spare = p.providerPool - p.rootTotal;
        if (spare == 0) revert AlreadyDone();
        p.providerPool = p.rootTotal;
        uint256 cur = currentEpoch();
        pools[cur][coin].providerPool += spare;
        emit RolledForward(e, cur, coin, spare);
    }

    function withdrawTreasury(address coin) external nonReentrant {
        uint256 amt = treasuryOwed[coin];
        if (amt == 0) revert AlreadyDone();
        treasuryOwed[coin] = 0;
        emit TreasuryWithdrawn(coin, treasury, amt);
        _push(coin, treasury, amt);
    }

    // ── governance ───────────────────────────────────────────────────────────
    /// Models carry no price of their own, so listing one needs no timelock.
    function setModel(uint32 modelId, string calldata name, bool active) external onlyOwner {
        if (modelId == 0) revert BadArgs();
        modelActive[modelId] = active;
        emit ModelSet(modelId, name, active);
    }

    function proposeCoin(address coin, address feed, uint32 maxAge) external onlyOwner {
        if (coin == address(0) || feed == address(0) || maxAge == 0) revert BadArgs();
        uint64 eta = uint64(block.timestamp + TIMELOCK);
        pendingCoins[coin] = PendingCoin(feed, maxAge, eta);
        emit CoinProposed(coin, feed, maxAge, eta);
    }

    function applyCoin(address coin) external {
        PendingCoin memory pc = pendingCoins[coin];
        if (pc.eta == 0) revert BadArgs();
        if (block.timestamp < pc.eta) revert TooEarly();
        delete pendingCoins[coin];
        _setCoin(coin, pc.feed, pc.maxAge);
    }

    function disableCoin(address coin) external onlyOwner {
        coins[coin].active = false;
        emit CoinDisabled(coin);
    }

    function proposeParams(uint256 usdPrice_, uint16 providerBps_) external onlyOwner {
        _checkParams(usdPrice_, providerBps_);
        uint64 eta = uint64(block.timestamp + TIMELOCK);
        pendingParams = PendingParams(usdPrice_, providerBps_, eta);
        emit ParamsProposed(usdPrice_, providerBps_, eta);
    }

    function applyParams() external {
        PendingParams memory pp = pendingParams;
        if (pp.eta == 0) revert BadArgs();
        if (block.timestamp < pp.eta) revert TooEarly();
        usdPrice = pp.usdPrice;
        providerBps = pp.providerBps;
        delete pendingParams;
        emit ParamsApplied(pp.usdPrice, pp.providerBps);
    }

    function setReporter(address a) external onlyOwner { reporter = a; emit RoleChanged("reporter", a); }
    function setGuardian(address a) external onlyOwner { guardian = a; emit RoleChanged("guardian", a); }
    function setTreasury(address a) external onlyOwner { if (a == address(0)) revert BadArgs(); treasury = a; emit RoleChanged("treasury", a); }
    function transferOwnership(address a) external onlyOwner { if (a == address(0)) revert BadArgs(); owner = a; emit RoleChanged("owner", a); }

    // ── internals ────────────────────────────────────────────────────────────
    function _setCoin(address coin, address feed, uint32 maxAge) private {
        if (coin == address(0) || feed == address(0) || maxAge == 0) revert BadArgs();
        uint8 d = IERC20M(coin).decimals();
        uint8 fd = IPriceFeed(feed).decimals();
        if (d > 24 || fd > 18) revert BadArgs();
        coins[coin] = Coin(feed, maxAge, d, fd, true);
        emit CoinApplied(coin, feed, maxAge);
    }

    function _checkParams(uint256 price, uint16 p) private pure {
        if (price == 0 || price > MAX_USD_PRICE || p < MIN_PROVIDER_BPS || p > 10_000) revert BadArgs();
    }

    function _verify(bytes32[] calldata proof, bytes32 root, bytes32 leaf) private pure returns (bool) {
        bytes32 h = leaf;
        for (uint256 i; i < proof.length; ++i) {
            bytes32 x = proof[i];
            h = h < x ? keccak256(abi.encodePacked(h, x)) : keccak256(abi.encodePacked(x, h));
        }
        return h == root;
    }

    function _pull(address coin, address from, uint256 amt) private {
        uint256 before = IERC20M(coin).balanceOf(address(this));
        (bool ok, bytes memory r) = coin.call(abi.encodeCall(IERC20M.transferFrom, (from, address(this), amt)));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TransferFailed();
        if (IERC20M(coin).balanceOf(address(this)) - before != amt) revert TransferFailed();
    }

    function _push(address coin, address to, uint256 amt) private {
        (bool ok, bytes memory r) = coin.call(abi.encodeCall(IERC20M.transfer, (to, amt)));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TransferFailed();
    }
}
