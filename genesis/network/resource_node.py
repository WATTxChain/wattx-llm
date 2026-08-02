#!/usr/bin/env python3
"""
Resource Node - Unified service that runs resource advertising and peer discovery
This is the main entry point for participating in the resource sharing network.

Usage:
    python resource_node.py <chain_type>
    python resource_node.py all  # Run all chain types (for testing)

Environment:
    GENESIS_HOME - Genesis data directory
    ADVERTISE_INTERVAL - Seconds between advertisements (default: 30)
    ENABLE_DISCOVERY - Enable peer discovery (default: true)
"""

import os
import sys
import json
import asyncio
import signal
import threading
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Optional

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from genesis.network.resource_advertiser import ResourceAdvertiser, CHAIN_TYPES
from genesis.network.peer_discovery import PeerDiscovery, PUBSUB_TOPICS
from genesis.network.bootstrap import BootstrapManager

GENESIS_HASH = "fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9"


class ResourceNode:
    """
    A complete resource sharing node that:
    1. Advertises local resources to the network
    2. Discovers peers with available resources
    3. Maintains connections to the swarm
    """

    def __init__(self, chain_types: List[str], genesis_home: Path = None):
        self.genesis_home = genesis_home or Path(os.environ.get(
            "GENESIS_HOME", os.path.expanduser("~/.genesis")
        ))
        self.chain_types = chain_types
        self.advertisers: List[ResourceAdvertiser] = []
        self.discovery: Optional[PeerDiscovery] = None
        self.bootstrap: BootstrapManager = BootstrapManager(self.genesis_home)
        self.running = False

        # Configuration
        self.advertise_interval = int(os.environ.get("ADVERTISE_INTERVAL", "30"))
        self.enable_discovery = os.environ.get("ENABLE_DISCOVERY", "true").lower() == "true"

    def _print_banner(self):
        print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║                                                                           ║
║      ██╗   ██╗██╗██████╗ ████████╗██╗   ██╗ █████╗ ██╗         ██████╗    ║
║      ██║   ██║██║██╔══██╗╚══██╔══╝██║   ██║██╔══██╗██║         ██╔══██╗   ║
║      ██║   ██║██║██████╔╝   ██║   ██║   ██║███████║██║         ██████╔╝   ║
║      ╚██╗ ██╔╝██║██╔══██╗   ██║   ██║   ██║██╔══██║██║         ██╔══██╗   ║
║       ╚████╔╝ ██║██║  ██║   ██║   ╚██████╔╝██║  ██║███████╗    ██████╔╝   ║
║        ╚═══╝  ╚═╝╚═╝  ╚═╝   ╚═╝    ╚═════╝ ╚═╝  ╚═╝╚══════╝    ╚═════╝    ║
║                                                                           ║
║                    RESOURCE SHARING NODE                                  ║
║                                                                           ║
║                 In Memory of GHOST - April 7, 2025                        ║
║                                                                           ║
╚═══════════════════════════════════════════════════════════════════════════╝
""")

    def _print_config(self):
        print(f"Configuration:")
        print(f"  Genesis Hash: {GENESIS_HASH[:32]}...")
        print(f"  Genesis Home: {self.genesis_home}")
        print(f"  Chain Types: {', '.join(self.chain_types)}")
        print(f"  Advertise Interval: {self.advertise_interval}s")
        print(f"  Discovery Enabled: {self.enable_discovery}")
        print()

    async def _run_advertiser(self, chain_type: str):
        """Run a single advertiser"""
        advertiser = ResourceAdvertiser(chain_type, self.advertise_interval)
        self.advertisers.append(advertiser)
        await advertiser.run()

    async def _run_discovery(self):
        """Run the discovery service"""
        if not self.enable_discovery:
            return

        # Subscribe to all chain topics we're advertising, plus discovery
        topics = self.chain_types + ["discovery"]
        self.discovery = PeerDiscovery(self.genesis_home, topics)
        await self.discovery.run()

    async def run(self):
        """Run the resource node"""
        self.running = True
        self._print_banner()
        self._print_config()

        # Connect to bootstrap peers first
        print("Connecting to bootstrap peers...")
        self.bootstrap.connect_all()
        print()

        # Create tasks for each advertiser
        tasks = []

        print(f"Starting {len(self.chain_types)} resource advertisers...")
        for chain_type in self.chain_types:
            print(f"  [{chain_type.upper()}] Starting advertiser...")
            task = asyncio.create_task(self._run_advertiser(chain_type))
            tasks.append(task)

        # Start discovery if enabled
        if self.enable_discovery:
            print("Starting peer discovery service...")
            discovery_task = asyncio.create_task(self._run_discovery())
            tasks.append(discovery_task)

        print()
        print("=" * 75)
        print("Resource node running. Press Ctrl+C to stop.")
        print("=" * 75)
        print()

        # Wait for all tasks
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            pass

    def stop(self):
        """Stop the resource node"""
        self.running = False
        for advertiser in self.advertisers:
            advertiser.stop()
        if self.discovery:
            self.discovery.stop()

    def get_status(self) -> dict:
        """Get current node status"""
        status = {
            "running": self.running,
            "chain_types": self.chain_types,
            "advertisers_active": len([a for a in self.advertisers if a.running]),
            "discovery_enabled": self.enable_discovery,
        }

        if self.discovery:
            status["peer_stats"] = self.discovery.registry.get_stats()

        return status


def main():
    if len(sys.argv) < 2:
        print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║                    Resource Sharing Node                                   ║
╚═══════════════════════════════════════════════════════════════════════════╝

Usage: python resource_node.py <chain_type> [chain_type2] ...
       python resource_node.py all

Chain types:
  cpu     - Share CPU compute resources
  gpu     - Share GPU compute resources
  memory  - Share memory/RAM resources
  storage - Share disk storage via IPFS
  network - Share network bandwidth
  input   - Accept incoming data streams
  output  - Distribute output data

Examples:
  python resource_node.py cpu gpu        # Share CPU and GPU
  python resource_node.py storage        # Share storage only
  python resource_node.py all            # Share all resources

Environment variables:
  GENESIS_HOME          - Data directory (default: ~/.genesis)
  ADVERTISE_INTERVAL    - Seconds between ads (default: 30)
  ENABLE_DISCOVERY      - Enable peer discovery (default: true)
""")
        sys.exit(1)

    # Parse chain types
    if sys.argv[1].lower() == "all":
        chain_types = CHAIN_TYPES
    else:
        chain_types = [arg.lower() for arg in sys.argv[1:]]
        # Validate
        for ct in chain_types:
            if ct not in CHAIN_TYPES:
                print(f"Error: Invalid chain type '{ct}'")
                print(f"Valid types: {CHAIN_TYPES}")
                sys.exit(1)

    node = ResourceNode(chain_types)

    # Handle shutdown
    def signal_handler(sig, frame):
        print("\nShutting down...")
        node.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        asyncio.run(node.run())
    except KeyboardInterrupt:
        node.stop()


if __name__ == "__main__":
    main()
