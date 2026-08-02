#!/usr/bin/env python3
"""
Peer Discovery - Discovers and tracks resource-providing peers on the network
Listens to IPFS pubsub for resource advertisements and maintains a peer registry.

Usage:
    python peer_discovery.py [--bootstrap] [--all-chains]

Environment:
    IPFS_API - IPFS API endpoint (default: /ip4/127.0.0.1/tcp/5001)
    GENESIS_HOME - Genesis data directory
"""

import os
import sys
import json
import time
import asyncio
import sqlite3
import subprocess
import threading
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional, Set
from dataclasses import dataclass, asdict
from collections import defaultdict

GENESIS_HASH = "fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9"

PUBSUB_TOPICS = {
    "cpu": "virtualboy/resources/cpu",
    "gpu": "virtualboy/resources/gpu",
    "memory": "virtualboy/resources/memory",
    "storage": "virtualboy/resources/storage",
    "network": "virtualboy/resources/network",
    "input": "virtualboy/resources/input",
    "output": "virtualboy/resources/output",
    "discovery": "virtualboy/discovery",
}

# Bootstrap peers - well-known nodes to connect to
# Add your own bootstrap peers here
BOOTSTRAP_PEERS = [
    # Format: "/ip4/<ip>/tcp/4001/p2p/<peer_id>"
    # Example: "/ip4/1.2.3.4/tcp/4001/p2p/12D3KooW..."
]

# Peer timeout - mark peers as offline after this many seconds
PEER_TIMEOUT = 120


@dataclass
class PeerInfo:
    """Information about a discovered peer"""
    node_id: str
    peer_id: str
    chain_type: str
    hostname: str
    first_seen: str
    last_seen: str
    genesis_hash: str
    resources: Dict[str, Any]
    available: bool
    capacity: float
    advertisement_count: int = 1

    def is_online(self) -> bool:
        """Check if peer is still considered online"""
        try:
            last = datetime.fromisoformat(self.last_seen.replace('Z', '+00:00'))
            return datetime.now(timezone.utc) - last < timedelta(seconds=PEER_TIMEOUT)
        except:
            return False

    def to_dict(self) -> Dict:
        return asdict(self)


