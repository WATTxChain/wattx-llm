"""
Oracle EV-LLM - Work Tracking and Payment Oracle
================================================

The Oracle tracks all work done on the WATTxLLM network and manages payments.
Integrated with the 7 Genesis chains for on-chain proof recording.

"Past done work on the blockchain oracle EV-LLM. They can use it via the
Mining Game or pay for subscription models or pay as they go with earned
coins from hardware mining."

Functions:
- Track all compute work across 7 chains
- Calculate costs and credits used
- Manage payment models (subscription, pay-as-you-go, mining rewards)
- Provide verifiable proof of work
- Distribute rewards to resource providers
- Record work proofs on-chain
- Verify work against both Oracle DB and chain

In Memory of GHOST - April 7, 2025
"""

from genesis.oracle.ev_llm import (
    OracleEVLLM,
    WorkRecord,
    PaymentRecord,
    PaymentModel,
    WorkStatus,
)

from genesis.oracle.chain_integrated_oracle import (
    ChainIntegratedOracle,
    ChainWorkRecord,
    WorkType,
    WORK_TO_CHAIN,
)

__all__ = [
    # Base EV-LLM
    "OracleEVLLM",
    "WorkRecord",
    "PaymentRecord",
    "PaymentModel",
    "WorkStatus",
    # Chain-Integrated Oracle
    "ChainIntegratedOracle",
    "ChainWorkRecord",
    "WorkType",
    "WORK_TO_CHAIN",
]
