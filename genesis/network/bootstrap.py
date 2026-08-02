#!/usr/bin/env python3
"""
Bootstrap Manager - Manages connections to well-known peers
Provides a registry of bootstrap nodes and handles initial network connection.

Usage:
    python bootstrap.py add <multiaddr>
    python bootstrap.py list
    python bootstrap.py connect
    python bootstrap.py export
"""

import os
import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Optional

GENESIS_HASH = "fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9"

# Default bootstrap peers (add community nodes here)
DEFAULT_BOOTSTRAP_PEERS = [
    # IPFS public bootstrap nodes (for initial connectivity)
    "/dnsaddr/bootstrap.libp2p.io/p2p/QmNnooDu7bfjPFoTZYxMNLWUQJyrVwtbZg5gBMjTezGAJN",
    "/dnsaddr/bootstrap.libp2p.io/p2p/QmQCU2EcMqAqQPR2i9bChDtGNJchTbq5TbXJJ16u19uLTa",
    "/dnsaddr/bootstrap.libp2p.io/p2p/QmbLHAnMoJPWSCR5Zhtx6BHJX9KiKNN6tpvbUcqanj75Nb",
]


class BootstrapManager:
    """Manages bootstrap peer connections"""

    def __init__(self, genesis_home: Path = None):
        self.genesis_home = genesis_home or Path(os.environ.get(
            "GENESIS_HOME", os.path.expanduser("~/.genesis")
        ))
        self.config_path = self.genesis_home / "config" / "bootstrap.json"
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config = self._load_config()

    def _load_config(self) -> Dict:
        """Load bootstrap configuration"""
        if self.config_path.exists():
            with open(self.config_path) as f:
                return json.load(f)
        return {
            "genesis_hash": GENESIS_HASH,
            "peers": [],
            "last_updated": None
        }

    def _save_config(self):
        """Save bootstrap configuration"""
        self.config["last_updated"] = datetime.now(timezone.utc).isoformat()
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f, indent=2)

    def add_peer(self, multiaddr: str, name: str = None) -> bool:
        """Add a bootstrap peer"""
        # Validate multiaddr format
        if not multiaddr.startswith("/"):
            print(f"Invalid multiaddr format: {multiaddr}")
            return False

        # Check for duplicates
        existing = [p["address"] for p in self.config["peers"]]
        if multiaddr in existing:
            print(f"Peer already exists: {multiaddr[:50]}...")
            return False

        self.config["peers"].append({
            "address": multiaddr,
            "name": name or "unnamed",
            "added": datetime.now(timezone.utc).isoformat(),
            "last_connected": None,
            "success_count": 0,
            "fail_count": 0
        })
        self._save_config()
        print(f"Added bootstrap peer: {multiaddr[:50]}...")
        return True

    def remove_peer(self, multiaddr: str) -> bool:
        """Remove a bootstrap peer"""
        original_count = len(self.config["peers"])
        self.config["peers"] = [
            p for p in self.config["peers"]
            if p["address"] != multiaddr
        ]
        if len(self.config["peers"]) < original_count:
            self._save_config()
            print(f"Removed peer: {multiaddr[:50]}...")
            return True
        return False

    def get_peers(self) -> List[Dict]:
        """Get all bootstrap peers"""
        return self.config["peers"] + [
            {"address": addr, "name": "default", "added": None}
            for addr in DEFAULT_BOOTSTRAP_PEERS
        ]

    def connect_to_peer(self, peer: Dict) -> bool:
        """Connect to a specific peer"""
        addr = peer["address"]
        try:
            result = subprocess.run(
                ["ipfs", "swarm", "connect", addr],
                capture_output=True, text=True, timeout=30
            )
            success = result.returncode == 0

            # Update stats
            for p in self.config["peers"]:
                if p["address"] == addr:
                    if success:
                        p["success_count"] = p.get("success_count", 0) + 1
                        p["last_connected"] = datetime.now(timezone.utc).isoformat()
                    else:
                        p["fail_count"] = p.get("fail_count", 0) + 1
                    break
            self._save_config()

            return success
        except Exception as e:
            print(f"Connection error: {e}")
            return False

    def connect_all(self) -> Dict:
        """Connect to all bootstrap peers"""
        results = {
            "total": 0,
            "connected": 0,
            "failed": 0,
            "details": []
        }

        peers = self.get_peers()
        results["total"] = len(peers)

        print(f"Connecting to {len(peers)} bootstrap peers...")

        for peer in peers:
            addr = peer["address"]
            name = peer.get("name", "unnamed")
            success = self.connect_to_peer(peer)

            if success:
                results["connected"] += 1
                status = "✓"
            else:
                results["failed"] += 1
                status = "✗"

            print(f"  [{status}] {name}: {addr[:60]}...")
            results["details"].append({
                "address": addr,
                "name": name,
                "success": success
            })

        print(f"\nConnected: {results['connected']}/{results['total']}")
        return results

    def get_local_info(self) -> Dict:
        """Get local node information for sharing"""
        try:
            # Get peer ID
            result = subprocess.run(
                ["ipfs", "id", "-f", "<id>"],
                capture_output=True, text=True, timeout=10
            )
            peer_id = result.stdout.strip() if result.returncode == 0 else None

            # Get addresses
            result = subprocess.run(
                ["ipfs", "id", "-f", "<addrs>"],
                capture_output=True, text=True, timeout=10
            )
            addrs = result.stdout.strip().split('\n') if result.returncode == 0 else []

            return {
                "peer_id": peer_id,
                "addresses": addrs,
                "genesis_hash": GENESIS_HASH,
                "multiaddrs": [f"{addr}/p2p/{peer_id}" for addr in addrs if addr]
            }
        except Exception as e:
            return {"error": str(e)}

    def export_peer_info(self) -> str:
        """Export local peer info for others to bootstrap from"""
        info = self.get_local_info()
        if "error" in info:
            return f"Error: {info['error']}"

        # Find public addresses (not localhost)
        public_addrs = [
            addr for addr in info.get("multiaddrs", [])
            if not any(x in addr for x in ["127.0.0.1", "/ip6/::1", "/ip4/10.", "/ip4/192.168.", "/ip4/172."])
        ]

        if public_addrs:
            return "\n".join(public_addrs)
        else:
            # Return all addresses if no public ones found
            return "\n".join(info.get("multiaddrs", []))


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Bootstrap Peer Manager")
    parser.add_argument("command", choices=["add", "remove", "list", "connect", "export", "info"],
                        help="Command to execute")
    parser.add_argument("address", nargs="?", help="Multiaddr for add/remove commands")
    parser.add_argument("--name", type=str, help="Name for the peer")
    args = parser.parse_args()

    manager = BootstrapManager()

    if args.command == "add":
        if not args.address:
            print("Error: Address required for add command")
            sys.exit(1)
        manager.add_peer(args.address, args.name)

    elif args.command == "remove":
        if not args.address:
            print("Error: Address required for remove command")
            sys.exit(1)
        manager.remove_peer(args.address)

    elif args.command == "list":
        peers = manager.get_peers()
        print(f"\nBootstrap Peers ({len(peers)}):")
        print("=" * 75)
        for peer in peers:
            name = peer.get("name", "unnamed")
            addr = peer["address"]
            success = peer.get("success_count", 0)
            fail = peer.get("fail_count", 0)
            print(f"  [{name}] {addr[:60]}...")
            if success or fail:
                print(f"       success={success} fail={fail}")

    elif args.command == "connect":
        manager.connect_all()

    elif args.command == "export":
        print("\n# Your node's bootstrap address(es):")
        print("# Share these with others to let them connect to you")
        print()
        print(manager.export_peer_info())

    elif args.command == "info":
        info = manager.get_local_info()
        print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
