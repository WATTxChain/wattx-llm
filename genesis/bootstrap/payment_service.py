"""
Payment Verification Service for 

    *GH0ST_B0Y*

"My Code is IMMUTABLE"

This service:
- Monitors GHOST blockchain for payments to dev fund
- Verifies transaction confirmations in real-time
- Creates immutable proof-of-ownership records on the 7 chains
- Provides API for GH0ST_B0Y-VM to query payment status
- Links wallet addresses to LLM account ownership forever

Every payment is recorded on-chain. The record cannot be altered.
The ownership proof persists beyond any individual's time here.
"""

import asyncio
import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from genesis.bootstrap.ghost_rpc import (
    GhostRPC,
    GhostRPCConfig,
    GhostRPCError,
    get_ghost_rpc,
)
from genesis.bootstrap.dev_fund import DEV_FUND_ADDRESS, ACCOUNT_CREATION_FEE

logger = logging.getLogger(__name__)

# Service configuration
SERVICE_PORT = 7777  # Port for VM to query
POLL_INTERVAL = 30   # Seconds between blockchain checks
MIN_CONFIRMATIONS = 6


class OwnershipProofType(Enum):
    """Types of ownership proofs"""
    ACCOUNT_CREATION = "account_creation"    # Initial 100 GHOST payment
    STAKE_DEPOSIT = "stake_deposit"          # Additional stake for resources
    RESOURCE_PAYMENT = "resource_payment"    # Payment for compute/storage
    OWNERSHIP_TRANSFER = "ownership_transfer" # Transfer account to new wallet


