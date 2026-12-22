// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../src/ModelSubscriptions.sol";

contract MockFeed {
    int256 public answer; uint256 public updatedAt; uint8 public decimals = 8; uint80 public round = 1; uint80 public answeredIn = 1;
    function set(int256 a, uint256 t) external { answer = a; updatedAt = t; }
    function setRounds(uint80 r, uint80 ai) external { round = r; answeredIn = ai; }
    function latestRoundData() external view returns (uint80, int256, uint256, uint256, uint80) {
        return (round, answer, updatedAt, updatedAt, answeredIn);
    }
}

contract MockToken {
    uint8 public decimals; uint256 public feeBps;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    constructor(uint8 d) { decimals = d; }
    function setFee(uint256 f) external { feeBps = f; }
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a - a * feeBps / 10_000; return true;
    }
}

contract MockWPOL is MockToken(18) {
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}

/// Unit tests with mock tokens and feeds.
contract ModelSubscriptionsTest is Test {
    ModelSubscriptions subs;
    MockToken usdc; MockWPOL wpol; MockFeed usdcFeed; MockFeed polFeed;
    address owner = address(0xA11CE); address reporter = address(0xB0B); address guardian = address(0xC0DE);
    address treasury = address(0x7EA); address user = address(0x1234); address hostA = address(0xAAA1); address hostB = address(0xBBB2);
    uint32 constant QWEN = 1;

    function setUp() public {
        vm.warp(1_700_000_000);
        usdc = new MockToken(6); wpol = new MockWPOL();
        usdcFeed = new MockFeed(); usdcFeed.set(1e8, block.timestamp);
        polFeed = new MockFeed(); polFeed.set(0.05e8, block.timestamp);   // POL = $0.05
        address[] memory c = new address[](2); c[0] = address(usdc); c[1] = address(wpol);
        address[] memory f = new address[](2); f[0] = address(usdcFeed); f[1] = address(polFeed);
        uint32[] memory a = new uint32[](2); a[0] = 1 days; a[1] = 1 days;
        subs = new ModelSubscriptions(address(wpol), owner, reporter, guardian, treasury, 5e8, 8000, c, f, a);
        vm.prank(owner); subs.setModel(QWEN, "qwen2.5:7b", true);
        usdc.mint(user, 1000e6);
        vm.prank(user); usdc.approve(address(subs), type(uint256).max);
        vm.deal(user, 10_000 ether);
    }

    function _leaf(uint256 e, address c, address h, uint256 amt) internal pure returns (bytes32) {
        return keccak256(bytes.concat(keccak256(abi.encode(e, c, h, amt))));
    }
    function _pair(bytes32 a, bytes32 b) internal pure returns (bytes32) {
        return a < b ? keccak256(abi.encodePacked(a, b)) : keccak256(abi.encodePacked(b, a));
    }

    function test_quoteIsFiveDollars() public view {
        (uint256 amt, uint256 usd) = subs.quote(address(usdc), 1);
        assertEq(amt, 5e6); assertEq(usd, 5e8);
        (uint256 pol,) = subs.quote(address(wpol), 1);
        assertEq(pol, 100 ether);                     // $5 / $0.05
    }

    function test_depeggedStableCostsMore() public {
        usdcFeed.set(0.5e8, block.timestamp);        // USDC at $0.50 → pay 10 USDC
        (uint256 amt,) = subs.quote(address(usdc), 1);
        assertEq(amt, 10e6);
    }

    function test_subscribeUsdcBooksPerMonth() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 3, 15e6);
        assertTrue(subs.isActive(user, QWEN));
        assertFalse(subs.isActive(user, 2));
        assertEq(subs.activeUntil(user, QWEN), block.timestamp + 90 days);
        for (uint256 i; i < 3; ++i) {
            (uint128 prov, uint128 tres,,,,,,) = subs.pools(e0 + i, address(usdc));
            assertEq(prov, 4e6); assertEq(tres, 1e6);
        }
        assertEq(usdc.balanceOf(address(subs)), 15e6);
    }

    function test_maxAmountGuards() public {
        vm.prank(user); vm.expectRevert(ModelSubscriptions.AboveMax.selector);
        subs.subscribe(address(usdc), QWEN, 1, 4_999_999);
    }

    function test_nativePolWrapsAndRefunds() public {
        uint256 before = user.balance;
        vm.prank(user); subs.subscribeNative{value: 150 ether}(QWEN, 1);
        assertEq(before - user.balance, 100 ether);
        assertEq(wpol.balanceOf(address(subs)), 100 ether);
        vm.prank(user); vm.expectRevert(ModelSubscriptions.AboveMax.selector);
        subs.subscribeNative{value: 99 ether}(QWEN, 1);
    }

    function test_stalePriceRefused() public {
        vm.warp(block.timestamp + 1 days + 1);
        vm.prank(user); vm.expectRevert(ModelSubscriptions.BadPrice.selector);
        subs.subscribe(address(usdc), QWEN, 1, 5e6);
    }

    function test_zeroAndIncompleteRoundsRefused() public {
        usdcFeed.set(0, block.timestamp);
        vm.expectRevert(ModelSubscriptions.BadPrice.selector); subs.quote(address(usdc), 1);
        usdcFeed.set(1e8, block.timestamp); usdcFeed.setRounds(5, 4);
        vm.expectRevert(ModelSubscriptions.BadPrice.selector); subs.quote(address(usdc), 1);
    }

    function test_inactiveModelAndCoinRefused() public {
        vm.prank(user); vm.expectRevert(ModelSubscriptions.ModelInactive.selector);
        subs.subscribe(address(usdc), 99, 1, 5e6);
        vm.prank(owner); subs.disableCoin(address(usdc));
        vm.prank(user); vm.expectRevert(ModelSubscriptions.CoinInactive.selector);
        subs.subscribe(address(usdc), QWEN, 1, 5e6);
    }

    function test_feeOnTransferRefused() public {
        usdc.setFee(100);
        vm.prank(user); vm.expectRevert(ModelSubscriptions.TransferFailed.selector);
        subs.subscribe(address(usdc), QWEN, 1, 5e6);
    }

    function test_renewExtends() public {
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        vm.warp(block.timestamp + 10 days); usdcFeed.set(1e8, block.timestamp);
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        assertEq(subs.activeUntil(user, QWEN), 1_700_000_000 + 60 days);
    }

    function test_newCoinNeedsTimelock() public {
        MockToken dai = new MockToken(18); MockFeed df = new MockFeed(); df.set(1e8, block.timestamp);
        vm.prank(owner); subs.proposeCoin(address(dai), address(df), 1 days);
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.applyCoin(address(dai));
        vm.warp(block.timestamp + 7 days); df.set(1e8, block.timestamp);
        subs.applyCoin(address(dai));
        (uint256 amt,) = subs.quote(address(dai), 1);
        assertEq(amt, 5e18);
    }

    function test_priceAndShareTimelockedAndBounded() public {
        vm.prank(owner); vm.expectRevert(ModelSubscriptions.BadArgs.selector); subs.proposeParams(5e8, 6999);
        vm.prank(owner); subs.proposeParams(6e8, 9000);
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.applyParams();
        vm.warp(block.timestamp + 7 days); usdcFeed.set(1e8, block.timestamp);
        subs.applyParams();
        (uint256 amt,) = subs.quote(address(usdc), 1);
        assertEq(amt, 6e6);
    }

    function test_onlyOwnerGovernance() public {
        vm.expectRevert(ModelSubscriptions.NotOwner.selector); subs.setModel(5, "x", true);
        vm.expectRevert(ModelSubscriptions.NotOwner.selector); subs.proposeParams(1e8, 9000);
        vm.expectRevert(ModelSubscriptions.NotOwner.selector); subs.disableCoin(address(usdc));
    }

    function test_rootClaimFlowPerCoin() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        vm.prank(user); subs.subscribeNative{value: 100 ether}(QWEN, 1);
        vm.warp(subs.epochEnd(e0));
        bytes32 la = _leaf(e0, address(usdc), hostA, 3e6); bytes32 lb = _leaf(e0, address(usdc), hostB, 1e6);
        vm.prank(reporter); vm.expectRevert(ModelSubscriptions.RootTooLarge.selector);
        subs.postRoot(e0, address(usdc), _pair(la, lb), 4e6 + 1);
        vm.prank(reporter); subs.postRoot(e0, address(usdc), _pair(la, lb), 4e6);
        bytes32[] memory pa = new bytes32[](1); pa[0] = lb;
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.claim(e0, address(usdc), hostA, 3e6, pa);
        vm.warp(block.timestamp + 2 days);
        subs.claim(e0, address(usdc), hostA, 3e6, pa);
        assertEq(usdc.balanceOf(hostA), 3e6);
        vm.expectRevert(ModelSubscriptions.AlreadyDone.selector); subs.claim(e0, address(usdc), hostA, 3e6, pa);
        // a USDC proof can't claim from the WPOL pool
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.claim(e0, address(wpol), hostA, 3e6, pa);
        // wrong amount fails
        bytes32[] memory pb = new bytes32[](1); pb[0] = la;
        vm.expectRevert(ModelSubscriptions.BadProof.selector); subs.claim(e0, address(usdc), hostB, 2e6, pb);
        subs.claim(e0, address(usdc), hostB, 1e6, pb);
        assertEq(usdc.balanceOf(hostB), 1e6);
    }

    function test_vetoAndRepost() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        vm.warp(subs.epochEnd(e0));
        vm.prank(reporter); subs.postRoot(e0, address(usdc), bytes32(uint256(1)), 4e6);
        vm.expectRevert(ModelSubscriptions.NotGuardian.selector); subs.vetoRoot(e0, address(usdc));
        vm.prank(guardian); subs.vetoRoot(e0, address(usdc));
        vm.prank(reporter); subs.postRoot(e0, address(usdc), bytes32(uint256(2)), 4e6);
        vm.warp(block.timestamp + 2 days);
        vm.prank(guardian); vm.expectRevert(ModelSubscriptions.AlreadyDone.selector); subs.vetoRoot(e0, address(usdc));
    }

    function test_unpostedPoolRollsForwardNeverToOwner() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        vm.warp(subs.epochEnd(e0) + 1 days);
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.rollForward(e0, address(usdc));
        vm.warp(subs.epochEnd(e0) + 30 days);
        subs.rollForward(e0, address(usdc));
        (uint128 prov,,,,,,,) = subs.pools(subs.currentEpoch(), address(usdc));
        assertEq(prov, 4e6);
    }

    function test_treasuryShareOnlyAfterClose() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(address(usdc), QWEN, 1, 5e6);
        vm.expectRevert(ModelSubscriptions.TooEarly.selector); subs.closeEpoch(e0, address(usdc));
        vm.warp(subs.epochEnd(e0));
        subs.closeEpoch(e0, address(usdc));
        subs.withdrawTreasury(address(usdc));
        assertEq(usdc.balanceOf(treasury), 1e6);
        vm.expectRevert(ModelSubscriptions.AlreadyDone.selector); subs.closeEpoch(e0, address(usdc));
    }
}

