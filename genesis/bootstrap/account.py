"""
GH0ST_B0Y Account Management

Handles user account creation, activation after payment, and instance management.
Each account gets their own decentralized LLM instance similar to Claude Code.
"""

import hashlib
import json
import logging
import os
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from genesis.bootstrap.dev_fund import (
    DevFund,
    DevFundPayment,
    PaymentStatus,
    get_dev_fund,
    ACCOUNT_CREATION_FEE,
)

logger = logging.getLogger(__name__)


class AccountStatus(Enum):
    """Account lifecycle status"""
    PENDING_PAYMENT = "pending_payment"    # Awaiting 100 GHOST donation
    PAYMENT_RECEIVED = "payment_received"  # Payment seen, awaiting confirmations
    ACTIVATING = "activating"              # Installing genesis files
    ACTIVE = "active"                      # Fully operational
    SUSPENDED = "suspended"                # Temporarily disabled
    ARCHIVED = "archived"                  # Permanently disabled


@dataclass
class GhostAccount:
    """
    A GH0ST_B0Y user account.

    Each account represents a unique decentralized LLM instance with:
    - Own genesis chain fork
    - Own view key for data encryption
    - Own local storage
    - Access to shared network resources
    """
    account_id: str
    created_at: str
    status: AccountStatus
    ghost_address: str                     # User's GHOST address for receiving
    view_key_public: str                   # Public view key for this instance
    view_key_private: Optional[str]        # Private view key (encrypted)
    payment_id: Optional[str]              # Dev fund payment ID
    activated_at: Optional[str]
    genesis_hash: Optional[str]            # This instance's genesis block hash
    instance_name: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "account_id": self.account_id,
            "created_at": self.created_at,
            "status": self.status.value,
            "ghost_address": self.ghost_address,
            "view_key_public": self.view_key_public,
            "payment_id": self.payment_id,
            "activated_at": self.activated_at,
            "genesis_hash": self.genesis_hash,
            "instance_name": self.instance_name,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GhostAccount":
        return cls(
            account_id=data["account_id"],
            created_at=data["created_at"],
            status=AccountStatus(data["status"]),
            ghost_address=data["ghost_address"],
            view_key_public=data["view_key_public"],
            view_key_private=data.get("view_key_private"),
            payment_id=data.get("payment_id"),
            activated_at=data.get("activated_at"),
            genesis_hash=data.get("genesis_hash"),
            instance_name=data.get("instance_name", "GH0ST_B0Y"),
            metadata=data.get("metadata", {}),
        )


