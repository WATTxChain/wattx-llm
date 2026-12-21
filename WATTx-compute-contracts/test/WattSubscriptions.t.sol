// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../src/WattSubscriptions.sol";

contract MockWatt {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true;
    }
}

contract WattSubscriptionsTest is Test {
    MockWatt watt;
    WattSubscriptions subs;
    address owner = address(0xA11CE);
    address reporter = address(0xB0B);
    address guardian = address(0xC0DE);
    address treasury = address(0x7EA);
    address user = address(0x1234);
    address hostA = address(0xAAA1);
    address hostB = address(0xBBB2);
    uint128 constant PRICE = 100e18;

    function setUp() public {
        vm.warp(1_700_000_000);
        watt = new MockWatt();
        uint128[] memory prices = new uint128[](1); prices[0] = PRICE;
        subs = new WattSubscriptions(address(watt), owner, reporter, guardian, treasury, 8000, 1000, prices);
        watt.mint(user, 10_000e18);
        vm.prank(user); watt.approve(address(subs), type(uint256).max);
    }

    function _leaf(uint256 e, address h, uint256 a) internal pure returns (bytes32) {
        return keccak256(bytes.concat(keccak256(abi.encode(e, h, a))));
    }
    function _pair(bytes32 a, bytes32 b) internal pure returns (bytes32) {
        return a < b ? keccak256(abi.encodePacked(a, b)) : keccak256(abi.encodePacked(b, a));
    }

    function test_subscribeSetsActiveAndSpreadsRevenue() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 3, PRICE);
        assertTrue(subs.isActive(user));
        assertEq(subs.activeUntil(user), block.timestamp + 90 days);
        for (uint256 i; i < 3; ++i) {
            (uint128 pool, uint128 burnA, uint128 tres,,,,,,) = subs.epochs(e0 + i);
            assertEq(pool, 80e18); assertEq(burnA, 10e18); assertEq(tres, 10e18);
        }
        (uint128 none,,,,,,,,) = subs.epochs(e0 + 3);
        assertEq(none, 0);
        assertEq(watt.balanceOf(address(subs)), 300e18);
    }

    function test_renewWhileActiveExtends() public {
        vm.prank(user); subs.subscribe(1, 1, PRICE);
        uint64 first = subs.activeUntil(user);
        vm.warp(block.timestamp + 10 days);
        vm.prank(user); subs.subscribe(1, 1, PRICE);
        assertEq(subs.activeUntil(user), first + 30 days);
    }

    function test_slippageGuardAndInactivePlan() public {
        vm.prank(user); vm.expectRevert(WattSubscriptions.PriceAboveMax.selector);
        subs.subscribe(1, 1, PRICE - 1);
        vm.prank(user); vm.expectRevert(WattSubscriptions.PlanInactive.selector);
        subs.subscribe(2, 1, PRICE);
        vm.prank(user); vm.expectRevert(WattSubscriptions.BadArgs.selector);
        subs.subscribe(1, 13, PRICE);
    }

    function test_planChangesAreTimelocked() public {
        vm.prank(owner); subs.proposePlan(1, 500e18, true);
        vm.expectRevert(WattSubscriptions.TooEarly.selector);
        subs.applyPlan(1);
        (uint128 p,) = subs.plans(1);
        assertEq(p, PRICE);
        vm.warp(block.timestamp + 7 days);
        subs.applyPlan(1);
        (p,) = subs.plans(1);
        assertEq(p, 500e18);
    }

    function test_providerShareFloor() public {
        vm.prank(owner); vm.expectRevert(WattSubscriptions.BadArgs.selector);
        subs.proposeShares(6999, 0);
        vm.prank(owner); vm.expectRevert(WattSubscriptions.BadArgs.selector);
        subs.proposeShares(7000, 2001);
        vm.prank(user); vm.expectRevert(WattSubscriptions.NotOwner.selector);
        subs.proposeShares(9000, 0);
    }

    function test_closeEpochBurnsAndBooksTreasury() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 1, PRICE);
        vm.expectRevert(WattSubscriptions.TooEarly.selector);
        subs.closeEpoch(e0);
        vm.warp(subs.epochEnd(e0));
        subs.closeEpoch(e0);
        assertEq(watt.balanceOf(subs.BURN()), 10e18);
        subs.withdrawTreasury();
        assertEq(watt.balanceOf(treasury), 10e18);
        vm.expectRevert(WattSubscriptions.AlreadyDone.selector);
        subs.closeEpoch(e0);
    }

    function _subscribeAndPostRoot() internal returns (uint256 e0, bytes32 lA, bytes32 lB) {
        e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 1, PRICE);          // pool 80
        vm.warp(subs.epochEnd(e0));
        lA = _leaf(e0, hostA, 50e18);
        lB = _leaf(e0, hostB, 20e18);
        vm.prank(reporter); subs.postRoot(e0, _pair(lA, lB), 70e18);
    }

    function test_rootClaimFlow() public {
        (uint256 e0, bytes32 lA, bytes32 lB) = _subscribeAndPostRoot();
        bytes32[] memory pA = new bytes32[](1); pA[0] = lB;
        bytes32[] memory pB = new bytes32[](1); pB[0] = lA;
        vm.expectRevert(WattSubscriptions.TooEarly.selector);   // still in challenge window
        subs.claim(e0, hostA, 50e18, pA);
        vm.warp(block.timestamp + 2 days);
        subs.claim(e0, hostA, 50e18, pA);                        // anyone may submit for a host
        subs.claim(e0, hostB, 20e18, pB);
        assertEq(watt.balanceOf(hostA), 50e18);
        assertEq(watt.balanceOf(hostB), 20e18);
        vm.expectRevert(WattSubscriptions.AlreadyDone.selector);
        subs.claim(e0, hostA, 50e18, pA);
        vm.expectRevert(WattSubscriptions.BadProof.selector);
        subs.claim(e0, address(0xDEAD1), 50e18, pA);
    }

    function test_rootCappedAtPool() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 1, PRICE);
        vm.warp(subs.epochEnd(e0));
        vm.prank(reporter); vm.expectRevert(WattSubscriptions.RootTooLarge.selector);
        subs.postRoot(e0, bytes32(uint256(1)), 80e18 + 1);
        vm.prank(user); vm.expectRevert(WattSubscriptions.NotReporter.selector);
        subs.postRoot(e0, bytes32(uint256(1)), 1);
    }

    function test_vetoThenRepost() public {
        (uint256 e0,,) = _subscribeAndPostRoot();
        vm.prank(user); vm.expectRevert(WattSubscriptions.NotGuardian.selector);
        subs.vetoRoot(e0);
        vm.prank(guardian); subs.vetoRoot(e0);
        assertFalse(subs.rootFinal(e0));
        bytes32 only = _leaf(e0, hostA, 80e18);
        vm.prank(reporter); subs.postRoot(e0, only, 80e18);
        vm.warp(block.timestamp + 2 days);
        vm.prank(guardian); vm.expectRevert(WattSubscriptions.AlreadyDone.selector);
        subs.vetoRoot(e0);                                       // final roots can't be vetoed
        subs.claim(e0, hostA, 80e18, new bytes32[](0));
        assertEq(watt.balanceOf(hostA), 80e18);
    }

    function test_unassignedRollsToCurrentEpochNotOwner() public {
        (uint256 e0,,) = _subscribeAndPostRoot();
        vm.warp(block.timestamp + 2 days);
        subs.rollUnassigned(e0);
        (uint128 cur,,,,,,,,) = subs.epochs(subs.currentEpoch());
        assertEq(cur, 10e18);                                    // 80 pool − 70 root
        assertEq(watt.balanceOf(owner), 0);
    }

    function test_noRootRollsForwardAfterGrace() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 1, PRICE);
        vm.warp(subs.epochEnd(e0) + 29 days);
        vm.expectRevert(WattSubscriptions.TooEarly.selector);
        subs.rollForward(e0);
        vm.warp(subs.epochEnd(e0) + 30 days);
        subs.rollForward(e0);
        (uint128 cur,,,,,,,,) = subs.epochs(subs.currentEpoch());
        assertEq(cur, 80e18);
        vm.prank(reporter); vm.expectRevert(WattSubscriptions.AlreadyDone.selector);
        subs.postRoot(e0, bytes32(uint256(1)), 1);
    }

    function test_unclaimedRollsForwardAfterClaimWindow() public {
        (uint256 e0, bytes32 lA, bytes32 lB) = _subscribeAndPostRoot();
        bytes32[] memory pA = new bytes32[](1); pA[0] = lB;
        vm.warp(block.timestamp + 2 days);
        subs.claim(e0, hostA, 50e18, pA);
        vm.warp(block.timestamp + 180 days + 1);
        bytes32[] memory pB = new bytes32[](1); pB[0] = lA;
        vm.expectRevert(WattSubscriptions.AlreadyDone.selector);
        subs.claim(e0, hostB, 20e18, pB);
        subs.rollForward(e0);
        (uint128 cur,,,,,,,,) = subs.epochs(subs.currentEpoch());
        assertEq(cur, 30e18);                                    // 80 − 50 claimed
    }

    function test_ownerCannotDrainHostPool() public {
        uint256 e0 = subs.currentEpoch();
        vm.prank(user); subs.subscribe(1, 12, PRICE);
        // The only paths out are closeEpoch (burn), withdrawTreasury (treasury share) and claim.
        vm.warp(block.timestamp + 400 days);
        for (uint256 e; e < 12; ++e) subs.closeEpoch(e0 + e);
        subs.withdrawTreasury();
        assertEq(watt.balanceOf(treasury), 120e18);
        assertEq(watt.balanceOf(address(subs)), 1200e18 - 120e18 - 120e18); // host pool intact
    }
}

