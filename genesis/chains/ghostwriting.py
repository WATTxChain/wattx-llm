"""
Ghostwriting Blocks - Changeable State Before Permanent Staking

"What is written can be unwritten, until it is etched in stone."

GHOSTWRITING MECHANISM:
- Blocks have a CHANGEABLE state for up to 500 blocks
- During this window, data can be modified or removed
- SetToFee pays miners/stakers an incentive per transaction
- After 500 blocks, data becomes PERMANENTLY STAKED
- Users can "ghost" their data by moving it every 498-499 blocks
- This allows users to NEVER have permanently staked data if desired

STATES:
1. GHOST    - Block is in changeable window (0-499 blocks old)
2. LIMINAL  - Block is approaching permanence (498-499 blocks old)
3. STAKED   - Block is permanently staked (500+ blocks old)

GHOSTWRITING OPTIONS:
- REMOVE: Delete data before it stakes
- MODIFY: Change data before it stakes
- MIGRATE: Move data to fresh block (reset the 500 counter)
- STAKE: Let data become permanent

This implements Commandment VII: "MINIMIZE PERMANENT DATA"
"""

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from genesis.chains.multi_chain import ChainType, BlockData, GENESIS_HASH


class BlockState(Enum):
    """State of a block in the ghostwriting system"""
    GHOST = "ghost"         # Changeable (0-497 blocks)
    LIMINAL = "liminal"     # Approaching permanence (498-499 blocks)
    STAKED = "staked"       # Permanently staked (500+ blocks)
    REMOVED = "removed"     # Data was removed before staking


class GhostAction(Enum):
    """Actions that can be taken on ghost blocks"""
    REMOVE = "remove"       # Delete data entirely
    MODIFY = "modify"       # Change data content
    MIGRATE = "migrate"     # Move to fresh block (reset counter)
    STAKE = "stake"         # Force immediate staking


# Configuration
GHOST_WINDOW = 500          # Blocks before permanent staking
LIMINAL_START = 498         # When liminal state begins
BASE_FEE_PER_TX = 0.001     # Base fee in credits per transaction
MINER_INCENTIVE_RATIO = 0.7 # 70% of fees go to miners/stakers


@dataclass
class GhostBlock:
    """
    A block in the ghostwriting system.

    Ghost blocks can be modified until they reach STAKED state.
    """
    block_id: str
    chain_type: ChainType
    data: BlockData
    created_at_height: int          # Chain height when created
    current_height: int = 0         # Current chain height
    state: BlockState = BlockState.GHOST
    migrations: int = 0             # Number of times migrated
    owner_address: str = ""
    fee_paid: float = 0.0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    modified_at: Optional[str] = None

    @property
    def blocks_until_stake(self) -> int:
        """Blocks remaining before permanent staking"""
        age = self.current_height - self.created_at_height
        return max(0, GHOST_WINDOW - age)

    @property
    def age_blocks(self) -> int:
        """Age in blocks"""
        return self.current_height - self.created_at_height

    def update_state(self, current_height: int):
        """Update block state based on current chain height"""
        self.current_height = current_height
        age = self.age_blocks

        if self.state == BlockState.REMOVED:
            return  # Removed blocks stay removed

        if age >= GHOST_WINDOW:
            self.state = BlockState.STAKED
        elif age >= LIMINAL_START:
            self.state = BlockState.LIMINAL
        else:
            self.state = BlockState.GHOST

    def can_modify(self) -> bool:
        """Check if block can still be modified"""
        return self.state in (BlockState.GHOST, BlockState.LIMINAL)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "chain_type": self.chain_type.value,
            "data": self.data.to_dict(),
            "created_at_height": self.created_at_height,
            "current_height": self.current_height,
            "state": self.state.value,
            "blocks_until_stake": self.blocks_until_stake,
            "age_blocks": self.age_blocks,
            "migrations": self.migrations,
            "owner_address": self.owner_address,
            "fee_paid": self.fee_paid,
            "created_at": self.created_at,
            "modified_at": self.modified_at,
        }