class AccountManager:
    """
    Manages GH0ST_B0Y accounts and their lifecycle.

    Flow:
    1. User requests account creation
    2. Generate account with view keys
    3. Create payment request (100 GHOST to dev fund)
    4. User sends payment
    5. Verify payment on GHOST blockchain
    6. Install genesis files and base code
    7. Activate account
    """

    def __init__(self, genesis_home: Optional[str] = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.db_path = self.genesis_home / "accounts" / "accounts.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self.dev_fund = get_dev_fund()

        logger.info(f"AccountManager initialized at {self.db_path}")

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize the accounts database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                account_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                ghost_address TEXT NOT NULL,
                view_key_public TEXT NOT NULL,
                view_key_private_encrypted TEXT,
                payment_id TEXT,
                activated_at TEXT,
                genesis_hash TEXT,
                instance_name TEXT DEFAULT 'GH0ST_B0Y',
                metadata TEXT DEFAULT '{}'
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_accounts_status ON accounts(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_accounts_ghost_addr ON accounts(ghost_address)")

        conn.commit()
        conn.close()

    def create_account(
        self,
        ghost_address: str,
        instance_name: str = "GH0ST_B0Y",
    ) -> tuple[GhostAccount, DevFundPayment]:
        """
        Create a new GH0ST_B0Y account.

        Returns the account and payment request for the 100 GHOST dev fund donation.
        """
        # Generate unique account ID
        account_id = self._generate_account_id(ghost_address)

        # Generate view key pair for this instance
        view_key_private, view_key_public = self._generate_view_keys()

        # Create account
        account = GhostAccount(
            account_id=account_id,
            created_at=datetime.utcnow().isoformat() + "Z",
            status=AccountStatus.PENDING_PAYMENT,
            ghost_address=ghost_address,
            view_key_public=view_key_public,
            view_key_private=view_key_private,  # Will be encrypted before storage
            payment_id=None,
            activated_at=None,
            genesis_hash=None,
            instance_name=instance_name,
            metadata={
                "creation_fee": ACCOUNT_CREATION_FEE,
                "version": "1.0.0",
            },
        )

        # Create payment request
        payment = self.dev_fund.create_payment_request(account_id)
        account.payment_id = payment.payment_id

        # Store account (encrypt private key first)
        self._store_account(account)

        logger.info(f"Account created: {account_id}, awaiting {ACCOUNT_CREATION_FEE} GHOST payment")

        return account, payment

    def get_account(self, account_id: str) -> Optional[GhostAccount]:
        """Get an account by ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE account_id = ?", (account_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return self._row_to_account(row)
        return None

    def get_account_by_ghost_address(self, ghost_address: str) -> Optional[GhostAccount]:
        """Get an account by GHOST address"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE ghost_address = ?", (ghost_address,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return self._row_to_account(row)
        return None

    def submit_payment(self, account_id: str, tx_hash: str) -> bool:
        """
        Submit a payment transaction hash for verification.

        User calls this after sending 100 GHOST to dev fund.
        """
        account = self.get_account(account_id)
        if not account or not account.payment_id:
            logger.error(f"Account not found or no payment ID: {account_id}")
            return False

        if self.dev_fund.submit_tx_hash(account.payment_id, tx_hash):
            account.status = AccountStatus.PAYMENT_RECEIVED
            self._update_account(account)
            logger.info(f"Payment submitted for account {account_id}")
            return True

        return False

    def check_and_activate(self, account_id: str) -> Optional[GhostAccount]:
        """
        Check payment status and activate account if confirmed.

        Returns updated account or None if not found.
        """
        account = self.get_account(account_id)
        if not account:
            return None

        # Check if already active
        if account.status == AccountStatus.ACTIVE:
            return account

        # Check payment status
        if account.payment_id:
            if self.dev_fund.is_payment_confirmed(account.payment_id):
                return self._activate_account(account)
            else:
                payment = self.dev_fund.check_payment_status(account.payment_id)
                if payment and payment.status == PaymentStatus.CONFIRMING:
                    account.status = AccountStatus.PAYMENT_RECEIVED
                    account.metadata["confirmations"] = payment.confirmations
                    self._update_account(account)

        return account

    def _activate_account(self, account: GhostAccount) -> GhostAccount:
        """
        Activate an account after payment confirmation.

        This triggers the genesis installation process.
        """
        account.status = AccountStatus.ACTIVATING
        self._update_account(account)

        logger.info(f"Activating account {account.account_id}...")

        # Import here to avoid circular dependency
        from genesis.bootstrap.installer import GenesisInstaller

        # Install genesis files and base code
        installer = GenesisInstaller(self.genesis_home)
        genesis_hash = installer.install_for_account(account)

        # Update account with genesis hash
        account.genesis_hash = genesis_hash
        account.status = AccountStatus.ACTIVE
        account.activated_at = datetime.utcnow().isoformat() + "Z"
        account.metadata["installation_complete"] = True

        self._update_account(account)

        logger.info(f"Account {account.account_id} activated! Genesis: {genesis_hash[:16]}...")

        return account

    def get_active_accounts(self) -> List[GhostAccount]:
        """Get all active accounts"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE status = ?", (AccountStatus.ACTIVE.value,))
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_account(row) for row in rows]

    def get_pending_accounts(self) -> List[GhostAccount]:
        """Get accounts awaiting payment"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM accounts
            WHERE status IN (?, ?)
        """, (AccountStatus.PENDING_PAYMENT.value, AccountStatus.PAYMENT_RECEIVED.value))
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_account(row) for row in rows]

    def _generate_account_id(self, ghost_address: str) -> str:
        """Generate unique account ID from GHOST address"""
        content = f"{ghost_address}:{datetime.utcnow().isoformat()}:{secrets.token_hex(8)}"
        return hashlib.sha256(content.encode()).hexdigest()[:24]

    def _generate_view_keys(self) -> tuple[str, str]:
        """
        Generate view key pair for data encryption.

        The private view key allows decryption of instance data.
        The public view key can be shared for selective transparency.
        """
        # Generate 32-byte private key
        private_key = secrets.token_hex(32)

        # Derive public key (simplified - in production use proper ECC)
        public_key = hashlib.sha256(
            f"view_key_public:{private_key}".encode()
        ).hexdigest()

        return private_key, public_key

    def _store_account(self, account: GhostAccount):
        """Store account in database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Encrypt private view key before storage
        encrypted_private = self._encrypt_view_key(account.view_key_private)

        cursor.execute("""
            INSERT INTO accounts
            (account_id, created_at, status, ghost_address, view_key_public,
             view_key_private_encrypted, payment_id, activated_at, genesis_hash,
             instance_name, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            account.account_id,
            account.created_at,
            account.status.value,
            account.ghost_address,
            account.view_key_public,
            encrypted_private,
            account.payment_id,
            account.activated_at,
            account.genesis_hash,
            account.instance_name,
            json.dumps(account.metadata),
        ))

        conn.commit()
        conn.close()

    def _update_account(self, account: GhostAccount):
        """Update account in database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE accounts SET
                status = ?,
                payment_id = ?,
                activated_at = ?,
                genesis_hash = ?,
                instance_name = ?,
                metadata = ?
            WHERE account_id = ?
        """, (
            account.status.value,
            account.payment_id,
            account.activated_at,
            account.genesis_hash,
            account.instance_name,
            json.dumps(account.metadata),
            account.account_id,
        ))

        conn.commit()
        conn.close()

    def _row_to_account(self, row: sqlite3.Row) -> GhostAccount:
        """Convert database row to GhostAccount"""
        return GhostAccount(
            account_id=row["account_id"],
            created_at=row["created_at"],
            status=AccountStatus(row["status"]),
            ghost_address=row["ghost_address"],
            view_key_public=row["view_key_public"],
            view_key_private=None,  # Don't expose encrypted private key
            payment_id=row["payment_id"],
            activated_at=row["activated_at"],
            genesis_hash=row["genesis_hash"],
            instance_name=row["instance_name"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    def _encrypt_view_key(self, private_key: Optional[str]) -> Optional[str]:
        """
        Encrypt the private view key for storage.

        In production, use proper key derivation and encryption.
        """
        if not private_key:
            return None
        # TODO: Implement proper encryption with user password
        # For now, just base64 encode (NOT SECURE - placeholder only)
        import base64
        return base64.b64encode(private_key.encode()).decode()
