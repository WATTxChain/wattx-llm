"""
Genesis Chains - The 7 Blockchains for 7 Computer Functions

X25X FORK: ViRtUaL_B0Y Genesis
Each chain uses optimized algorithm profile from 25 hashing algorithms.

Each chain handles data appropriate to its function:
1. CPU      - Processing tasks, computation proofs (X25X Sequential)
2. GPU      - Parallel compute, AI inference (X25X Parallel/SIMD)
3. MEMORY   - Cache/RAM data, hot data access (X25X Merkle/Memory-hard)
4. STORAGE  - Persistent data, file storage (X25X Sequential/Streaming)
5. NETWORK  - Bandwidth, transfers, routing (X25X Adaptive)
6. INPUT    - Data ingestion, sensors, external feeds (X25X Fast Sequential)
7. OUTPUT   - Data delivery, results, exports (X25X Merkle/Verification)

Key Features:
- X25X multi-algorithm proof system with 25 hashing algorithms
- Each chain selects optimal algorithms for its workload
- Older data has higher staking value
- Ghostwriting blocks allow changeable state for 500 blocks
- SetToFee mechanism pays miners/stakers for processing changes
- Prime gap hash indexing for efficient referencing

Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9
In Memory of GHOST - April 7, 2025
"""

from genesis.chains.chain import (
    ChainType,
    Block,
    Chain,
    GenesisBlock,
)
from genesis.chains.multi_chain import MultiChainManager, GENESIS_HASH, ORIGINAL_GENESIS
from genesis.chains.ghostwriting import (
    GhostwritingManager,
    GhostBlock,
    BlockState,
    GhostAction,
    AutoGhostwriter,
)

# X25X Proof System
from genesis.chains.x25x_proof import (
    X25XAlgorithm,
    X25XProofEngine,
    X25XProof,
    X25XHasher,
    CHAIN_PROFILES,
    ALGORITHM_INFO,
    X25X_VERSION,
    X25X_FORK_NAME,
    get_x25x_info,
)

__all__ = [
    # Chain types
    "ChainType",
    "Block",
    "Chain",
    "GenesisBlock",
    "MultiChainManager",
    "GENESIS_HASH",
    "ORIGINAL_GENESIS",
    # Ghostwriting
    "GhostwritingManager",
    "GhostBlock",
    "BlockState",
    "GhostAction",
    "AutoGhostwriter",
    # X25X Proof System
    "X25XAlgorithm",
    "X25XProofEngine",
    "X25XProof",
    "X25XHasher",
    "CHAIN_PROFILES",
    "ALGORITHM_INFO",
    "X25X_VERSION",
    "X25X_FORK_NAME",
    "get_x25x_info",
]