class PeerRegistry:
    """SQLite-backed registry of discovered peers"""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()
        self._lock = threading.Lock()

    def _init_db(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS peers (
                node_id TEXT PRIMARY KEY,
                peer_id TEXT NOT NULL,
                chain_type TEXT NOT NULL,
                hostname TEXT,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                genesis_hash TEXT,
                resources TEXT,
                available INTEGER DEFAULT 1,
                capacity REAL DEFAULT 0.0,
                advertisement_count INTEGER DEFAULT 1
            )
        ''')
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_peers_chain ON peers(chain_type)
        ''')
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_peers_available ON peers(available)
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS connection_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                peer_id TEXT NOT NULL,
                action TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                success INTEGER DEFAULT 1,
                details TEXT
            )
        ''')
        self.conn.commit()

    def update_peer(self, ad: Dict) -> PeerInfo:
        """Update or insert peer from advertisement"""
        with self._lock:
            cursor = self.conn.cursor()
            now = datetime.now(timezone.utc).isoformat()

            # Check if peer exists
            cursor.execute('SELECT * FROM peers WHERE node_id = ?', (ad['node_id'],))
            existing = cursor.fetchone()

            if existing:
                cursor.execute('''
                    UPDATE peers SET
                        last_seen = ?,
                        resources = ?,
                        available = ?,
                        capacity = ?,
                        advertisement_count = advertisement_count + 1
                    WHERE node_id = ?
                ''', (
                    now,
                    json.dumps(ad.get('resources', {})),
                    1 if ad.get('available', False) else 0,
                    ad.get('capacity', 0.0),
                    ad['node_id']
                ))
            else:
                cursor.execute('''
                    INSERT INTO peers
                    (node_id, peer_id, chain_type, hostname, first_seen, last_seen,
                     genesis_hash, resources, available, capacity, advertisement_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ''', (
                    ad['node_id'],
                    ad['peer_id'],
                    ad['chain_type'],
                    ad.get('hostname', 'unknown'),
                    now,
                    now,
                    ad.get('genesis_hash', ''),
                    json.dumps(ad.get('resources', {})),
                    1 if ad.get('available', False) else 0,
                    ad.get('capacity', 0.0)
                ))

            self.conn.commit()

            # Return updated peer info
            cursor.execute('SELECT * FROM peers WHERE node_id = ?', (ad['node_id'],))
            row = cursor.fetchone()
            return self._row_to_peer(row)

    def _row_to_peer(self, row) -> PeerInfo:
        return PeerInfo(
            node_id=row['node_id'],
            peer_id=row['peer_id'],
            chain_type=row['chain_type'],
            hostname=row['hostname'],
            first_seen=row['first_seen'],
            last_seen=row['last_seen'],
            genesis_hash=row['genesis_hash'],
            resources=json.loads(row['resources']) if row['resources'] else {},
            available=bool(row['available']),
            capacity=row['capacity'],
            advertisement_count=row['advertisement_count']
        )

    def get_peers(self, chain_type: str = None, available_only: bool = False) -> List[PeerInfo]:
        """Get all peers, optionally filtered"""
        with self._lock:
            cursor = self.conn.cursor()

            query = 'SELECT * FROM peers WHERE 1=1'
            params = []

            if chain_type:
                query += ' AND chain_type = ?'
                params.append(chain_type)

            if available_only:
                query += ' AND available = 1'

            query += ' ORDER BY last_seen DESC'
            cursor.execute(query, params)

            peers = []
            for row in cursor.fetchall():
                peer = self._row_to_peer(row)
                if not available_only or peer.is_online():
                    peers.append(peer)
            return peers

    def get_peer(self, node_id: str) -> Optional[PeerInfo]:
        """Get specific peer by node_id"""
        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute('SELECT * FROM peers WHERE node_id = ?', (node_id,))
            row = cursor.fetchone()
            return self._row_to_peer(row) if row else None

    def get_stats(self) -> Dict:
        """Get registry statistics"""
        with self._lock:
            cursor = self.conn.cursor()

            stats = {
                "total_peers": 0,
                "online_peers": 0,
                "by_chain": {},
                "total_capacity": defaultdict(float),
            }

            cursor.execute('SELECT COUNT(*) FROM peers')
            stats["total_peers"] = cursor.fetchone()[0]

            cursor.execute('''
                SELECT chain_type, COUNT(*) as count, SUM(capacity) as total_capacity
                FROM peers WHERE available = 1
                GROUP BY chain_type
            ''')

            for row in cursor.fetchall():
                stats["by_chain"][row['chain_type']] = {
                    "count": row['count'],
                    "total_capacity": row['total_capacity'] or 0
                }

            # Count online peers
            for peer in self.get_peers():
                if peer.is_online():
                    stats["online_peers"] += 1

            return stats

    def log_connection(self, peer_id: str, action: str, success: bool, details: str = ""):
        """Log a connection attempt"""
        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute('''
                INSERT INTO connection_log (peer_id, action, timestamp, success, details)
                VALUES (?, ?, ?, ?, ?)
            ''', (peer_id, action, datetime.now(timezone.utc).isoformat(), 1 if success else 0, details))
            self.conn.commit()

    def cleanup_stale(self, max_age_hours: int = 24):
        """Remove peers not seen in max_age_hours"""
        with self._lock:
            cursor = self.conn.cursor()
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=max_age_hours)).isoformat()
            cursor.execute('DELETE FROM peers WHERE last_seen < ?', (cutoff,))
            deleted = cursor.rowcount
            self.conn.commit()
            return deleted


class PeerDiscovery:
    """Main peer discovery service"""

    def __init__(self, genesis_home: Path = None, subscribe_chains: List[str] = None):
        self.genesis_home = genesis_home or Path(os.environ.get(
            "GENESIS_HOME", os.path.expanduser("~/.genesis")
        ))
        self.registry = PeerRegistry(self.genesis_home / "data" / "peers.db")
        self.subscribe_chains = subscribe_chains or list(PUBSUB_TOPICS.keys())
        self.running = False
        self.subscribers: Dict[str, subprocess.Popen] = {}
        self.local_peer_id = self._get_local_peer_id()

    def _get_local_peer_id(self) -> str:
        try:
            result = subprocess.run(
                ["ipfs", "id", "-f", "<id>"],
                capture_output=True, text=True, timeout=10
            )
            return result.stdout.strip() if result.returncode == 0 else "unknown"
        except:
            return "unknown"

    def connect_to_bootstrap(self) -> int:
        """Connect to bootstrap peers"""
        connected = 0
        print(f"Connecting to {len(BOOTSTRAP_PEERS)} bootstrap peers...")

        for peer_addr in BOOTSTRAP_PEERS:
            try:
                result = subprocess.run(
                    ["ipfs", "swarm", "connect", peer_addr],
                    capture_output=True, text=True, timeout=30
                )
                if result.returncode == 0:
                    print(f"  [✓] Connected to {peer_addr[:50]}...")
                    connected += 1
                    self.registry.log_connection(peer_addr, "bootstrap_connect", True)
                else:
                    print(f"  [✗] Failed: {peer_addr[:50]}...")
                    self.registry.log_connection(peer_addr, "bootstrap_connect", False, result.stderr)
            except Exception as e:
                print(f"  [✗] Error: {e}")
                self.registry.log_connection(peer_addr, "bootstrap_connect", False, str(e))

        return connected

    def connect_to_peer(self, peer_id: str) -> bool:
        """Connect to a specific peer"""
        try:
            # Try to find peer addresses
            result = subprocess.run(
                ["ipfs", "dht", "findpeer", peer_id],
                capture_output=True, text=True, timeout=60
            )

            if result.returncode == 0 and result.stdout.strip():
                # Try each address
                for addr in result.stdout.strip().split('\n'):
                    full_addr = f"{addr}/p2p/{peer_id}"
                    conn_result = subprocess.run(
                        ["ipfs", "swarm", "connect", full_addr],
                        capture_output=True, text=True, timeout=30
                    )
                    if conn_result.returncode == 0:
                        self.registry.log_connection(peer_id, "connect", True)
                        return True

            self.registry.log_connection(peer_id, "connect", False, "No reachable address")
            return False
        except Exception as e:
            self.registry.log_connection(peer_id, "connect", False, str(e))
            return False

    def get_swarm_peers(self) -> List[str]:
        """Get currently connected IPFS swarm peers"""
        try:
            result = subprocess.run(
                ["ipfs", "swarm", "peers"],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return [line.strip() for line in result.stdout.strip().split('\n') if line.strip()]
            return []
        except:
            return []

    def _process_advertisement(self, message: str, topic: str):
        """Process a received advertisement"""
        try:
            ad = json.loads(message)

            # Validate genesis hash
            if ad.get('genesis_hash') != GENESIS_HASH:
                return  # Ignore peers from different networks

            # Skip our own advertisements
            if ad.get('peer_id') == self.local_peer_id:
                return

            # Update registry
            peer = self.registry.update_peer(ad)

            print(f"[{time.strftime('%H:%M:%S')}] Discovered: "
                  f"{peer.chain_type}@{peer.hostname} "
                  f"capacity={peer.capacity:.1%} "
                  f"(seen {peer.advertisement_count}x)")

            # Try to connect to new peers
            if peer.advertisement_count == 1:
                threading.Thread(
                    target=self.connect_to_peer,
                    args=(peer.peer_id,),
                    daemon=True
                ).start()

        except json.JSONDecodeError:
            pass
        except Exception as e:
            print(f"Error processing advertisement: {e}")

    def _subscribe_to_topic(self, topic: str):
        """Subscribe to a pubsub topic and process messages"""
        try:
            proc = subprocess.Popen(
                ["ipfs", "pubsub", "sub", topic],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            self.subscribers[topic] = proc

            while self.running and proc.poll() is None:
                line = proc.stdout.readline()
                if line:
                    self._process_advertisement(line.strip(), topic)

        except Exception as e:
            print(f"Subscription error for {topic}: {e}")
        finally:
            if topic in self.subscribers:
                del self.subscribers[topic]

    async def run(self):
        """Run the discovery service"""
        self.running = True

        print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║                         Peer Discovery Service                             ║
╚═══════════════════════════════════════════════════════════════════════════╝
""")
        print(f"  Local Peer ID: {self.local_peer_id}")
        print(f"  Genesis Hash: {GENESIS_HASH[:32]}...")
        print(f"  Database: {self.registry.db_path}")
        print()

        # Connect to bootstrap peers
        if BOOTSTRAP_PEERS:
            connected = self.connect_to_bootstrap()
            print(f"Connected to {connected}/{len(BOOTSTRAP_PEERS)} bootstrap peers")
            print()

        # Start subscribers for each topic
        print("Subscribing to resource topics:")
        for chain_type in self.subscribe_chains:
            topic = PUBSUB_TOPICS.get(chain_type)
            if topic:
                print(f"  [{chain_type}] {topic}")
                threading.Thread(
                    target=self._subscribe_to_topic,
                    args=(topic,),
                    daemon=True
                ).start()

        print()
        print("Listening for peer advertisements...")
        print("=" * 75)

        # Main loop - periodic tasks
        cleanup_counter = 0
        while self.running:
            await asyncio.sleep(10)

            # Periodic cleanup
            cleanup_counter += 1
            if cleanup_counter >= 360:  # Every hour
                deleted = self.registry.cleanup_stale()
                if deleted > 0:
                    print(f"[CLEANUP] Removed {deleted} stale peers")
                cleanup_counter = 0

    def stop(self):
        """Stop the discovery service"""
        self.running = False
        for topic, proc in self.subscribers.items():
            proc.terminate()

    def print_peers(self, chain_type: str = None):
        """Print current peer list"""
        peers = self.registry.get_peers(chain_type=chain_type)
        stats = self.registry.get_stats()

        print()
        print("=" * 75)
        print(f"PEER REGISTRY - {stats['total_peers']} total, {stats['online_peers']} online")
        print("=" * 75)

        if not peers:
            print("  No peers discovered yet")
            return

        # Group by chain type
        by_chain = defaultdict(list)
        for peer in peers:
            by_chain[peer.chain_type].append(peer)

        for chain, chain_peers in sorted(by_chain.items()):
            print(f"\n  [{chain.upper()}] {len(chain_peers)} peers")
            print(f"  {'-' * 70}")
            for peer in chain_peers[:5]:  # Show top 5 per chain
                status = "●" if peer.is_online() else "○"
                print(f"    {status} {peer.hostname[:20]:<20} "
                      f"capacity={peer.capacity:.1%} "
                      f"seen={peer.advertisement_count}x")

        print()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Peer Discovery Service")
    parser.add_argument("--bootstrap", action="store_true", help="Connect to bootstrap peers")
    parser.add_argument("--all-chains", action="store_true", help="Subscribe to all chain topics")
    parser.add_argument("--chain", type=str, help="Subscribe to specific chain only")
    parser.add_argument("--list", action="store_true", help="List known peers and exit")
    parser.add_argument("--stats", action="store_true", help="Show statistics and exit")
    args = parser.parse_args()

    genesis_home = Path(os.environ.get("GENESIS_HOME", os.path.expanduser("~/.genesis")))

    if args.list or args.stats:
        registry = PeerRegistry(genesis_home / "data" / "peers.db")
        if args.stats:
            stats = registry.get_stats()
            print(json.dumps(stats, indent=2))
        else:
            peers = registry.get_peers()
            for peer in peers:
                print(json.dumps(peer.to_dict(), indent=2))
        return

    chains = None
    if args.chain:
        chains = [args.chain]
    elif not args.all_chains:
        chains = ["discovery"]  # Just discovery topic by default

    discovery = PeerDiscovery(genesis_home, chains)

    try:
        asyncio.run(discovery.run())
    except KeyboardInterrupt:
        print("\nShutting down...")
        discovery.stop()
        discovery.print_peers()


if __name__ == "__main__":
    main()
