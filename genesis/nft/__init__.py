"""
NFT Integration Layer for The Mining Game 3D

This module provides NFT-based access to the WATTxLLM compute resources.
Users can use their Mining Game 3D NFTs (PC components) to access AI compute.

NFT Types:
- CPU NFTs: Access to CPU compute chains
- GPU NFTs: Access to GPU inference/training chains
- Memory NFTs: Access to caching/memory chains
- Storage NFTs: Access to storage chains
- Network NFTs: Access to network bandwidth
- Input/Output NFTs: Access to I/O operations

Payment Models:
1. NFT Ownership: Hold component NFTs for base access
2. Subscription: Monthly/yearly plans
3. Pay-as-you-go: Pay per compute unit with earned coins
4. Mining: Earn compute credits by contributing resources
"""

from genesis.nft.mining_game import (
    MiningGameNFT,
    NFTComponent,
    ComputeCredit,
    NFTRegistry,
)

__all__ = [
    "MiningGameNFT",
    "NFTComponent",
    "ComputeCredit",
    "NFTRegistry",
]