@dataclass
class FeeRecord:
    """Record of a fee payment"""
    fee_id: str
    block_id: str
    action: GhostAction
    total_fee: float
    miner_share: float              # Goes to miners/stakers
    network_share: float            # Goes to network
    payer_address: str
    recipient_address: str          # Miner/staker who processes
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fee_id": self.fee_id,
            "block_id": self.block_id,
            "action": self.action.value,
            "total_fee": self.total_fee,
            "miner_share": self.miner_share,
            "network_share": self.network_share,
            "payer_address": self.payer_address,
            "recipient_address": self.recipient_address,
            "created_at": self.created_at,
        }


class GhostwritingManager:
    """
    Manages ghostwriting blocks across all chains.

    Provides:
    - Block state tracking
    - Fee calculation and distribution
    - Migration handling
    - Automatic state transitions
    """

    def __init__(self, genesis_home: str = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.db_path = self.genesis_home / "chains" / "ghostwriting.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_db()

    def _init_db(self):
        """Initialize database"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Ghost blocks table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ghost_blocks (
                block_id TEXT PRIMARY KEY,
                chain_type TEXT NOT NULL,
                data TEXT NOT NULL,
                created_at_height INTEGER NOT NULL,
                current_height INTEGER DEFAULT 0,
                state TEXT NOT NULL,
                migrations INTEGER DEFAULT 0,
                owner_address TEXT,
                fee_paid REAL DEFAULT 0,
                created_at TEXT NOT NULL,
                modified_at TEXT
            )
        """)

        # Fee records table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fee_records (
                fee_id TEXT PRIMARY KEY,
                block_id TEXT NOT NULL,
                action TEXT NOT NULL,
                total_fee REAL NOT NULL,
                miner_share REAL NOT NULL,
                network_share REAL NOT NULL,
                payer_address TEXT NOT NULL,
                recipient_address TEXT,
                created_at TEXT NOT NULL
            )
        """)

        # Miner rewards table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS miner_rewards (
                miner_address TEXT NOT NULL,
                total_earned REAL DEFAULT 0,
                transactions_processed INTEGER DEFAULT 0,
                last_reward_at TEXT,
                PRIMARY KEY (miner_address)
            )
        """)

        # Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ghost_state ON ghost_blocks(state)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ghost_owner ON ghost_blocks(owner_address)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ghost_chain ON ghost_blocks(chain_type)")

        conn.commit()
        conn.close()

    # ==================== BLOCK OPERATIONS ====================

    def create_ghost_block(
        self,
        chain_type: ChainType,
        data: BlockData,
        current_height: int,
        owner_address: str,
    ) -> GhostBlock:
        """
        Create a new ghost block.

        The block starts in GHOST state and can be modified for 500 blocks.
        """
        block_id = hashlib.sha256(
            f"{chain_type.value}:{owner_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        block = GhostBlock(
            block_id=block_id,
            chain_type=chain_type,
            data=data,
            created_at_height=current_height,
            current_height=current_height,
            state=BlockState.GHOST,
            owner_address=owner_address,
        )

        self._save_block(block)
        return block

    def get_block(self, block_id: str, current_height: int = None) -> Optional[GhostBlock]:
        """Get a ghost block by ID"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM ghost_blocks WHERE block_id = ?", (block_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            block = GhostBlock(
                block_id=row["block_id"],
                chain_type=ChainType(row["chain_type"]),
                data=BlockData.from_dict(json.loads(row["data"])),
                created_at_height=row["created_at_height"],
                current_height=row["current_height"],
                state=BlockState(row["state"]),
                migrations=row["migrations"],
                owner_address=row["owner_address"],
                fee_paid=row["fee_paid"],
                created_at=row["created_at"],
                modified_at=row["modified_at"],
            )

            # Update state if current height provided
            if current_height:
                block.update_state(current_height)
                self._save_block(block)

            return block
        return None

    def _save_block(self, block: GhostBlock):
        """Save a ghost block to database"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO ghost_blocks
            (block_id, chain_type, data, created_at_height, current_height,
             state, migrations, owner_address, fee_paid, created_at, modified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            block.block_id,
            block.chain_type.value,
            json.dumps(block.data.to_dict()),
            block.created_at_height,
            block.current_height,
            block.state.value,
            block.migrations,
            block.owner_address,
            block.fee_paid,
            block.created_at,
            block.modified_at,
        ))

        conn.commit()
        conn.close()

    # ==================== GHOSTWRITING ACTIONS ====================

    def remove_data(
        self,
        block_id: str,
        payer_address: str,
        current_height: int,
        miner_address: str = None,
    ) -> Tuple[bool, str, Optional[FeeRecord]]:
        """
        Remove data from a ghost block before it stakes.

        Returns (success, message, fee_record)
        """
        block = self.get_block(block_id, current_height)

        if not block:
            return (False, "Block not found", None)

        if not block.can_modify():
            return (False, f"Block is already {block.state.value}", None)

        if block.owner_address != payer_address:
            return (False, "Not the block owner", None)

        # Calculate and record fee
        fee_record = self._process_fee(
            block, GhostAction.REMOVE, payer_address, miner_address
        )

        # Remove the data
        block.state = BlockState.REMOVED
        block.data = BlockData(action="removed", payload={"removed_at": current_height})
        block.modified_at = datetime.utcnow().isoformat()

        self._save_block(block)

        return (True, "Data removed successfully", fee_record)

    def modify_data(
        self,
        block_id: str,
        new_data: BlockData,
        payer_address: str,
        current_height: int,
        miner_address: str = None,
    ) -> Tuple[bool, str, Optional[FeeRecord]]:
        """
        Modify data in a ghost block before it stakes.

        Returns (success, message, fee_record)
        """
        block = self.get_block(block_id, current_height)

        if not block:
            return (False, "Block not found", None)

        if not block.can_modify():
            return (False, f"Block is already {block.state.value}", None)

        if block.owner_address != payer_address:
            return (False, "Not the block owner", None)

        # Calculate and record fee
        fee_record = self._process_fee(
            block, GhostAction.MODIFY, payer_address, miner_address
        )

        # Modify the data
        block.data = new_data
        block.modified_at = datetime.utcnow().isoformat()

        self._save_block(block)

        return (True, "Data modified successfully", fee_record)

    def migrate_data(
        self,
        block_id: str,
        payer_address: str,
        current_height: int,
        miner_address: str = None,
    ) -> Tuple[bool, str, Optional[GhostBlock], Optional[FeeRecord]]:
        """
        Migrate data to a fresh block (reset the 500 block counter).

        This is the "ghostwriting forever" option - users can keep
        migrating every 498-499 blocks to NEVER have staked data.

        Returns (success, message, new_block, fee_record)
        """
        block = self.get_block(block_id, current_height)

        if not block:
            return (False, "Block not found", None, None)

        if not block.can_modify():
            return (False, f"Block is already {block.state.value}", None, None)

        if block.owner_address != payer_address:
            return (False, "Not the block owner", None, None)

        # Calculate and record fee (slightly higher for migration)
        fee_record = self._process_fee(
            block, GhostAction.MIGRATE, payer_address, miner_address
        )

        # Mark old block as removed
        block.state = BlockState.REMOVED
        block.data = BlockData(
            action="migrated",
            payload={"migrated_at": current_height, "reason": "ghostwriting"}
        )
        block.modified_at = datetime.utcnow().isoformat()
        self._save_block(block)

        # Create new ghost block with same data
        new_block = GhostBlock(
            block_id=hashlib.sha256(
                f"migrate:{block_id}:{current_height}".encode()
            ).hexdigest()[:16],
            chain_type=block.chain_type,
            data=BlockData(
                action=block.data.action,
                payload={
                    **block.data.payload,
                    "migrated_from": block_id,
                    "migration_count": block.migrations + 1,
                },
            ),
            created_at_height=current_height,
            current_height=current_height,
            state=BlockState.GHOST,
            migrations=block.migrations + 1,
            owner_address=payer_address,
        )

        self._save_block(new_block)

        return (True, f"Data migrated to new block (migration #{new_block.migrations})", new_block, fee_record)

    def force_stake(
        self,
        block_id: str,
        payer_address: str,
        current_height: int,
    ) -> Tuple[bool, str]:
        """
        Force a block to stake immediately (skip the waiting period).

        No fee required - user is choosing to make data permanent.
        """
        block = self.get_block(block_id, current_height)

        if not block:
            return (False, "Block not found")

        if block.state == BlockState.STAKED:
            return (False, "Block is already staked")

        if block.state == BlockState.REMOVED:
            return (False, "Block was removed")

        if block.owner_address != payer_address:
            return (False, "Not the block owner")

        block.state = BlockState.STAKED
        block.modified_at = datetime.utcnow().isoformat()
        self._save_block(block)

        return (True, "Block staked permanently")

    # ==================== FEE HANDLING ====================

    def _process_fee(
        self,
        block: GhostBlock,
        action: GhostAction,
        payer_address: str,
        miner_address: str = None,
    ) -> FeeRecord:
        """Calculate and record fee for an action"""
        # Fee calculation based on action type
        action_multipliers = {
            GhostAction.REMOVE: 1.0,
            GhostAction.MODIFY: 1.5,
            GhostAction.MIGRATE: 2.0,  # Higher fee for migration
            GhostAction.STAKE: 0.0,    # No fee for staking
        }

        # Urgency multiplier (higher fee closer to staking deadline)
        urgency = 1.0
        if block.blocks_until_stake < 10:
            urgency = 2.0  # Double fee in last 10 blocks
        elif block.blocks_until_stake < 50:
            urgency = 1.5

        base_fee = BASE_FEE_PER_TX * action_multipliers.get(action, 1.0) * urgency
        miner_share = base_fee * MINER_INCENTIVE_RATIO
        network_share = base_fee * (1 - MINER_INCENTIVE_RATIO)

        fee_id = hashlib.sha256(
            f"{block.block_id}:{action.value}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        fee_record = FeeRecord(
            fee_id=fee_id,
            block_id=block.block_id,
            action=action,
            total_fee=base_fee,
            miner_share=miner_share,
            network_share=network_share,
            payer_address=payer_address,
            recipient_address=miner_address or "network_pool",
        )

        # Save fee record
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO fee_records
            (fee_id, block_id, action, total_fee, miner_share, network_share,
             payer_address, recipient_address, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            fee_record.fee_id,
            fee_record.block_id,
            fee_record.action.value,
            fee_record.total_fee,
            fee_record.miner_share,
            fee_record.network_share,
            fee_record.payer_address,
            fee_record.recipient_address,
            fee_record.created_at,
        ))

        # Update miner rewards if applicable
        if miner_address:
            cursor.execute("""
                INSERT INTO miner_rewards (miner_address, total_earned, transactions_processed, last_reward_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(miner_address) DO UPDATE SET
                    total_earned = total_earned + ?,
                    transactions_processed = transactions_processed + 1,
                    last_reward_at = ?
            """, (
                miner_address,
                miner_share,
                fee_record.created_at,
                miner_share,
                fee_record.created_at,
            ))

        # Update block fee total
        block.fee_paid += base_fee

        conn.commit()
        conn.close()

        return fee_record

    def calculate_fee(
        self,
        block_id: str,
        action: GhostAction,
        current_height: int,
    ) -> Dict[str, float]:
        """Calculate fee for an action without executing"""
        block = self.get_block(block_id, current_height)
        if not block:
            return {"error": "Block not found"}

        action_multipliers = {
            GhostAction.REMOVE: 1.0,
            GhostAction.MODIFY: 1.5,
            GhostAction.MIGRATE: 2.0,
            GhostAction.STAKE: 0.0,
        }

        urgency = 1.0
        if block.blocks_until_stake < 10:
            urgency = 2.0
        elif block.blocks_until_stake < 50:
            urgency = 1.5

        base_fee = BASE_FEE_PER_TX * action_multipliers.get(action, 1.0) * urgency

        return {
            "action": action.value,
            "base_fee": base_fee,
            "miner_share": base_fee * MINER_INCENTIVE_RATIO,
            "network_share": base_fee * (1 - MINER_INCENTIVE_RATIO),
            "urgency_multiplier": urgency,
            "blocks_until_stake": block.blocks_until_stake,
        }

    # ==================== QUERIES ====================

    def get_ghost_blocks(
        self,
        owner_address: str = None,
        chain_type: ChainType = None,
        state: BlockState = None,
        current_height: int = None,
    ) -> List[GhostBlock]:
        """Get ghost blocks with optional filters"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        query = "SELECT * FROM ghost_blocks WHERE 1=1"
        params = []

        if owner_address:
            query += " AND owner_address = ?"
            params.append(owner_address)

        if chain_type:
            query += " AND chain_type = ?"
            params.append(chain_type.value)

        if state:
            query += " AND state = ?"
            params.append(state.value)

        cursor.execute(query, params)

        blocks = []
        for row in cursor.fetchall():
            block = GhostBlock(
                block_id=row["block_id"],
                chain_type=ChainType(row["chain_type"]),
                data=BlockData.from_dict(json.loads(row["data"])),
                created_at_height=row["created_at_height"],
                current_height=row["current_height"],
                state=BlockState(row["state"]),
                migrations=row["migrations"],
                owner_address=row["owner_address"],
                fee_paid=row["fee_paid"],
                created_at=row["created_at"],
                modified_at=row["modified_at"],
            )

            if current_height:
                block.update_state(current_height)

            blocks.append(block)

        conn.close()
        return blocks

    def get_liminal_blocks(self, current_height: int) -> List[GhostBlock]:
        """Get blocks approaching staking deadline (for alerts)"""
        blocks = self.get_ghost_blocks(current_height=current_height)
        return [b for b in blocks if b.state == BlockState.LIMINAL]

    def get_miner_rewards(self, miner_address: str) -> Dict[str, Any]:
        """Get reward summary for a miner"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM miner_rewards WHERE miner_address = ?",
            (miner_address,)
        )
        row = cursor.fetchone()
        conn.close()

        if row:
            return {
                "miner_address": row["miner_address"],
                "total_earned": row["total_earned"],
                "transactions_processed": row["transactions_processed"],
                "last_reward_at": row["last_reward_at"],
            }
        return {"miner_address": miner_address, "total_earned": 0, "transactions_processed": 0}

    def get_stats(self) -> Dict[str, Any]:
        """Get ghostwriting statistics"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Block stats
        cursor.execute("SELECT state, COUNT(*) FROM ghost_blocks GROUP BY state")
        state_counts = {row[0]: row[1] for row in cursor.fetchall()}

        # Fee stats
        cursor.execute("SELECT SUM(total_fee), SUM(miner_share) FROM fee_records")
        fee_row = cursor.fetchone()

        # Migration stats
        cursor.execute("SELECT SUM(migrations), MAX(migrations) FROM ghost_blocks")
        migration_row = cursor.fetchone()

        conn.close()

        return {
            "blocks_by_state": state_counts,
            "total_fees_collected": fee_row[0] or 0,
            "total_miner_rewards": fee_row[1] or 0,
            "total_migrations": migration_row[0] or 0,
            "max_migrations_single_block": migration_row[1] or 0,
            "ghost_window_blocks": GHOST_WINDOW,
            "liminal_start_block": LIMINAL_START,
        }


# ============================================================================
# AUTOMATIC GHOSTWRITING - Keep data forever ghost
# ============================================================================

class AutoGhostwriter:
    """
    Automatic ghostwriting service.

    Monitors blocks approaching staking deadline and automatically
    migrates them to keep data in GHOST state forever.

    This is for users who NEVER want their data to become permanent.
    """

    def __init__(self, manager: GhostwritingManager):
        self.manager = manager
        self._subscribed_blocks: Dict[str, str] = {}  # block_id -> owner

    def subscribe(self, block_id: str, owner_address: str):
        """Subscribe a block to automatic ghostwriting"""
        self._subscribed_blocks[block_id] = owner_address

    def unsubscribe(self, block_id: str):
        """Unsubscribe a block from automatic ghostwriting"""
        if block_id in self._subscribed_blocks:
            del self._subscribed_blocks[block_id]

    def check_and_migrate(self, current_height: int, miner_address: str = None) -> List[str]:
        """
        Check subscribed blocks and migrate any approaching deadline.

        Called periodically (e.g., every block).
        Returns list of migrated block IDs.
        """
        migrated = []

        for block_id, owner in list(self._subscribed_blocks.items()):
            block = self.manager.get_block(block_id, current_height)

            if not block:
                self.unsubscribe(block_id)
                continue

            # Migrate at block 498 to be safe
            if block.blocks_until_stake <= 2 and block.can_modify():
                success, msg, new_block, _ = self.manager.migrate_data(
                    block_id, owner, current_height, miner_address
                )

                if success and new_block:
                    # Update subscription to new block
                    self.unsubscribe(block_id)
                    self.subscribe(new_block.block_id, owner)
                    migrated.append(new_block.block_id)

        return migrated

    def get_subscribed_blocks(self) -> List[str]:
        """Get list of subscribed block IDs"""
        return list(self._subscribed_blocks.keys())
