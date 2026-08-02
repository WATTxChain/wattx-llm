"""
Genesis Chain - Base blockchain implementation for the 7-function architecture

Each chain handles data appropriate to its function, with:
- Unique genesis block per chain
- Age-based staking value (older data = higher value)
- Cross-chain interoperability
- Full node and RPC access support
"""

import hashlib
import json
import sqlite3
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import os


class ChainType(Enum):
    """
    The 7 fundamental functions of a computer.
    Each chain handles data appropriate to its function.
    """
    COMPUTE = "compute"      # Processing tasks, computation proofs
    STORAGE = "storage"      # Persistent data, file storage proofs
    MEMORY = "memory"        # Cache/RAM data, hot data access
    NETWORK = "network"      # Bandwidth, transfers, routing
    INPUT = "input"          # Data ingestion, sensors, external feeds
    OUTPUT = "output"        # Data delivery, results, exports
    CONTROL = "control"      # Governance, coordination, system state


# Genesis block identifiers for each chain
GENESIS_BLOCK_IDS = {
    ChainType.COMPUTE: "genesis_compute_0x000000",
    ChainType.STORAGE: "genesis_storage_0x000000",
    ChainType.MEMORY: "genesis_memory_0x000000",
    ChainType.NETWORK: "genesis_network_0x000000",
    ChainType.INPUT: "genesis_input_0x000000",
    ChainType.OUTPUT: "genesis_output_0x000000",
    ChainType.CONTROL: "genesis_control_0x000000",
}


@dataclass
class BlockData:
    """
    Generic block data structure that can hold any chain-specific data.
    """
    action: str                           # The action type (varies by chain)
    payload: Dict[str, Any]               # Chain-specific payload
    data_hash: str = ""                   # Hash of the data being recorded
    size_bytes: int = 0                   # Size of the data
    source_chain: Optional[ChainType] = None  # For cross-chain references
    proof: Optional[str] = None           # Proof of work/stake/storage/etc

    def __post_init__(self):
        if not self.data_hash:
            self.data_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        content = json.dumps(self.payload, sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "payload": self.payload,
            "data_hash": self.data_hash,
            "size_bytes": self.size_bytes,
            "source_chain": self.source_chain.value if self.source_chain else None,
            "proof": self.proof,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BlockData":
        return cls(
            action=data["action"],
            payload=data["payload"],
            data_hash=data.get("data_hash", ""),
            size_bytes=data.get("size_bytes", 0),
            source_chain=ChainType(data["source_chain"]) if data.get("source_chain") else None,
            proof=data.get("proof"),
        )


@dataclass
class Block:
    """
    A block in the chain.

    Age-based staking: stake_value increases with block age.
    """
    index: int
    timestamp: str
    chain_type: ChainType
    data: BlockData
    previous_hash: str
    nonce: int = 0
    node_id: str = ""                     # Node that mined this block

    _hash: Optional[str] = field(default=None, repr=False)

    @property
    def hash(self) -> str:
        if self._hash is None:
            self._hash = self._compute_hash()
        return self._hash

    def _compute_hash(self) -> str:
        block_string = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "chain_type": self.chain_type.value,
            "data": self.data.to_dict(),
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "node_id": self.node_id,
        }, sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()

    @property
    def age_seconds(self) -> float:
        """Age of the block in seconds"""
        block_time = datetime.fromisoformat(self.timestamp)
        return (datetime.utcnow() - block_time).total_seconds()

    @property
    def age_days(self) -> float:
        """Age of the block in days"""
        return self.age_seconds / 86400

    @property
    def stake_value(self) -> float:
        """
        Calculate staking value based on age.

        Older data has higher staking value.
        Formula: base_value * (1 + log2(age_days + 1))

        This means:
        - 1 day old: ~2x base value
        - 7 days old: ~4x base value
        - 30 days old: ~6x base value
        - 365 days old: ~9.5x base value
        """
        import math
        base_value = 1.0 + (self.data.size_bytes / 1_000_000)  # 1 base + 1 per MB
        age_multiplier = 1 + math.log2(self.age_days + 1)
        return base_value * age_multiplier

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "chain_type": self.chain_type.value,
            "data": self.data.to_dict(),
            "previous_hash": self.previous_hash,
            "hash": self.hash,
            "nonce": self.nonce,
            "node_id": self.node_id,
            "stake_value": self.stake_value,
            "age_days": self.age_days,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Block":
        block = cls(
            index=data["index"],
            timestamp=data["timestamp"],
            chain_type=ChainType(data["chain_type"]),
            data=BlockData.from_dict(data["data"]),
            previous_hash=data["previous_hash"],
            nonce=data.get("nonce", 0),
            node_id=data.get("node_id", ""),
        )
        block._hash = data.get("hash")
        return block


