// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../src/CappedPriceFeed.sol";
import "../src/ModelSubscriptions.sol";
import {MockToken, MockWPOL, MockFeed} from "./ModelSubscriptions.t.sol";

contract CappedPriceFeedTest is Test {
    CappedPriceFeed feed;
    address owner = address(0xA11CE); address reporter = address(0xB0B); address other = address(0xBAD);
    int256 constant GHOST = 0.0107e8; // $0.0107

    function setUp() public {
        vm.warp(1_700_000_000);
        feed = new CappedPriceFeed("GHOST / USD", owner, reporter, GHOST, 1000, 12 hours);
    }

    function testInitialRound() public view {
        (uint80 r, int256 a, uint256 s, uint256 u, uint80 ai) = feed.latestRoundData();
        assertEq(r, 1); assertEq(a, GHOST); assertEq(s, block.timestamp); assertEq(u, block.timestamp); assertEq(ai, 1);
        assertEq(feed.decimals(), 8);
    }

    function testOnlyReporterPosts() public {
        vm.warp(block.timestamp + 12 hours);
        vm.prank(other); vm.expectRevert(CappedPriceFeed.NotAuthorized.selector); feed.post(GHOST);
        vm.prank(owner); vm.expectRevert(CappedPriceFeed.NotAuthorized.selector); feed.post(GHOST);
        vm.prank(reporter); feed.post(GHOST);
        (uint80 r,,,,) = feed.latestRoundData(); assertEq(r, 2);
    }

    function testMinInterval() public {
        vm.warp(block.timestamp + 12 hours - 1);
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.TooSoon.selector); feed.post(GHOST);
        vm.warp(block.timestamp + 1);
        vm.prank(reporter); feed.post(GHOST);
    }

    function testStepCapBothWays() public {
        vm.warp(block.timestamp + 12 hours);
        int256 up = GHOST * 11000 / 10000;                // exactly +10%
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.StepTooLarge.selector); feed.post(up + 1);
        vm.prank(reporter); feed.post(up);
        vm.warp(block.timestamp + 12 hours);
        int256 down = up * 9000 / 10000;                  // exactly -10%
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.StepTooLarge.selector); feed.post(down - 1);
        vm.prank(reporter); feed.post(down);
        assertEq(feed.answer(), down);
    }

    function testRejectsNonPositive() public {
        vm.warp(block.timestamp + 12 hours);
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.BadArgs.selector); feed.post(0);
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.BadArgs.selector); feed.post(-1);
    }

    /// A stolen reporter key can only drift the price: a 10x pump takes about 12 days of posts.
    function testDriftIsSlow() public {
        int256 p = GHOST; uint256 posts;
        while (p < GHOST * 10) {
            vm.warp(block.timestamp + 12 hours);
            p = p * 11000 / 10000;
            vm.prank(reporter); feed.post(p);
            posts++;
        }
        assertEq(posts, 25);
    }

    function testOwnerSwapsReporterOnly() public {
        vm.prank(other); vm.expectRevert(CappedPriceFeed.NotAuthorized.selector); feed.setReporter(other);
        vm.prank(owner); feed.setReporter(other);
        vm.warp(block.timestamp + 12 hours);
        vm.prank(reporter); vm.expectRevert(CappedPriceFeed.NotAuthorized.selector); feed.post(GHOST);
        vm.prank(other); feed.post(GHOST);
        vm.prank(owner); vm.expectRevert(CappedPriceFeed.BadArgs.selector); feed.setReporter(address(0));
    }

    function testConstructorChecks() public {
        vm.expectRevert(CappedPriceFeed.BadArgs.selector); new CappedPriceFeed("x", address(0), reporter, GHOST, 1000, 12 hours);
        vm.expectRevert(CappedPriceFeed.BadArgs.selector); new CappedPriceFeed("x", owner, reporter, 0, 1000, 12 hours);
        vm.expectRevert(CappedPriceFeed.BadArgs.selector); new CappedPriceFeed("x", owner, reporter, GHOST, 0, 12 hours);
        vm.expectRevert(CappedPriceFeed.BadArgs.selector); new CappedPriceFeed("x", owner, reporter, GHOST, 5001, 12 hours);
        vm.expectRevert(CappedPriceFeed.BadArgs.selector); new CappedPriceFeed("x", owner, reporter, GHOST, 1000, 59 minutes);
    }

    /// End to end with ModelSubscriptions: an 8-decimal wGHOST priced by this feed.
    function testWorksAsModelSubscriptionsFeed() public {
        MockWPOL wpol = new MockWPOL();
        MockToken usdc = new MockToken(6); MockFeed usdcFeed = new MockFeed(); usdcFeed.set(1e8, block.timestamp);
        address[] memory c = new address[](1); c[0] = address(usdc);
        address[] memory f = new address[](1); f[0] = address(usdcFeed);
        uint32[] memory a = new uint32[](1); a[0] = 1 days;
        ModelSubscriptions subs = new ModelSubscriptions(address(wpol), owner, reporter, address(0xC0DE), address(0x7EA), 5e8, 8000, c, f, a);
        vm.prank(owner); subs.setModel(1, "qwen2.5:7b", true);

        MockToken wghost = new MockToken(8);
        vm.prank(owner); subs.proposeCoin(address(wghost), address(feed), 2 days);
        vm.warp(block.timestamp + 7 days);
        // The feed went stale while waiting out the timelock: the coin applies but can't quote yet.
        subs.applyCoin(address(wghost));
        vm.expectRevert(ModelSubscriptions.BadPrice.selector); subs.quote(address(wghost), 1);
        vm.prank(reporter); feed.post(GHOST);

        (uint256 amt, uint256 usd) = subs.quote(address(wghost), 1);
        assertEq(usd, 5e8);
        assertEq(amt, 46728971963); // 467.28971963 wGHOST = $5 at $0.0107, rounded up

        address user = address(0x1234);
        wghost.mint(user, amt);
        vm.startPrank(user); wghost.approve(address(subs), amt); subs.subscribe(address(wghost), 1, 1, amt); vm.stopPrank();
        assertTrue(subs.isActive(user, 1));
        (uint128 prov,,,,,,,) = subs.pools(0, address(wghost));
        assertEq(prov, amt * 8000 / 10000);

        vm.warp(block.timestamp + 2 days + 1);
        vm.expectRevert(ModelSubscriptions.BadPrice.selector); subs.quote(address(wghost), 1);
    }
}

