// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Script, console} from "forge-std/Script.sol";
import {ComputeRegistry} from "../src/ComputeRegistry.sol";

contract Deploy is Script {
    function run() external {
        address deployer = vm.envAddress("DEPLOYER_ADDRESS");
        vm.startBroadcast();

        // Deployer is the initial oracle — update via setOracle() after deploying
        // the Vercel backend wallet.
        ComputeRegistry registry = new ComputeRegistry(deployer, deployer);

        console.log("ComputeRegistry deployed at:", address(registry));
        console.log("Owner / Oracle:              ", deployer);
        console.log("Min stake:                    0.01 ETH");

        vm.stopBroadcast();
    }
}