class GenesisBlock:
    """
    Factory for creating genesis blocks for each chain type.

    Each chain has a unique genesis block that establishes:
    - The chain's purpose and function
    - Initial parameters and configuration
    - The cryptographic anchor for the chain
    """

    @staticmethod
    def create(chain_type: ChainType, node_id: str = "genesis") -> Block:
        """Create the genesis block for a specific chain type"""

        genesis_configs = {
            ChainType.COMPUTE: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Processing tasks and computation proofs",
                    "supported_actions": ["submit_task", "complete_task", "verify_compute"],
                    "proof_type": "proof_of_compute",
                    "initial_params": {
                        "min_compute_units": 1,
                        "verification_threshold": 0.67,
                    },
                    "message": "In the beginning, there was computation.",
                },
            },
            ChainType.STORAGE: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Persistent data storage and proofs",
                    "supported_actions": ["store", "replicate", "retrieve", "delete"],
                    "proof_type": "proof_of_storage",
                    "initial_params": {
                        "min_replicas": 3,
                        "max_shard_size": 1024 * 1024 * 100,  # 100MB
                    },
                    "message": "What is stored shall persist.",
                },
            },
            ChainType.MEMORY: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Hot data and cache management",
                    "supported_actions": ["cache", "evict", "promote", "demote"],
                    "proof_type": "proof_of_availability",
                    "initial_params": {
                        "default_ttl": 3600,
                        "max_cache_size": 1024 * 1024 * 1024,  # 1GB
                    },
                    "message": "Fast access for fast minds.",
                },
            },
            ChainType.NETWORK: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Bandwidth and network transfers",
                    "supported_actions": ["transfer", "route", "relay", "tunnel"],
                    "proof_type": "proof_of_bandwidth",
                    "initial_params": {
                        "min_bandwidth_mbps": 1,
                        "relay_reward_rate": 0.001,
                    },
                    "message": "Connected nodes, connected knowledge.",
                },
            },
            ChainType.INPUT: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Data ingestion and external feeds",
                    "supported_actions": ["ingest", "validate", "transform", "subscribe"],
                    "proof_type": "proof_of_ingestion",
                    "initial_params": {
                        "validation_required": True,
                        "max_feed_rate": 1000,  # items per second
                    },
                    "message": "All knowledge flows in.",
                },
            },
            ChainType.OUTPUT: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Data delivery and result exports",
                    "supported_actions": ["deliver", "export", "stream", "publish"],
                    "proof_type": "proof_of_delivery",
                    "initial_params": {
                        "delivery_confirmation": True,
                        "retry_attempts": 3,
                    },
                    "message": "Knowledge shared is knowledge multiplied.",
                },
            },
            ChainType.CONTROL: {
                "action": "genesis",
                "payload": {
                    "chain_purpose": "Governance and system coordination",
                    "supported_actions": ["propose", "vote", "execute", "heartbeat"],
                    "proof_type": "proof_of_stake",
                    "initial_params": {
                        "voting_period": 86400 * 7,  # 7 days
                        "quorum_threshold": 0.33,
                        "approval_threshold": 0.5,
                    },
                    "message": "By consensus, we govern ourselves.",
                },
            },
        }

        config = genesis_configs[chain_type]

        genesis_data = BlockData(
            action=config["action"],
            payload=config["payload"],
            size_bytes=len(json.dumps(config["payload"])),
        )

        genesis_block = Block(
            index=0,
            timestamp=datetime.utcnow().isoformat(),
            chain_type=chain_type,
            data=genesis_data,
            previous_hash="0" * 64,
            nonce=0,
            node_id=node_id,
        )

        return genesis_block


