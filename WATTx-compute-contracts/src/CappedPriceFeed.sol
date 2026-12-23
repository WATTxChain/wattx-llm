// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title CappedPriceFeed
/// @notice A Chainlink-style USD price for a coin that has no Chainlink feed (GHOST / wGHOST).
///         The reporter posts the price; every post may move it by at most `maxStepBps` and
///         only after `minInterval` has passed, so even a leaked reporter key (or the owner,
///         who can only swap the reporter) can drift the price slowly, never jump it. Nobody
///         can set the price directly. ModelSubscriptions stops accepting the coin when the
///         last post is older than its `maxAge`, and the owner there can disable the coin.
contract CappedPriceFeed {
    uint8 public constant decimals = 8;
    string public description;
    address public owner;
    address public reporter;
    uint16 public immutable maxStepBps;
    uint32 public immutable minInterval;

    uint80 public roundId;
    int256 public answer;
    uint256 public updatedAt;

    event Posted(uint80 indexed roundId, int256 answer, uint256 updatedAt);
    event RoleChanged(string role, address account);

    error NotAuthorized();
    error BadArgs();
    error TooSoon();
    error StepTooLarge();

    constructor(string memory description_, address owner_, address reporter_, int256 initial_, uint16 maxStepBps_, uint32 minInterval_) {
        if (owner_ == address(0) || reporter_ == address(0) || initial_ <= 0) revert BadArgs();
        if (maxStepBps_ == 0 || maxStepBps_ > 5_000 || minInterval_ < 1 hours) revert BadArgs();
        description = description_;
        owner = owner_;
        reporter = reporter_;
        maxStepBps = maxStepBps_;
        minInterval = minInterval_;
        _set(initial_);
    }

    /// Post the current price (8 decimals). Re-posting the same price keeps the feed fresh.
    function post(int256 a) external {
        if (msg.sender != reporter) revert NotAuthorized();
        if (a <= 0) revert BadArgs();
        if (block.timestamp < updatedAt + minInterval) revert TooSoon();
        int256 prev = answer;
        int256 diff = a > prev ? a - prev : prev - a;
        if (diff * 10_000 > prev * int256(uint256(maxStepBps))) revert StepTooLarge();
        _set(a);
    }

    function latestRoundData() external view returns (uint80, int256, uint256, uint256, uint80) {
        return (roundId, answer, updatedAt, updatedAt, roundId);
    }

    function setReporter(address a) external {
        if (msg.sender != owner) revert NotAuthorized();
        if (a == address(0)) revert BadArgs();
        reporter = a;
        emit RoleChanged("reporter", a);
    }

    function transferOwnership(address a) external {
        if (msg.sender != owner) revert NotAuthorized();
        if (a == address(0)) revert BadArgs();
        owner = a;
        emit RoleChanged("owner", a);
    }

    function _set(int256 a) private {
        roundId += 1;
        answer = a;
        updatedAt = block.timestamp;
        emit Posted(roundId, a, block.timestamp);
    }
}
