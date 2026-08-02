"""
Oracle EV-LLM - Evidence-Verified LLM Work Oracle

Tracks all work done on the WATTxLLM network with verifiable proofs.
Manages multiple payment models and distributes rewards fairly.

The Oracle serves as the source of truth for:
- Work completed across all 7 chains
- Compute units consumed
- Payments made and credits used
- Mining rewards earned
- NFT-based access grants

Payment Models:
1. NFT Ownership - Component NFTs grant base access
2. Subscription - Monthly/yearly plans for heavy users
3. Pay-as-you-go - Per-compute-unit billing
4. Mining Rewards - Earn credits by contributing resources
"""

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from genesis.chains.multi_chain import GENESIS_HASH


class PaymentModel(Enum):
    """Available payment models"""
    NFT = "nft"                   # NFT ownership grants access
    SUBSCRIPTION = "subscription" # Monthly/yearly plans
    PAY_AS_YOU_GO = "pay_as_you_go"  # Per-unit billing
    MINING = "mining"             # Mining rewards
    FREE = "free"                 # Free tier (limited)


class WorkStatus(Enum):
    """Status of a work request"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass
class WorkRecord:
    """
    A record of work done on the network.

    Each work record is an immutable proof of compute done,
    stored on the Oracle chain for verification.
    """
    work_id: str
    user_address: str
    chain_type: str              # Which of the 7 chains
    action: str                  # What type of work
    compute_units: float         # Units consumed
    status: WorkStatus = WorkStatus.PENDING
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None

    # Hashes for verification
    input_hash: str = ""
    output_hash: str = ""
    proof_hash: str = ""

    # Payment info
    payment_model: PaymentModel = PaymentModel.FREE
    cost_credits: float = 0.0
    paid: bool = False

    def __post_init__(self):
        if not self.proof_hash and self.output_hash:
            self.proof_hash = self._compute_proof()

    def _compute_proof(self) -> str:
        """Compute proof of work hash"""
        proof_data = f"{self.work_id}:{self.chain_type}:{self.input_hash}:{self.output_hash}"
        return hashlib.sha256(proof_data.encode()).hexdigest()

    def complete(self, output_hash: str):
        """Mark work as completed"""
        self.status = WorkStatus.COMPLETED
        self.completed_at = datetime.utcnow().isoformat()
        self.output_hash = output_hash
        self.proof_hash = self._compute_proof()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "work_id": self.work_id,
            "user_address": self.user_address,
            "chain_type": self.chain_type,
            "action": self.action,
            "compute_units": self.compute_units,
            "status": self.status.value,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "proof_hash": self.proof_hash,
            "payment_model": self.payment_model.value,
            "cost_credits": self.cost_credits,
            "paid": self.paid,
        }


@dataclass
class PaymentRecord:
    """
    A record of a payment transaction.
    """
    payment_id: str
    user_address: str
    amount: float
    currency: str = "credits"    # credits, USD, WATT, etc.
    payment_model: PaymentModel = PaymentModel.PAY_AS_YOU_GO
    status: str = "completed"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    work_ids: List[str] = field(default_factory=list)  # Associated work

    def to_dict(self) -> Dict[str, Any]:
        return {
            "payment_id": self.payment_id,
            "user_address": self.user_address,
            "amount": self.amount,
            "currency": self.currency,
            "payment_model": self.payment_model.value,
            "status": self.status,
            "created_at": self.created_at,
            "work_ids": self.work_ids,
        }


@dataclass
class SubscriptionPlan:
    """A subscription plan"""
    plan_id: str
    name: str
    price_monthly: float
    price_yearly: float
    compute_units_monthly: float
    priority_access: bool = False
    chains_allowed: List[str] = field(default_factory=lambda: ["all"])


class OracleEVLLM:
    """
    Evidence-Verified LLM Oracle

    The central oracle for tracking work and payments on WATTxLLM.
    All records are stored with cryptographic proofs for verification.
    """

    # Pricing tiers (credits per compute unit)
    PRICING = {
        "cpu": 1.0,
        "gpu": 5.0,      # GPU is more expensive
        "memory": 0.5,
        "storage": 0.2,
        "network": 0.3,
        "input": 0.1,
        "output": 0.1,
    }

    # Free tier limits (per day)
    FREE_TIER = {
        "compute_units": 100,
        "chains": ["cpu", "memory"],
    }

    # Subscription plans
    PLANS = [
        SubscriptionPlan(
            plan_id="basic",
            name="Basic",
            price_monthly=9.99,
            price_yearly=99.99,
            compute_units_monthly=10000,
        ),
        SubscriptionPlan(
            plan_id="pro",
            name="Professional",
            price_monthly=49.99,
            price_yearly=499.99,
            compute_units_monthly=100000,
            priority_access=True,
        ),
        SubscriptionPlan(
            plan_id="enterprise",
            name="Enterprise",
            price_monthly=199.99,
            price_yearly=1999.99,
            compute_units_monthly=1000000,
            priority_access=True,
        ),
    ]

    def __init__(self, genesis_home: str = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.db_path = self.genesis_home / "oracle" / "ev_llm.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize database
        self._init_db()

    def _init_db(self):
        """Initialize the SQLite database"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Work records table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS work_records (
                work_id TEXT PRIMARY KEY,
                user_address TEXT NOT NULL,
                chain_type TEXT NOT NULL,
                action TEXT NOT NULL,
                compute_units REAL NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                input_hash TEXT,
                output_hash TEXT,
                proof_hash TEXT,
                payment_model TEXT,
                cost_credits REAL,
                paid INTEGER DEFAULT 0
            )
        """)

        # Payment records table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payment_records (
                payment_id TEXT PRIMARY KEY,
                user_address TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                payment_model TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                work_ids TEXT
            )
        """)

        # User subscriptions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                user_address TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL,
                started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                units_used_this_period REAL DEFAULT 0,
                active INTEGER DEFAULT 1
            )
        """)

        # Mining rewards table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mining_rewards (
                reward_id TEXT PRIMARY KEY,
                user_address TEXT NOT NULL,
                credits_earned REAL NOT NULL,
                resource_contributed TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_user ON work_records(user_address)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_status ON work_records(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_chain ON work_records(chain_type)")

        conn.commit()
        conn.close()

    # ==================== Work Tracking ====================

    def create_work_record(
        self,
        user_address: str,
        chain_type: str,
        action: str,
        input_hash: str,
        estimated_units: float = 1.0,
    ) -> WorkRecord:
        """Create a new work record"""
        work_id = hashlib.sha256(
            f"{user_address}:{chain_type}:{action}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        # Determine payment model and cost
        payment_model = self._get_user_payment_model(user_address)
        cost = self._calculate_cost(chain_type, estimated_units, payment_model)

        record = WorkRecord(
            work_id=work_id,
            user_address=user_address,
            chain_type=chain_type,
            action=action,
            compute_units=estimated_units,
            input_hash=input_hash,
            payment_model=payment_model,
            cost_credits=cost,
        )

        self._save_work_record(record)
        return record

    def complete_work(self, work_id: str, output_hash: str, actual_units: float = None):
        """Mark work as completed"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM work_records WHERE work_id = ?", (work_id,))
        row = cursor.fetchone()

        if row:
            now = datetime.utcnow().isoformat()
            final_units = actual_units if actual_units else row["compute_units"]
            cost = self._calculate_cost(
                row["chain_type"],
                final_units,
                PaymentModel(row["payment_model"])
            )

            # Compute proof
            proof_data = f"{work_id}:{row['chain_type']}:{row['input_hash']}:{output_hash}"
            proof_hash = hashlib.sha256(proof_data.encode()).hexdigest()

            cursor.execute("""
                UPDATE work_records
                SET status = ?, completed_at = ?, output_hash = ?,
                    proof_hash = ?, compute_units = ?, cost_credits = ?
                WHERE work_id = ?
            """, (
                WorkStatus.COMPLETED.value,
                now,
                output_hash,
                proof_hash,
                final_units,
                cost,
                work_id,
            ))

            conn.commit()

        conn.close()

    def _save_work_record(self, record: WorkRecord):
        """Save a work record to database"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO work_records
            (work_id, user_address, chain_type, action, compute_units, status,
             created_at, completed_at, input_hash, output_hash, proof_hash,
             payment_model, cost_credits, paid)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record.work_id,
            record.user_address,
            record.chain_type,
            record.action,
            record.compute_units,
            record.status.value,
            record.created_at,
            record.completed_at,
            record.input_hash,
            record.output_hash,
            record.proof_hash,
            record.payment_model.value,
            record.cost_credits,
            1 if record.paid else 0,
        ))

        conn.commit()
        conn.close()

    def get_work_record(self, work_id: str) -> Optional[WorkRecord]:
        """Get a work record by ID"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM work_records WHERE work_id = ?", (work_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return WorkRecord(
                work_id=row["work_id"],
                user_address=row["user_address"],
                chain_type=row["chain_type"],
                action=row["action"],
                compute_units=row["compute_units"],
                status=WorkStatus(row["status"]),
                created_at=row["created_at"],
                completed_at=row["completed_at"],
                input_hash=row["input_hash"],
                output_hash=row["output_hash"],
                proof_hash=row["proof_hash"],
                payment_model=PaymentModel(row["payment_model"]),
                cost_credits=row["cost_credits"],
                paid=bool(row["paid"]),
            )
        return None

    def get_user_work_history(
        self,
        user_address: str,
        limit: int = 100,
    ) -> List[WorkRecord]:
        """Get work history for a user"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM work_records
            WHERE user_address = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (user_address, limit))

        records = []
        for row in cursor.fetchall():
            records.append(WorkRecord(
                work_id=row["work_id"],
                user_address=row["user_address"],
                chain_type=row["chain_type"],
                action=row["action"],
                compute_units=row["compute_units"],
                status=WorkStatus(row["status"]),
                created_at=row["created_at"],
                completed_at=row["completed_at"],
                input_hash=row["input_hash"],
                output_hash=row["output_hash"],
                proof_hash=row["proof_hash"],
                payment_model=PaymentModel(row["payment_model"]),
                cost_credits=row["cost_credits"],
                paid=bool(row["paid"]),
            ))

        conn.close()
        return records

    # ==================== Pricing ====================

    def _calculate_cost(
        self,
        chain_type: str,
        compute_units: float,
        payment_model: PaymentModel,
    ) -> float:
        """Calculate cost for work"""
        base_rate = self.PRICING.get(chain_type, 1.0)
        base_cost = base_rate * compute_units

        # Discounts based on payment model
        if payment_model == PaymentModel.NFT:
            return base_cost * 0.8  # 20% discount for NFT holders
        elif payment_model == PaymentModel.SUBSCRIPTION:
            return 0  # Included in subscription
        elif payment_model == PaymentModel.MINING:
            return base_cost * 0.5  # 50% discount for miners
        elif payment_model == PaymentModel.FREE:
            return 0  # Free tier
        else:
            return base_cost

    def _get_user_payment_model(self, user_address: str) -> PaymentModel:
        """Determine user's payment model"""
        # Check for active subscription
        if self._has_active_subscription(user_address):
            return PaymentModel.SUBSCRIPTION

        # Check for NFT ownership (would integrate with NFTRegistry)
        # For now, default to pay-as-you-go
        return PaymentModel.PAY_AS_YOU_GO

    def _has_active_subscription(self, user_address: str) -> bool:
        """Check if user has active subscription"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM subscriptions
            WHERE user_address = ? AND active = 1 AND expires_at > ?
        """, (user_address, datetime.utcnow().isoformat()))

        result = cursor.fetchone()
        conn.close()
        return result is not None

    # ==================== Subscriptions ====================

    def create_subscription(
        self,
        user_address: str,
        plan_id: str,
        months: int = 1,
    ) -> Dict[str, Any]:
        """Create a subscription for a user"""
        plan = next((p for p in self.PLANS if p.plan_id == plan_id), None)
        if not plan:
            raise ValueError(f"Unknown plan: {plan_id}")

        now = datetime.utcnow()
        expires = now + timedelta(days=30 * months)

        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO subscriptions
            (user_address, plan_id, started_at, expires_at, units_used_this_period, active)
            VALUES (?, ?, ?, ?, 0, 1)
        """, (
            user_address,
            plan_id,
            now.isoformat(),
            expires.isoformat(),
        ))

        conn.commit()
        conn.close()

        return {
            "user_address": user_address,
            "plan": plan.name,
            "started_at": now.isoformat(),
            "expires_at": expires.isoformat(),
            "monthly_units": plan.compute_units_monthly,
        }

    # ==================== Mining Rewards ====================

    def record_mining_reward(
        self,
        user_address: str,
        credits_earned: float,
        resource_contributed: str,
    ) -> Dict[str, Any]:
        """Record mining rewards for a user"""
        reward_id = hashlib.sha256(
            f"{user_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO mining_rewards
            (reward_id, user_address, credits_earned, resource_contributed, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            reward_id,
            user_address,
            credits_earned,
            resource_contributed,
            datetime.utcnow().isoformat(),
        ))

        conn.commit()
        conn.close()

        return {
            "reward_id": reward_id,
            "user_address": user_address,
            "credits_earned": credits_earned,
            "resource": resource_contributed,
        }

    def get_mining_total(self, user_address: str) -> float:
        """Get total mining rewards for a user"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT SUM(credits_earned) FROM mining_rewards
            WHERE user_address = ?
        """, (user_address,))

        result = cursor.fetchone()[0]
        conn.close()
        return result or 0.0

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get Oracle statistics"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Work stats
        cursor.execute("SELECT COUNT(*), SUM(compute_units), SUM(cost_credits) FROM work_records")
        work_row = cursor.fetchone()

        # By chain
        cursor.execute("""
            SELECT chain_type, COUNT(*), SUM(compute_units)
            FROM work_records
            GROUP BY chain_type
        """)
        chain_stats = {row[0]: {"count": row[1], "units": row[2]} for row in cursor.fetchall()}

        # Users
        cursor.execute("SELECT COUNT(DISTINCT user_address) FROM work_records")
        unique_users = cursor.fetchone()[0]

        # Subscriptions
        cursor.execute("SELECT COUNT(*) FROM subscriptions WHERE active = 1")
        active_subs = cursor.fetchone()[0]

        # Mining
        cursor.execute("SELECT SUM(credits_earned) FROM mining_rewards")
        total_mined = cursor.fetchone()[0] or 0

        conn.close()

        return {
            "genesis_hash": GENESIS_HASH,
            "total_work_records": work_row[0] or 0,
            "total_compute_units": work_row[1] or 0,
            "total_credits_billed": work_row[2] or 0,
            "unique_users": unique_users,
            "active_subscriptions": active_subs,
            "total_mined_credits": total_mined,
            "chain_stats": chain_stats,
        }

    def verify_work(self, work_id: str) -> Dict[str, Any]:
        """Verify a work record's proof"""
        record = self.get_work_record(work_id)
        if not record:
            return {"verified": False, "error": "Work record not found"}

        if record.status != WorkStatus.COMPLETED:
            return {"verified": False, "error": "Work not completed"}

        # Recompute proof
        proof_data = f"{record.work_id}:{record.chain_type}:{record.input_hash}:{record.output_hash}"
        computed_proof = hashlib.sha256(proof_data.encode()).hexdigest()

        verified = computed_proof == record.proof_hash

        return {
            "verified": verified,
            "work_id": record.work_id,
            "proof_hash": record.proof_hash,
            "computed_proof": computed_proof,
            "chain_type": record.chain_type,
            "compute_units": record.compute_units,
        }