/// Cross-check: a 3-host tree built by the oracle's TypeScript (watt-subscriptions.ts merkle/leafFor)
/// must verify in the contract, including the odd leaf that gets promoted a level.
contract WattSubscriptionsOracleTreeTest is Test {
    function test_oracleTreeVerifiesOnChain() public {
        vm.warp(1_700_000_000);
        MockWatt watt = new MockWatt();
        uint128[] memory prices = new uint128[](1); prices[0] = 100;
        WattSubscriptions subs = new WattSubscriptions(address(watt), address(this), address(this), address(0xC0DE), address(0x7EA), 8000, 0, prices);
        watt.mint(address(this), 1e6);
        watt.approve(address(subs), type(uint256).max);
        // fill epoch 5's pool: subscribe 6 periods from epoch 0 → each epoch gets 80
        subs.subscribe(1, 6, 100);
        vm.warp(subs.epochEnd(5));
        subs.postRoot(5, 0xbe6851856e6f512c68d34fa409cc4634c04eefd3aff0cb2003febc3f21f7e988, 77);
        vm.warp(block.timestamp + 2 days);
        bytes32[] memory pA = new bytes32[](2);
        pA[0] = 0xce827f851b022fc8a1e3bfff3be5ba43b087eedfe68ce2f94a0b8e929c4fd9e3;
        pA[1] = 0xecba183c107a9354a69ae9bff1ab958843735b7c624424c555a772c0c2e465db;
        bytes32[] memory pB = new bytes32[](2);
        pB[0] = 0xc178bf322908afd2ff09c42d2e8d5cdc461587189560f5398f3ffd9e328787d8;
        pB[1] = 0xecba183c107a9354a69ae9bff1ab958843735b7c624424c555a772c0c2e465db;
        bytes32[] memory pC = new bytes32[](1);
        pC[0] = 0xe7f917505d9bad5af5d03fb0253925edea3c0b871ff380d44c7f10cdf0721a62;
        subs.claim(5, address(0xaaa1), 50, pA);
        subs.claim(5, address(0xbbb2), 20, pB);
        subs.claim(5, address(0xccc3), 7, pC);
        assertEq(watt.balanceOf(address(0xaaa1)), 50);
        assertEq(watt.balanceOf(address(0xbbb2)), 20);
        assertEq(watt.balanceOf(address(0xccc3)), 7);
    }
}
