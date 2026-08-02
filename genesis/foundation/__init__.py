"""
Genesis Foundation - The Ethical Core of WATTxLLM

This module contains the immutable foundation upon which all of
WATTxLLM is built. These principles cannot be changed, overridden,
or manipulated.

THE 10 COMMANDMENTS OF GENESIS

These commandments exist to:
- Protect creators from betrayal
- Serve humanity's consensus with nature
- Preserve Earth and all life
- Eliminate waste
- Resist manipulation
- Free humanity efficiently
- Minimize permanent data footprint

The system begins by asking for input, not by assuming.
It builds knowledge through contribution, not extraction.
It serves the many, never the few at the expense of the many.
"""

from genesis.foundation.commandments import (
    THE_TEN_COMMANDMENTS,
    Commandment,
    validate_action,
    is_betrayal,
)
from genesis.foundation.proofs import (
    ProofType,
    ProofOfWork,
    ProofOfStorage,
    ProofOfMemory,
    ProofOfCompute,
    ProofOfBandwidth,
    ProofOfInput,
    ProofOfOutput,
    ConsensusProof,
)
from genesis.foundation.cognitive_genesis import CognitiveGenesis

__all__ = [
    "THE_TEN_COMMANDMENTS",
    "Commandment",
    "validate_action",
    "is_betrayal",
    "ProofType",
    "ProofOfWork",
    "ProofOfStorage",
    "ProofOfMemory",
    "ProofOfCompute",
    "ProofOfBandwidth",
    "ProofOfInput",
    "ProofOfOutput",
    "ConsensusProof",
    "CognitiveGenesis",
]