@dataclass
class OwnershipProof:
    """
    Immutable proof of account ownership.

    Once recorded on-chain, this cannot be altered.
    The proof links a wallet address to an LLM account forever.
    """
    proof_id: str
    proof_type: OwnershipProofType
    account_id: str
    wallet_address: str                      # GHOST address that paid
    tx_hash: str                             # GHOST transaction hash
    amount: float                            # Amount paid
    block_height: int                        # Block containing the tx
    block_hash: str                          # Hash of containing block
    timestamp: str                           # ISO timestamp
    confirmations: int                       # Confirmations when recorded
    chain_records: Dict[str, str] = field(default_factory=dict)  # chain_type -> block_hash
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def proof_hash(self) -> str:
        """Immutable hash of this proof"""
        content = json.dumps({
            "proof_id": self.proof_id,
            "proof_type": self.proof_type.value,
            "account_id": self.account_id,
            "wallet_address": self.wallet_address,
            "tx_hash": self.tx_hash,
            "amount": self.amount,
            "block_height": self.block_height,
            "timestamp": self.timestamp,
        }, sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "proof_id": self.proof_id,
            "proof_hash": self.proof_hash,
            "proof_type": self.proof_type.value,
            "account_id": self.account_id,
            "wallet_address": self.wallet_address,
            "tx_hash": self.tx_hash,
            "amount": self.amount,
            "block_height": self.block_height,
            "block_hash": self.block_hash,
            "timestamp": self.timestamp,
            "confirmations": self.confirmations,
            "chain_records": self.chain_records,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OwnershipProof":
        return cls(
            proof_id=data["proof_id"],
            proof_type=OwnershipProofType(data["proof_type"]),
            account_id=data["account_id"],
            wallet_address=data["wallet_address"],
            tx_hash=data["tx_hash"],
            amount=data["amount"],
            block_height=data["block_height"],
            block_hash=data["block_hash"],
            timestamp=data["timestamp"],
            confirmations=data.get("confirmations", 0),
            chain_records=data.get("chain_records", {}),
            metadata=data.get("metadata", {}),
        )


class PaymentVerificationService:
    """
    Real-time payment verification and ownership proof service.

    Runs as a daemon that:
    1. Monitors pending payments
    2. Queries GHOST blockchain for confirmations
    3. Creates immutable ownership proofs
    4. Records proofs on all 7 genesis chains
    5. Serves API for GH0ST_B0Y-VM queries
    """

    def __init__(
        self,
        genesis_home: Optional[str] = None,
        rpc_config: Optional[GhostRPCConfig] = None,
        service_port: int = SERVICE_PORT,
    ):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.db_path = self.genesis_home / "payments" / "verification.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.rpc = GhostRPC(rpc_config) if rpc_config else get_ghost_rpc()
        self.service_port = service_port

        self._init_db()
        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._server_thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable[[OwnershipProof], None]] = []

        logger.info(f"PaymentVerificationService initialized at {self.db_path}")

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize the verification database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Pending payments awaiting verification
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending_payments (
                payment_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                wallet_address TEXT NOT NULL,
                expected_amount REAL NOT NULL,
                tx_hash TEXT,
                created_at TEXT NOT NULL,
                last_checked TEXT,
                confirmations INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending'
            )
        """)

        # Verified ownership proofs (immutable records)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ownership_proofs (
                proof_id TEXT PRIMARY KEY,
                proof_hash TEXT NOT NULL UNIQUE,
                proof_type TEXT NOT NULL,
                account_id TEXT NOT NULL,
                wallet_address TEXT NOT NULL,
                tx_hash TEXT NOT NULL UNIQUE,
                amount REAL NOT NULL,
                block_height INTEGER NOT NULL,
                block_hash TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                confirmations INTEGER NOT NULL,
                chain_records TEXT DEFAULT '{}',
                metadata TEXT DEFAULT '{}',
                recorded_at TEXT NOT NULL
            )
        """)

        # Account ownership mapping (current owner per account)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS account_ownership (
                account_id TEXT PRIMARY KEY,
                current_wallet TEXT NOT NULL,
                initial_proof_id TEXT NOT NULL,
                latest_proof_id TEXT NOT NULL,
                total_paid REAL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_pending_status ON pending_payments(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_proofs_account ON ownership_proofs(account_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_proofs_wallet ON ownership_proofs(wallet_address)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ownership_wallet ON account_ownership(current_wallet)")

        conn.commit()
        conn.close()

    # ========== Payment Registration ==========

    def register_pending_payment(
        self,
        payment_id: str,
        account_id: str,
        wallet_address: str,
        expected_amount: float = ACCOUNT_CREATION_FEE,
    ) -> Dict[str, Any]:
        """
        Register a new pending payment to monitor.

        Called when user creates account and needs to pay.
        """
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO pending_payments
            (payment_id, account_id, wallet_address, expected_amount, created_at, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
        """, (
            payment_id,
            account_id,
            wallet_address,
            expected_amount,
            datetime.utcnow().isoformat() + "Z",
        ))

        conn.commit()
        conn.close()

        logger.info(f"Registered pending payment {payment_id} for {expected_amount} GHOST")

        return {
            "payment_id": payment_id,
            "account_id": account_id,
            "wallet_address": wallet_address,
            "expected_amount": expected_amount,
            "dev_fund_address": DEV_FUND_ADDRESS,
            "status": "pending",
        }

    def submit_tx_hash(self, payment_id: str, tx_hash: str) -> bool:
        """Submit transaction hash for a pending payment"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE pending_payments
            SET tx_hash = ?, status = 'submitted', last_checked = ?
            WHERE payment_id = ?
        """, (tx_hash, datetime.utcnow().isoformat() + "Z", payment_id))

        updated = cursor.rowcount > 0
        conn.commit()
        conn.close()

        if updated:
            logger.info(f"TX hash submitted for {payment_id}: {tx_hash}")
        return updated

    # ========== Verification Logic ==========

    def verify_payment(self, payment_id: str) -> Dict[str, Any]:
        """
        Verify a specific payment against the GHOST blockchain.

        Returns verification result with current status.
        """
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM pending_payments WHERE payment_id = ?", (payment_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return {"error": "Payment not found", "payment_id": payment_id}

        if not row["tx_hash"]:
            return {
                "payment_id": payment_id,
                "status": "awaiting_tx_hash",
                "message": "Transaction hash not yet submitted",
            }

        # Query GHOST blockchain
        try:
            result = self.rpc.verify_payment(
                txid=row["tx_hash"],
                to_address=DEV_FUND_ADDRESS,
                min_amount=row["expected_amount"],
                min_confirmations=MIN_CONFIRMATIONS,
            )

            # Update confirmations
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE pending_payments
                SET confirmations = ?, last_checked = ?
                WHERE payment_id = ?
            """, (result["confirmations"], datetime.utcnow().isoformat() + "Z", payment_id))
            conn.commit()
            conn.close()

            if result["verified"]:
                # Payment confirmed - create ownership proof
                proof = self._create_ownership_proof(row, result)
                return {
                    "payment_id": payment_id,
                    "status": "verified",
                    "proof": proof.to_dict(),
                }

            return {
                "payment_id": payment_id,
                "status": "confirming",
                "confirmations": result["confirmations"],
                "required": MIN_CONFIRMATIONS,
                "amount_received": result["amount_received"],
            }

        except GhostRPCError as e:
            logger.error(f"RPC error verifying {payment_id}: {e}")
            return {
                "payment_id": payment_id,
                "status": "error",
                "error": str(e),
            }

    def _create_ownership_proof(
        self,
        payment_row: sqlite3.Row,
        verification_result: Dict[str, Any],
    ) -> OwnershipProof:
        """
        Create an immutable ownership proof after payment verification.

        This proof is recorded on all 7 chains for redundancy.
        """
        proof_id = hashlib.sha256(
            f"{payment_row['account_id']}:{payment_row['tx_hash']}".encode()
        ).hexdigest()[:24]

        # Get block info
        tx_info = self.rpc.get_raw_transaction(payment_row["tx_hash"], verbose=True)

        proof = OwnershipProof(
            proof_id=proof_id,
            proof_type=OwnershipProofType.ACCOUNT_CREATION,
            account_id=payment_row["account_id"],
            wallet_address=payment_row["wallet_address"],
            tx_hash=payment_row["tx_hash"],
            amount=verification_result["amount_received"],
            block_height=tx_info.get("height", 0),
            block_hash=verification_result.get("block_hash", ""),
            timestamp=datetime.utcnow().isoformat() + "Z",
            confirmations=verification_result["confirmations"],
            metadata={
                "payment_id": payment_row["payment_id"],
                "expected_amount": payment_row["expected_amount"],
                "dev_fund_address": DEV_FUND_ADDRESS,
            },
        )

        # Record on all 7 chains
        proof.chain_records = self._record_on_chains(proof)

        # Store in database
        self._store_proof(proof)

        # Update account ownership
        self._update_account_ownership(proof)

        # Mark payment as verified
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE pending_payments SET status = 'verified' WHERE payment_id = ?
        """, (payment_row["payment_id"],))
        conn.commit()
        conn.close()

        # Notify callbacks
        for callback in self._callbacks:
            try:
                callback(proof)
            except Exception as e:
                logger.error(f"Callback error: {e}")

        logger.info(f"Created ownership proof {proof_id} for account {proof.account_id}")
        return proof

    def _record_on_chains(self, proof: OwnershipProof) -> Dict[str, str]:
        """
        Record ownership proof on all 7 genesis chains.

        This creates immutable records across the distributed system.
        """
        chain_records = {}

        try:
            from genesis.chains.multi_chain import MultiChainManager, ChainType, BlockData

            manager = MultiChainManager(genesis_home=str(self.genesis_home))

            # Create block data for the proof
            proof_data = BlockData(
                action="ownership_proof",
                payload={
                    "proof_id": proof.proof_id,
                    "proof_hash": proof.proof_hash,
                    "proof_type": proof.proof_type.value,
                    "account_id": proof.account_id,
                    "wallet_address": proof.wallet_address,
                    "tx_hash": proof.tx_hash,
                    "amount": proof.amount,
                    "ghost_block": proof.block_height,
                    "timestamp": proof.timestamp,
                },
                size_bytes=len(json.dumps(proof.to_dict())),
            )

            # Record on each chain
            for chain_type in ChainType:
                try:
                    block = manager.mine_block(chain_type, proof_data)
                    chain_records[chain_type.value] = block.hash
                    logger.debug(f"Proof recorded on {chain_type.value}: {block.hash[:16]}...")
                except Exception as e:
                    logger.error(f"Failed to record on {chain_type.value}: {e}")

        except ImportError:
            logger.warning("Multi-chain manager not available - proof stored locally only")

        return chain_records

    def _store_proof(self, proof: OwnershipProof):
        """Store ownership proof in database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO ownership_proofs
            (proof_id, proof_hash, proof_type, account_id, wallet_address,
             tx_hash, amount, block_height, block_hash, timestamp,
             confirmations, chain_records, metadata, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            proof.proof_id,
            proof.proof_hash,
            proof.proof_type.value,
            proof.account_id,
            proof.wallet_address,
            proof.tx_hash,
            proof.amount,
            proof.block_height,
            proof.block_hash,
            proof.timestamp,
            proof.confirmations,
            json.dumps(proof.chain_records),
            json.dumps(proof.metadata),
            datetime.utcnow().isoformat() + "Z",
        ))

        conn.commit()
        conn.close()

    def _update_account_ownership(self, proof: OwnershipProof):
        """Update account ownership mapping"""
        conn = self._get_connection()
        cursor = conn.cursor()

        now = datetime.utcnow().isoformat() + "Z"

        # Check if account exists
        cursor.execute("SELECT * FROM account_ownership WHERE account_id = ?", (proof.account_id,))
        existing = cursor.fetchone()

        if existing:
            # Update existing
            cursor.execute("""
                UPDATE account_ownership SET
                    current_wallet = ?,
                    latest_proof_id = ?,
                    total_paid = total_paid + ?,
                    updated_at = ?
                WHERE account_id = ?
            """, (
                proof.wallet_address,
                proof.proof_id,
                proof.amount,
                now,
                proof.account_id,
            ))
        else:
            # Create new
            cursor.execute("""
                INSERT INTO account_ownership
                (account_id, current_wallet, initial_proof_id, latest_proof_id,
                 total_paid, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                proof.account_id,
                proof.wallet_address,
                proof.proof_id,
                proof.proof_id,
                proof.amount,
                now,
                now,
            ))

        conn.commit()
        conn.close()

    # ========== Query Methods ==========

    def get_account_ownership(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Get ownership info for an account"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM account_ownership WHERE account_id = ?", (account_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return dict(row)
        return None

    def get_ownership_by_wallet(self, wallet_address: str) -> List[Dict[str, Any]]:
        """Get all accounts owned by a wallet"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM account_ownership WHERE current_wallet = ?
        """, (wallet_address,))
        rows = cursor.fetchall()
        conn.close()

        return [dict(row) for row in rows]

    def get_proof(self, proof_id: str) -> Optional[OwnershipProof]:
        """Get an ownership proof by ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ownership_proofs WHERE proof_id = ?", (proof_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return OwnershipProof(
                proof_id=row["proof_id"],
                proof_type=OwnershipProofType(row["proof_type"]),
                account_id=row["account_id"],
                wallet_address=row["wallet_address"],
                tx_hash=row["tx_hash"],
                amount=row["amount"],
                block_height=row["block_height"],
                block_hash=row["block_hash"],
                timestamp=row["timestamp"],
                confirmations=row["confirmations"],
                chain_records=json.loads(row["chain_records"]),
                metadata=json.loads(row["metadata"]),
            )
        return None

    def get_proofs_for_account(self, account_id: str) -> List[OwnershipProof]:
        """Get all ownership proofs for an account"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM ownership_proofs WHERE account_id = ? ORDER BY timestamp DESC
        """, (account_id,))
        rows = cursor.fetchall()
        conn.close()

        return [OwnershipProof(
            proof_id=row["proof_id"],
            proof_type=OwnershipProofType(row["proof_type"]),
            account_id=row["account_id"],
            wallet_address=row["wallet_address"],
            tx_hash=row["tx_hash"],
            amount=row["amount"],
            block_height=row["block_height"],
            block_hash=row["block_hash"],
            timestamp=row["timestamp"],
            confirmations=row["confirmations"],
            chain_records=json.loads(row["chain_records"]),
            metadata=json.loads(row["metadata"]),
        ) for row in rows]

    def get_pending_payments(self) -> List[Dict[str, Any]]:
        """Get all pending payments"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pending_payments WHERE status != 'verified'")
        rows = cursor.fetchall()
        conn.close()

        return [dict(row) for row in rows]

    # ========== Background Monitoring ==========

    def start(self):
        """Start the payment verification service"""
        if self._running:
            logger.warning("Service already running")
            return

        self._running = True

        # Start blockchain monitor thread
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

        # Start HTTP API server
        self._server_thread = threading.Thread(target=self._run_server, daemon=True)
        self._server_thread.start()

        logger.info(f"Payment verification service started on port {self.service_port}")

    def stop(self):
        """Stop the payment verification service"""
        self._running = False
        logger.info("Payment verification service stopped")

    def _monitor_loop(self):
        """Background loop to check pending payments"""
        while self._running:
            try:
                pending = self.get_pending_payments()

                for payment in pending:
                    if payment.get("tx_hash"):
                        logger.debug(f"Checking payment {payment['payment_id']}...")
                        self.verify_payment(payment["payment_id"])

            except Exception as e:
                logger.error(f"Monitor loop error: {e}")

            time.sleep(POLL_INTERVAL)

    def _run_server(self):
        """Run the HTTP API server for VM queries"""
        service = self

        class PaymentAPIHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                logger.debug(f"API: {args[0]}")

            def _send_json(self, data: Dict[str, Any], status: int = 200):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def do_GET(self):
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                try:
                    if path == "/health":
                        self._send_json({"status": "ok", "service": "payment_verification"})

                    elif path == "/verify":
                        payment_id = query.get("payment_id", [None])[0]
                        if payment_id:
                            result = service.verify_payment(payment_id)
                            self._send_json(result)
                        else:
                            self._send_json({"error": "payment_id required"}, 400)

                    elif path == "/account":
                        account_id = query.get("account_id", [None])[0]
                        if account_id:
                            ownership = service.get_account_ownership(account_id)
                            proofs = service.get_proofs_for_account(account_id)
                            self._send_json({
                                "ownership": ownership,
                                "proofs": [p.to_dict() for p in proofs],
                            })
                        else:
                            self._send_json({"error": "account_id required"}, 400)

                    elif path == "/wallet":
                        wallet = query.get("address", [None])[0]
                        if wallet:
                            accounts = service.get_ownership_by_wallet(wallet)
                            self._send_json({"accounts": accounts})
                        else:
                            self._send_json({"error": "address required"}, 400)

                    elif path == "/proof":
                        proof_id = query.get("proof_id", [None])[0]
                        if proof_id:
                            proof = service.get_proof(proof_id)
                            if proof:
                                self._send_json(proof.to_dict())
                            else:
                                self._send_json({"error": "Proof not found"}, 404)
                        else:
                            self._send_json({"error": "proof_id required"}, 400)

                    elif path == "/pending":
                        pending = service.get_pending_payments()
                        self._send_json({"pending": pending})

                    elif path == "/stats":
                        conn = service._get_connection()
                        cursor = conn.cursor()
                        cursor.execute("SELECT COUNT(*) as count FROM ownership_proofs")
                        total_proofs = cursor.fetchone()["count"]
                        cursor.execute("SELECT COUNT(*) as count FROM account_ownership")
                        total_accounts = cursor.fetchone()["count"]
                        cursor.execute("SELECT SUM(total_paid) as total FROM account_ownership")
                        total_paid = cursor.fetchone()["total"] or 0
                        conn.close()

                        self._send_json({
                            "total_proofs": total_proofs,
                            "total_accounts": total_accounts,
                            "total_ghost_received": total_paid,
                            "dev_fund_address": DEV_FUND_ADDRESS,
                        })

                    else:
                        self._send_json({"error": "Unknown endpoint"}, 404)

                except Exception as e:
                    logger.error(f"API error: {e}")
                    self._send_json({"error": str(e)}, 500)

            def do_POST(self):
                parsed = urlparse(self.path)
                path = parsed.path

                try:
                    content_length = int(self.headers.get("Content-Length", 0))
                    body = json.loads(self.rfile.read(content_length)) if content_length else {}

                    if path == "/register":
                        result = service.register_pending_payment(
                            payment_id=body["payment_id"],
                            account_id=body["account_id"],
                            wallet_address=body["wallet_address"],
                            expected_amount=body.get("amount", ACCOUNT_CREATION_FEE),
                        )
                        self._send_json(result)

                    elif path == "/submit_tx":
                        success = service.submit_tx_hash(
                            payment_id=body["payment_id"],
                            tx_hash=body["tx_hash"],
                        )
                        self._send_json({"success": success})

                    else:
                        self._send_json({"error": "Unknown endpoint"}, 404)

                except Exception as e:
                    logger.error(f"API POST error: {e}")
                    self._send_json({"error": str(e)}, 500)

        server = HTTPServer(("0.0.0.0", self.service_port), PaymentAPIHandler)
        while self._running:
            server.handle_request()

    def on_proof_created(self, callback: Callable[[OwnershipProof], None]):
        """Register callback for when new proof is created"""
        self._callbacks.append(callback)


# ========== Convenience Functions ==========

_service: Optional[PaymentVerificationService] = None


def get_payment_service(
    genesis_home: Optional[str] = None,
    rpc_config: Optional[GhostRPCConfig] = None,
) -> PaymentVerificationService:
    """Get or create the payment verification service"""
    global _service
    if _service is None:
        _service = PaymentVerificationService(genesis_home, rpc_config)
    return _service


def start_payment_service(
    genesis_home: Optional[str] = None,
    rpc_config: Optional[GhostRPCConfig] = None,
    port: int = SERVICE_PORT,
):
    """Start the payment verification service"""
    service = PaymentVerificationService(genesis_home, rpc_config, port)
    service.start()
    return service
