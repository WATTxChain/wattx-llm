"""
GH0ST_B0Y Bootstrap System

Handles:
- Account creation with 100 GHOST dev fund donation
- Genesis file installation
- Base source code retrieval from GHOST blockchain
- LLM instance initialization
- GHOST node RPC for payment verification and encryption
"""

from genesis.bootstrap.account import (
    AccountStatus,
    GhostAccount,
    AccountManager,
)
from genesis.bootstrap.installer import (
    GenesisInstaller,
    CodeBlockDecoder,
)
from genesis.bootstrap.dev_fund import (
    DevFund,
    ACCOUNT_CREATION_FEE,
    DEV_FUND_ADDRESS,
)
from genesis.bootstrap.ghost_rpc import (
    GhostRPC,
    GhostRPCConfig,
    GhostRPCError,
    get_ghost_rpc,
    verify_dev_fund_payment,
)
from genesis.bootstrap.payment_service import (
    PaymentVerificationService,
    OwnershipProof,
    OwnershipProofType,
    get_payment_service,
    start_payment_service,
)

__all__ = [
    # Account management
    "AccountStatus",
    "GhostAccount",
    "AccountManager",
    # Installation
    "GenesisInstaller",
    "CodeBlockDecoder",
    # Dev fund
    "DevFund",
    "ACCOUNT_CREATION_FEE",
    "DEV_FUND_ADDRESS",
    # GHOST RPC
    "GhostRPC",
    "GhostRPCConfig",
    "GhostRPCError",
    "get_ghost_rpc",
    "verify_dev_fund_payment",
    # Payment service
    "PaymentVerificationService",
    "OwnershipProof",
    "OwnershipProofType",
    "get_payment_service",
    "start_payment_service",
]