class Chain:
    """
    A single blockchain for one of the 7 computer functions.

    Supports:
    - Full node operation (local database)
    - RPC access (connect to remote)
    - Cross-chain references
    """

    def __init__(
        self,
        chain_type: ChainType,
        db_path: Optional[str] = None,
        genesis_home: Optional[str] = None,
        node_id: str = "local",
    ):
        self.chain_type = chain_type
        self.node_id = node_id

        # Set up database path
        if db_path:
            self.db_path = Path(db_path)
        else:
            genesis_home = genesis_home or os.path.expanduser("~/.genesis")
            self.db_path = Path(genesis_home) / "chains" / chain_type.value / "chain.db"

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

        # Initialize with genesis block if empty
        if self.get_height() == 0:
            self._create_genesis_block()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_database(self):
        """Initialize the chain database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS blocks (
                idx INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                chain_type TEXT NOT NULL,
                data TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                hash TEXT NOT NULL UNIQUE,
                nonce INTEGER DEFAULT 0,
                node_id TEXT,
                stake_value REAL DEFAULT 0
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_blocks_hash ON blocks(hash)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_blocks_timestamp ON blocks(timestamp)
        """)

        # Pending transactions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending (
                id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                priority INTEGER DEFAULT 0
            )
        """)

        conn.commit()
        conn.close()

    def _create_genesis_block(self):
        """Create and store the genesis block"""
        genesis = GenesisBlock.create(self.chain_type, self.node_id)
        self._store_block(genesis)

    def _store_block(self, block: Block):
        """Store a block in the database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO blocks (idx, timestamp, chain_type, data, previous_hash, hash, nonce, node_id, stake_value)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            block.index,
            block.timestamp,
            block.chain_type.value,
            json.dumps(block.data.to_dict()),
            block.previous_hash,
            block.hash,
            block.nonce,
            block.node_id,
            block.stake_value,
        ))

        conn.commit()
        conn.close()

    def get_height(self) -> int:
        """Get the current chain height (number of blocks)"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM blocks")
        count = cursor.fetchone()["count"]
        conn.close()
        return count

    def get_block(self, index: int) -> Optional[Block]:
        """Get a block by index"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM blocks WHERE idx = ?", (index,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return Block(
                index=row["idx"],
                timestamp=row["timestamp"],
                chain_type=ChainType(row["chain_type"]),
                data=BlockData.from_dict(json.loads(row["data"])),
                previous_hash=row["previous_hash"],
                nonce=row["nonce"],
                node_id=row["node_id"],
            )
        return None

    def get_block_by_hash(self, block_hash: str) -> Optional[Block]:
        """Get a block by hash"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM blocks WHERE hash = ?", (block_hash,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return Block(
                index=row["idx"],
                timestamp=row["timestamp"],
                chain_type=ChainType(row["chain_type"]),
                data=BlockData.from_dict(json.loads(row["data"])),
                previous_hash=row["previous_hash"],
                nonce=row["nonce"],
                node_id=row["node_id"],
            )
        return None

    def get_latest_block(self) -> Optional[Block]:
        """Get the most recent block"""
        height = self.get_height()
        if height > 0:
            return self.get_block(height - 1)
        return None

    def get_genesis_block(self) -> Optional[Block]:
        """Get the genesis block"""
        return self.get_block(0)

    def mine_block(self, data: BlockData, difficulty: int = 2) -> Block:
        """
        Mine a new block with the given data.

        Args:
            data: The block data to include
            difficulty: Number of leading zeros required in hash

        Returns:
            The mined block
        """
        latest = self.get_latest_block()
        if not latest:
            raise ValueError("Chain not initialized")

        new_block = Block(
            index=latest.index + 1,
            timestamp=datetime.utcnow().isoformat(),
            chain_type=self.chain_type,
            data=data,
            previous_hash=latest.hash,
            nonce=0,
            node_id=self.node_id,
        )

        # Simple proof of work
        target = "0" * difficulty
        while not new_block.hash.startswith(target):
            new_block.nonce += 1
            new_block._hash = None  # Reset hash

        self._store_block(new_block)
        return new_block

    def add_block(self, block: Block) -> bool:
        """
        Add a block received from the network.

        Validates the block before adding.
        """
        if not self.validate_block(block):
            return False

        self._store_block(block)
        return True

    def validate_block(self, block: Block) -> bool:
        """Validate a block"""
        # Check chain type matches
        if block.chain_type != self.chain_type:
            return False

        # Check previous hash
        if block.index > 0:
            prev = self.get_block(block.index - 1)
            if not prev or block.previous_hash != prev.hash:
                return False

        # Verify hash
        if block.hash != block._compute_hash():
            return False

        return True

    def validate_chain(self) -> bool:
        """Validate the entire chain"""
        height = self.get_height()

        for i in range(1, height):
            current = self.get_block(i)
            previous = self.get_block(i - 1)

            if not current or not previous:
                return False

            if current.previous_hash != previous.hash:
                return False

            if current.hash != current._compute_hash():
                return False

        return True

    def get_recent_blocks(self, count: int = 10) -> List[Block]:
        """Get the most recent blocks"""
        height = self.get_height()
        blocks = []

        for i in range(max(0, height - count), height):
            block = self.get_block(i)
            if block:
                blocks.append(block)

        return blocks

    def get_total_stake_value(self) -> float:
        """Get total stake value of all blocks"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(stake_value) as total FROM blocks")
        result = cursor.fetchone()
        conn.close()
        return result["total"] or 0.0

    def get_blocks_by_action(self, action: str, limit: int = 100) -> List[Block]:
        """Get blocks by action type"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM blocks
            WHERE json_extract(data, '$.action') = ?
            ORDER BY idx DESC
            LIMIT ?
        """, (action, limit))
        rows = cursor.fetchall()
        conn.close()

        blocks = []
        for row in rows:
            blocks.append(Block(
                index=row["idx"],
                timestamp=row["timestamp"],
                chain_type=ChainType(row["chain_type"]),
                data=BlockData.from_dict(json.loads(row["data"])),
                previous_hash=row["previous_hash"],
                nonce=row["nonce"],
                node_id=row["node_id"],
            ))
        return blocks

    def get_stats(self) -> Dict[str, Any]:
        """Get chain statistics"""
        genesis = self.get_genesis_block()

        return {
            "chain_type": self.chain_type.value,
            "height": self.get_height(),
            "total_stake_value": self.get_total_stake_value(),
            "genesis_hash": genesis.hash if genesis else None,
            "latest_block": self.get_latest_block().to_dict() if self.get_latest_block() else None,
            "db_path": str(self.db_path),
            "is_valid": self.validate_chain(),
        }

    # ==================== Pending Transactions ====================

    def submit_transaction(self, data: BlockData, priority: int = 0) -> str:
        """Submit a transaction to be included in next block"""
        tx_id = hashlib.sha256(
            f"{data.data_hash}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pending (id, data, submitted_at, priority)
            VALUES (?, ?, ?, ?)
        """, (tx_id, json.dumps(data.to_dict()), datetime.utcnow().isoformat(), priority))
        conn.commit()
        conn.close()

        return tx_id

    def get_pending_transactions(self, limit: int = 100) -> List[Tuple[str, BlockData]]:
        """Get pending transactions"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, data FROM pending
            ORDER BY priority DESC, submitted_at ASC
            LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
        conn.close()

        return [(row["id"], BlockData.from_dict(json.loads(row["data"]))) for row in rows]

    def clear_pending(self, tx_ids: List[str]):
        """Clear processed transactions"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.executemany("DELETE FROM pending WHERE id = ?", [(tx_id,) for tx_id in tx_ids])
        conn.commit()
        conn.close()