interface IERC20Fork { function balanceOf(address) external view returns (uint256); function approve(address, uint256) external returns (bool); function transfer(address, uint256) external returns (bool); }

/// Fork test against the live Polygon ModelSubscriptions and the real wGHOST (set POLYGON_RPC).
contract CappedPriceFeedForkTest is Test {
    ModelSubscriptions constant SUBS = ModelSubscriptions(payable(0x12c0F8203DFfe46f56740A9A2CBFf758B74A2dB6));
    address constant WGHOST = 0xb5e0CFe1B4dB501aC003B740665bf43192cC7853;
    address constant HOLDER = 0x348f5287049C63f352f5a4D701B7f36242398DA9; // Uniswap V3 wGHOST/WPOL pool

    function testRealWGhost() public {
        string memory rpc = vm.envOr("POLYGON_RPC", string(""));
        if (bytes(rpc).length == 0) return;
        vm.createSelectFork(rpc);
        address owner = SUBS.owner();
        CappedPriceFeed feed = new CappedPriceFeed("GHOST / USD", owner, address(0xB0B), 0.0107e8, 1000, 12 hours);
        vm.prank(owner); SUBS.proposeCoin(WGHOST, address(feed), 2 days);
        vm.warp(block.timestamp + 7 days);
        SUBS.applyCoin(WGHOST);
        vm.prank(address(0xB0B)); feed.post(0.0107e8);
        (uint256 amt,) = SUBS.quote(WGHOST, 1);
        assertEq(amt, 46728971963);

        address user = address(0x1234);
        vm.prank(HOLDER); IERC20Fork(WGHOST).transfer(user, amt);
        uint256 before = IERC20Fork(WGHOST).balanceOf(address(SUBS));
        vm.startPrank(user); IERC20Fork(WGHOST).approve(address(SUBS), amt); SUBS.subscribe(WGHOST, 1, 1, amt); vm.stopPrank();
        assertEq(IERC20Fork(WGHOST).balanceOf(address(SUBS)) - before, amt); // no transfer fee
        assertTrue(SUBS.isActive(user, 1));
    }
}
