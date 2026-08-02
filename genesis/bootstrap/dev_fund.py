"""
Dev Fund - Account Creation Donation System

100% of account creation fees go to the dev fund to sustain development.
This is a one-time donation that unlocks the full GH0ST_B0Y WATTxLLM instance.
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# ============================================================================
# DEV FUND CONFIGURATION
# ============================================================================

# Account creation fee in GHOST tokens
ACCOUNT_CREATION_FEE = 100.0  # GHOST

# Dev fund GHOST address - all donations go here
# 100% of account creation fees support GH0ST_B0Y development
DEV_FUND_ADDRESS = "GKbEmkFFRq79w1tqwCKDjHhevfGeAo8mHj"

# Minimum confirmations required before account is activated
MIN_CONFIRMATIONS = 6

# Block explorer API for payment verification
GHOST_EXPLORER_API = "https://explorer.myghost.org/api"


class PaymentStatus(Enum):
    """Status of a dev fund payment"""
    PENDING = "pending"          # Awaiting payment
    MEMPOOL = "mempool"          # In mempool, not confirmed
    CONFIRMING = "confirming"    # Has confirmations, not enough
    CONFIRMED = "confirmed"      # Fully confirmed
    FAILED = "failed"            # Payment failed or timed out


@dataclass
class DevFundPayment:
    """Record of a dev fund donation payment"""
    payment_id: str
    account_id: str
    amount: float
    ghost_tx_hash: Optional[str]
    status: PaymentStatus
    created_at: str
    confirmed_at: Optional[str]
    confirmations: int
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "payment_id": self.payment_id,
            "account_id": self.account_id,
            "amount": self.amount,
            "ghost_tx_hash": self.ghost_tx_hash,
            "status": self.status.value,
            "created_at": self.created_at,
            "confirmed_at": self.confirmed_at,
            "confirmations": self.confirmations,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DevFundPayment":
        return cls(
            payment_id=data["payment_id"],
            account_id=data["account_id"],
            amount=data["amount"],
            ghost_tx_hash=data.get("ghost_tx_hash"),
            status=PaymentStatus(data["status"]),
            created_at=data["created_at"],
            confirmed_at=data.get("confirmed_at"),
            confirmations=data.get("confirmations", 0),
            metadata=data.get("metadata", {}),
        )


class DevFund:
    """
    Manages dev fund donations for account creation.

    The 100 GHOST fee is:
    - 100% donation to dev fund
    - One-time payment per account
    - Required to unlock full LLM instance
    - Supports ongoing development without fiat dependency
    """

    def __init__(self, dev_address: str = None):
        self.dev_address = dev_address or DEV_FUND_ADDRESS
        self.fee_amount = ACCOUNT_CREATION_FEE
        self._pending_payments: Dict[str, DevFundPayment] = {}

    def create_payment_request(self, account_id: str) -> DevFundPayment:
        """
        Create a payment request for account creation.

        Returns payment details including the address to send GHOST to.
        """
        payment_id = self._generate_payment_id(account_id)

        payment = DevFundPayment(
            payment_id=payment_id,
            account_id=account_id,
            amount=self.fee_amount,
            ghost_tx_hash=None,
            status=PaymentStatus.PENDING,
            created_at=datetime.utcnow().isoformat() + "Z",
            confirmed_at=None,
            confirmations=0,
            metadata={
                "dev_fund_address": self.dev_address,
                "purpose": "GH0ST_B0Y account creation donation",
                "message": "Thank you for supporting decentralized AI development!",
            },
        )

        self._pending_payments[payment_id] = payment

        logger.info(f"Payment request created: {payment_id} for {self.fee_amount} GHOST")
        return payment

    def get_payment_instructions(self, payment: DevFundPayment) -> Dict[str, Any]:
        """Get human-readable payment instructions"""
        return {
            "title": "GH0ST_B0Y Account Creation",
            "description": (
                "To activate your decentralized LLM instance, please send "
                f"{self.fee_amount} GHOST to the dev fund address below. "
                "This one-time donation helps sustain development and keeps "
                "the project running without reliance on fiat currency."
            ),
            "amount": self.fee_amount,
            "currency": "GHOST",
            "address": self.dev_address,
            "payment_id": payment.payment_id,
            "qr_data": f"ghost:{self.dev_address}?amount={self.fee_amount}&label=GH0ST_B0Y_{payment.payment_id[:8]}",
            "note": (
                "After sending, your payment will be verified on the GHOST blockchain. "
                f"Account activation requires {MIN_CONFIRMATIONS} confirmations."
            ),
        }

    def submit_tx_hash(self, payment_id: str, tx_hash: str) -> bool:
        """
        Submit a transaction hash for verification.

        User submits the GHOST transaction hash after sending payment.
        """
        if payment_id not in self._pending_payments:
            logger.error(f"Unknown payment ID: {payment_id}")
            return False

        payment = self._pending_payments[payment_id]
        payment.ghost_tx_hash = tx_hash
        payment.status = PaymentStatus.MEMPOOL

        logger.info(f"TX hash submitted for {payment_id}: {tx_hash}")
        return True

    def check_payment_status(self, payment_id: str) -> Optional[DevFundPayment]:
        """
        Check the status of a payment.

        In production, this would query the GHOST blockchain explorer.
        """
        if payment_id not in self._pending_payments:
            return None

        payment = self._pending_payments[payment_id]

        # If we have a tx hash, verify on chain
        if payment.ghost_tx_hash:
            confirmations = self._get_tx_confirmations(payment.ghost_tx_hash)
            payment.confirmations = confirmations

            if confirmations >= MIN_CONFIRMATIONS:
                payment.status = PaymentStatus.CONFIRMED
                payment.confirmed_at = datetime.utcnow().isoformat() + "Z"
                logger.info(f"Payment {payment_id} confirmed with {confirmations} confirmations")
            elif confirmations > 0:
                payment.status = PaymentStatus.CONFIRMING

        return payment

    def is_payment_confirmed(self, payment_id: str) -> bool:
        """Check if a payment is fully confirmed"""
        payment = self.check_payment_status(payment_id)
        return payment is not None and payment.status == PaymentStatus.CONFIRMED

    def _generate_payment_id(self, account_id: str) -> str:
        """Generate unique payment ID"""
        content = f"{account_id}:{datetime.utcnow().isoformat()}:{self.dev_address}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def _get_tx_confirmations(self, tx_hash: str) -> int:
        """
        Get number of confirmations for a transaction.

        In production, queries GHOST blockchain explorer API.
        For now, returns simulated value for development.
        """
        # TODO: Implement actual GHOST explorer API call
        # Example:
        # response = requests.get(f"{GHOST_EXPLORER_API}/tx/{tx_hash}")
        # return response.json().get("confirmations", 0)

        logger.warning(f"TX verification not implemented - simulating for {tx_hash}")
        return 0  # Return 0 until real implementation

    def get_fund_stats(self) -> Dict[str, Any]:
        """Get dev fund statistics"""
        confirmed = [p for p in self._pending_payments.values()
                     if p.status == PaymentStatus.CONFIRMED]
        pending = [p for p in self._pending_payments.values()
                   if p.status in (PaymentStatus.PENDING, PaymentStatus.MEMPOOL, PaymentStatus.CONFIRMING)]

        return {
            "dev_fund_address": self.dev_address,
            "account_creation_fee": self.fee_amount,
            "total_confirmed_donations": len(confirmed),
            "total_ghost_received": sum(p.amount for p in confirmed),
            "pending_payments": len(pending),
            "message": "100% of donations support decentralized AI development",
        }


# Singleton instance
_dev_fund: Optional[DevFund] = None


def get_dev_fund() -> DevFund:
    """Get or create the dev fund manager"""
    global _dev_fund
    if _dev_fund is None:
        _dev_fund = DevFund()
    return _dev_fund