/// Against a Polygon fork: real USDC/USDT/WPOL tokens and real Chainlink feeds.
contract ModelSubscriptionsForkTest is Test {
    address constant WPOL = 0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270;
    address constant USDC = 0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359;
    address constant USDT = 0xc2132D05D31c914a87C6611C10748AEb04B58e8F;
    address constant WETH = 0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619;
    ModelSubscriptions subs;
    address user = address(0x5eb5);

    function setUp() public {
        string memory rpc = vm.envOr("POLYGON_RPC", string(""));
        if (bytes(rpc).length == 0) return;
        vm.createSelectFork(rpc);
        address[] memory c = new address[](4); c[0] = USDC; c[1] = USDT; c[2] = WPOL; c[3] = WETH;
        address[] memory f = new address[](4);
        f[0] = 0xfE4A8cc5b5B2366C1B58Bea3858e81843581b2F7; f[1] = 0x0A6513e40db6EB1b165753AD52E80663aeA50545;
        f[2] = 0xAB594600376Ec9fD91F8e885dADF0CE036862dE0; f[3] = 0xF9680D99D6C9589e2a93a78A04A279e509205945;
        uint32[] memory a = new uint32[](4); a[0] = 1 days; a[1] = 1 days; a[2] = 1 days; a[3] = 1 days;
        subs = new ModelSubscriptions(WPOL, address(this), address(this), address(this), address(this), 5e8, 8000, c, f, a);
        subs.setModel(1, "qwen2.5:7b", true);
    }

    function test_fork_realFeedsAndTokens() public {
        if (address(subs) == address(0)) return;
        (uint256 u,) = subs.quote(USDC, 1);
        assertApproxEqRel(u, 5e6, 0.02e18);
        deal(USDC, user, 100e6);
        vm.startPrank(user);
        (bool ok,) = USDC.call(abi.encodeWithSignature("approve(address,uint256)", address(subs), type(uint256).max));
        assertTrue(ok);
        subs.subscribe(USDC, 1, 1, 6e6);
        vm.stopPrank();
        assertTrue(subs.isActive(user, 1));
        assertEq(IERC20M(USDC).balanceOf(address(subs)), u);

        // USDT (non-standard: approve/transfer return nothing on some deployments)
        deal(USDT, user, 100e6);
        vm.prank(user); (ok,) = USDT.call(abi.encodeWithSignature("approve(address,uint256)", address(subs), type(uint256).max));
        vm.prank(user); subs.subscribe(USDT, 1, 2, 12e6);

        // native POL
        (uint256 p,) = subs.quote(WPOL, 1);
        vm.deal(user, p * 2);
        vm.prank(user); subs.subscribeNative{value: p * 2}(1, 1);
        assertEq(IERC20M(WPOL).balanceOf(address(subs)), p);
        assertEq(user.balance, p);

        (uint256 w,) = subs.quote(WETH, 1);
        emit log_named_uint("WETH wei for $5", w);
        emit log_named_uint("POL wei for $5", p);
    }
}
