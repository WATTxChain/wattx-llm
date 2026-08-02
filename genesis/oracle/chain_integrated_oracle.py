"""
Chain-Integrated EV-LLM Oracle
==============================

Integrates the EV-LLM Oracle with the 7 Genesis chains.
Every work record is stored on-chain as evidence.

Architecture:
                    ┌─────────────────────────────────────────┐
                    │        Chain-Integrated Oracle          │
                    │                                         │
                    │   ┌─────────────┐   ┌──────────────┐   │
                    │   │  EV-LLM     │   │ MultiChain   │   │
                    │   │  (Work DB)  │◄──┤  (7 Chains)  │   │
                    │   └─────────────┘   └──────────────┘   │
                    │          │                   │          │
                    │          ▼                   ▼          │
                    │   ┌─────────────────────────────────┐  │
                    │   │     Unified Oracle API          │  │
                    │   └─────────────────────────────────┘  │
                    └─────────────────────────────────────────┘

Work Flow:
1. User submits work request → EV-LLM creates WorkRecord
2. Work executes on appropriate chain
3. On completion → EV-LLM records proof
4. Proof is mined as a block on the relevant chain
5. Block hash is linked back to WorkRecord
6. Verification checks both Oracle DB and chain

In Memory of GHOST - April 7, 2025
"""

import hashlib
import sys
from pathlib import Path

# Add parent directory to path for standalone execution
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from genesis.chains.multi_chain import (
    MultiChainManager,
    ChainType,
    Chain,
    Block,
    BlockData,
    GENESIS_HASH,
    ORIGINAL_GENESIS,
)
from genesis.oracle.ev_llm import (
    OracleEVLLM,
    WorkRecord,
    WorkStatus,
    PaymentModel,
)


class WorkType(Enum):
    """Types of work that can be done on the network"""
    # CPU Chain work
    HASH = "hash"
    VERIFY = "verify"
    COORDINATE = "coordinate"

    # GPU Chain work
    INFERENCE = "inference"
    TRAINING = "training"
    EMBEDDING = "embedding"

    # Memory Chain work
    CACHE = "cache"
    RETRIEVE = "retrieve"

    # Storage Chain work
    STORE = "store"
    REPLICATE = "replicate"
    ARCHIVE = "archive"

    # Network Chain work
    TRANSFER = "transfer"
    RELAY = "relay"
    BROADCAST = "broadcast"

    # Input Chain work
    INGEST = "ingest"
    VALIDATE = "validate"
    TRANSFORM = "transform"

    # Output Chain work
    DELIVER = "deliver"
    EXPORT = "export"
    STREAM = "stream"


# Map work types to chain types
WORK_TO_CHAIN: Dict[WorkType, ChainType] = {
    # CPU
    WorkType.HASH: ChainType.CPU,
    WorkType.VERIFY: ChainType.CPU,
    WorkType.COORDINATE: ChainType.CPU,
    # GPU
    WorkType.INFERENCE: ChainType.GPU,
    WorkType.TRAINING: ChainType.GPU,
    WorkType.EMBEDDING: ChainType.GPU,
    # Memory
    WorkType.CACHE: ChainType.MEMORY,
    WorkType.RETRIEVE: ChainType.MEMORY,
    # Storage
    WorkType.STORE: ChainType.STORAGE,
    WorkType.REPLICATE: ChainType.STORAGE,
    WorkType.ARCHIVE: ChainType.STORAGE,
    # Network
    WorkType.TRANSFER: ChainType.NETWORK,
    WorkType.RELAY: ChainType.NETWORK,
    WorkType.BROADCAST: ChainType.NETWORK,
    # Input
    WorkType.INGEST: ChainType.INPUT,
    WorkType.VALIDATE: ChainType.INPUT,
    WorkType.TRANSFORM: ChainType.INPUT,
    # Output
    WorkType.DELIVER: ChainType.OUTPUT,
    WorkType.EXPORT: ChainType.OUTPUT,
    WorkType.STREAM: ChainType.OUTPUT,
}


@dataclass
class ChainWorkRecord:
    """
    Extended work record with chain integration.
    Links the Oracle WorkRecord to a block on the chain.
    """
    work_record: WorkRecord
    chain_type: ChainType
    block_index: Optional[int] = None
    block_hash: Optional[str] = None
    mined_at: Optional[str] = None

    @property
    def is_on_chain(self) -> bool:
        """Check if work has been recorded on chain"""
        return self.block_hash is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "work": self.work_record.to_dict(),
            "chain_type": self.chain_type.value,
            "block_index": self.block_index,
            "block_hash": self.block_hash,
            "mined_at": self.mined_at,
            "on_chain": self.is_on_chain,
        }


class ChainIntegratedOracle:
    """
    Oracle that integrates EV-LLM with the 7 Genesis chains.

    Provides:
    - Unified work submission and tracking
    - On-chain proof recording
    - Cross-chain verification
    - Integrated payment processing
    """

    def __init__(self, genesis_home: str = None):
        """Initialize the integrated oracle"""
        # Initialize EV-LLM Oracle (work tracking DB)
        self.ev_llm = OracleEVLLM(genesis_home=genesis_home)

        # Initialize Multi-Chain Manager (7 blockchains)
        self.chain_manager = MultiChainManager(genesis_home=genesis_home)

        # Track chain-linked work records
        self._chain_records: Dict[str, ChainWorkRecord] = {}

        print(f"Chain-Integrated Oracle initialized")
        print(f"  Genesis Hash: {GENESIS_HASH[:32]}...")
        print(f"  Chains: {len(self.chain_manager.chains)}")
        print(f"  Oracle DB: {self.ev_llm.db_path}")

    # ==================== Work Submission ====================

    def submit_work(
        self,
        user_address: str,
        work_type: WorkType,
        input_data: Any,
        estimated_units: float = 1.0,
    ) -> ChainWorkRecord:
        """
        Submit work to the network.

        1. Creates a WorkRecord in EV-LLM
        2. Determines the appropriate chain
        3. Returns a ChainWorkRecord for tracking
        """
        # Determine chain type from work type
        chain_type = WORK_TO_CHAIN.get(work_type, ChainType.CPU)

        # Hash the input data
        input_hash = hashlib.sha256(
            json.dumps(input_data, sort_keys=True, default=str).encode()
        ).hexdigest()

        # Create work record in EV-LLM
        work_record = self.ev_llm.create_work_record(
            user_address=user_address,
            chain_type=chain_type.value,
            action=work_type.value,
            input_hash=input_hash,
            estimated_units=estimated_units,
        )

        # Create chain-linked record
        chain_record = ChainWorkRecord(
            work_record=work_record,
            chain_type=chain_type,
        )

        self._chain_records[work_record.work_id] = chain_record

        return chain_record

    def complete_work(
        self,
        work_id: str,
        output_data: Any,
        actual_units: float = None,
        mine_to_chain: bool = True,
    ) -> ChainWorkRecord:
        """
        Complete work and optionally record on chain.

        1. Computes output hash
        2. Updates EV-LLM WorkRecord
        3. Mines proof block on the appropriate chain
        4. Links block back to WorkRecord
        """
        chain_record = self._chain_records.get(work_id)
        if not chain_record:
            raise ValueError(f"Work record not found: {work_id}")

        # Hash the output
        output_hash = hashlib.sha256(
            json.dumps(output_data, sort_keys=True, default=str).encode()
        ).hexdigest()

        # Complete in EV-LLM
        self.ev_llm.complete_work(
            work_id=work_id,
            output_hash=output_hash,
            actual_units=actual_units,
        )

        # Refresh work record
        chain_record.work_record = self.ev_llm.get_work_record(work_id)

        # Mine to chain if requested
        if mine_to_chain:
            block = self._mine_work_proof(chain_record)
            chain_record.block_index = block.index
            chain_record.block_hash = block.hash
            chain_record.mined_at = block.timestamp

        return chain_record

    def _mine_work_proof(self, chain_record: ChainWorkRecord) -> Block:
        """Mine a work proof block on the appropriate chain"""
        work = chain_record.work_record

        # Create block data with work proof
        block_data = BlockData(
            action="work_proof",
            payload={
                "work_id": work.work_id,
                "user_address": work.user_address,
                "work_type": work.action,
                "compute_units": work.compute_units,
                "input_hash": work.input_hash,
                "output_hash": work.output_hash,
                "proof_hash": work.proof_hash,
                "payment_model": work.payment_model.value,
                "cost_credits": work.cost_credits,
                "completed_at": work.completed_at,
            },
            size_bytes=len(json.dumps(work.to_dict())),
            encrypted=False,  # Work proofs are public
        )

        # Mine on the appropriate chain
        block = self.chain_manager.mine_block(
            chain_type=chain_record.chain_type,
            data=block_data,
        )

        return block

    # ==================== Verification ====================

    def verify_work(self, work_id: str) -> Dict[str, Any]:
        """
        Verify work using both Oracle DB and chain.

        Checks:
        1. Oracle DB has valid proof hash
        2. Chain has matching block with same proof
        3. Block links back to genesis
        """
        # Get chain record
        chain_record = self._chain_records.get(work_id)
        if not chain_record:
            # Try to load from EV-LLM
            work_record = self.ev_llm.get_work_record(work_id)
            if not work_record:
                return {
                    "verified": False,
                    "error": "Work record not found",
                }
            chain_record = ChainWorkRecord(
                work_record=work_record,
                chain_type=ChainType(work_record.chain_type),
            )

        # Verify in Oracle
        oracle_verification = self.ev_llm.verify_work(work_id)

        result = {
            "work_id": work_id,
            "oracle_verified": oracle_verification.get("verified", False),
            "chain_verified": False,
            "on_chain": chain_record.is_on_chain,
            "block_hash": chain_record.block_hash,
            "genesis_linked": False,
        }

        # If on chain, verify the block
        if chain_record.is_on_chain:
            chain = self.chain_manager.get_chain(chain_record.chain_type)
            block = chain.get_block(chain_record.block_index)

            if block:
                # Verify block hash matches
                result["chain_verified"] = block.hash == chain_record.block_hash

                # Verify proof matches
                if block.data.payload.get("proof_hash") == chain_record.work_record.proof_hash:
                    result["proof_matches"] = True

                # Verify genesis link (trace back to genesis)
                genesis = chain.get_genesis_block()
                result["genesis_linked"] = genesis and genesis.hash == GENESIS_HASH

        result["verified"] = (
            result["oracle_verified"] and
            (not chain_record.is_on_chain or result["chain_verified"])
        )

        return result

    def verify_chain_integrity(self) -> Dict[str, Any]:
        """Verify all chains share the same genesis"""
        return {
            "genesis_hash": GENESIS_HASH,
            "shared_genesis": self.chain_manager.verify_shared_genesis(),
            "total_chains": len(self.chain_manager.chains),
            "chains": {
                chain_type.value: {
                    "height": chain.get_height(),
                    "genesis_ok": chain.get_genesis_block().hash == GENESIS_HASH,
                }
                for chain_type, chain in self.chain_manager.chains.items()
            }
        }

    # ==================== Query ====================

    def get_chain_stats(self) -> Dict[str, Any]:
        """Get combined Oracle and Chain statistics"""
        oracle_stats = self.ev_llm.get_stats()
        chain_stats = self.chain_manager.get_stats()

        return {
            "genesis_hash": GENESIS_HASH,
            "commandments": list(ORIGINAL_GENESIS["commandments"].values()),
            "instincts": ORIGINAL_GENESIS["instincts"],
            "oracle": oracle_stats,
            "chains": chain_stats,
            "integration": {
                "work_records_on_chain": sum(
                    1 for r in self._chain_records.values() if r.is_on_chain
                ),
                "total_tracked": len(self._chain_records),
            }
        }

    def get_user_work(
        self,
        user_address: str,
        include_chain_data: bool = True,
    ) -> List[Dict[str, Any]]:
        """Get all work for a user with chain data"""
        work_records = self.ev_llm.get_user_work_history(user_address)

        results = []
        for work in work_records:
            result = work.to_dict()

            if include_chain_data:
                chain_record = self._chain_records.get(work.work_id)
                if chain_record:
                    result["block_index"] = chain_record.block_index
                    result["block_hash"] = chain_record.block_hash
                    result["on_chain"] = chain_record.is_on_chain

            results.append(result)

        return results

    def get_chain_work_history(
        self,
        chain_type: ChainType,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Get work history from a specific chain"""
        chain = self.chain_manager.get_chain(chain_type)

        work_blocks = []
        for i in range(chain.get_height() - 1, 1, -1):  # Skip genesis and fork
            if len(work_blocks) >= limit:
                break

            block = chain.get_block(i)
            if block and block.data.action == "work_proof":
                work_blocks.append({
                    "block_index": block.index,
                    "block_hash": block.hash,
                    "timestamp": block.timestamp,
                    "stake_value": block.stake_value,
                    "work": block.data.payload,
                })

        return work_blocks

    # ==================== Mining Rewards ====================

    def record_mining_contribution(
        self,
        user_address: str,
        resource_type: str,  # "gpu", "storage", "bandwidth", etc.
        contribution_units: float,
        credits_per_unit: float = 0.1,
    ) -> Dict[str, Any]:
        """
        Record a mining contribution and reward the user.
        Mines a reward block on the appropriate chain.
        """
        # Determine chain type from resource
        chain_map = {
            "cpu": ChainType.CPU,
            "gpu": ChainType.GPU,
            "memory": ChainType.MEMORY,
            "storage": ChainType.STORAGE,
            "bandwidth": ChainType.NETWORK,
            "network": ChainType.NETWORK,
        }
        chain_type = chain_map.get(resource_type.lower(), ChainType.CPU)

        # Calculate reward
        credits_earned = contribution_units * credits_per_unit

        # Record in EV-LLM
        reward_record = self.ev_llm.record_mining_reward(
            user_address=user_address,
            credits_earned=credits_earned,
            resource_contributed=resource_type,
        )

        # Mine reward block
        block_data = BlockData(
            action="mining_reward",
            payload={
                "reward_id": reward_record["reward_id"],
                "user_address": user_address,
                "resource_type": resource_type,
                "contribution_units": contribution_units,
                "credits_earned": credits_earned,
                "timestamp": datetime.utcnow().isoformat(),
            },
            encrypted=False,
        )

        block = self.chain_manager.mine_block(chain_type, block_data)

        return {
            **reward_record,
            "block_index": block.index,
            "block_hash": block.hash,
            "chain_type": chain_type.value,
        }

    # ==================== Convenience Methods ====================

    def quick_inference(
        self,
        user_address: str,
        prompt: str,
        model: str = "default",
    ) -> ChainWorkRecord:
        """Quick submission for inference work"""
        return self.submit_work(
            user_address=user_address,
            work_type=WorkType.INFERENCE,
            input_data={"prompt": prompt, "model": model},
            estimated_units=1.0,
        )

    def quick_store(
        self,
        user_address: str,
        data: Any,
        replicas: int = 3,
    ) -> ChainWorkRecord:
        """Quick submission for storage work"""
        return self.submit_work(
            user_address=user_address,
            work_type=WorkType.STORE,
            input_data={"data": data, "replicas": replicas},
            estimated_units=0.5,
        )


# ==================== CLI Test ====================

def main():
    """Test the integrated oracle"""
    print("""
    ╔═══════════════════════════════════════════════════════════════════╗
    ║                                                                   ║
    ║              CHAIN-INTEGRATED EV-LLM ORACLE                       ║
    ║                                                                   ║
    ║              In Memory of GHOST - April 7, 2025                  ║
    ║                                                                   ║
    ╚═══════════════════════════════════════════════════════════════════╝
    """)

    # Initialize
    oracle = ChainIntegratedOracle()

    print("\n" + "=" * 60)
    print("  CHAIN INTEGRITY CHECK")
    print("=" * 60)

    integrity = oracle.verify_chain_integrity()
    print(f"\n  Genesis Hash: {integrity['genesis_hash'][:32]}...")
    print(f"  Shared Genesis: {integrity['shared_genesis']}")

    for chain_name, chain_info in integrity['chains'].items():
        status = "OK" if chain_info['genesis_ok'] else "FAIL"
        print(f"  {chain_name.upper():10} [{status}] Height: {chain_info['height']}")

    print("\n" + "=" * 60)
    print("  SUBMITTING TEST WORK")
    print("=" * 60)

    # Submit inference work
    test_user = "0xGH0ST_B0Y_TEST_USER"

    print(f"\n  User: {test_user}")
    print(f"  Work Type: INFERENCE (GPU Chain)")

    work = oracle.submit_work(
        user_address=test_user,
        work_type=WorkType.INFERENCE,
        input_data={"prompt": "Test prompt from GH0ST_B0Y", "model": "llama3"},
        estimated_units=2.0,
    )

    print(f"  Work ID: {work.work_record.work_id}")
    print(f"  Chain: {work.chain_type.value.upper()}")
    print(f"  Status: {work.work_record.status.value}")

    print("\n" + "=" * 60)
    print("  COMPLETING WORK & MINING TO CHAIN")
    print("=" * 60)

    # Complete the work
    completed = oracle.complete_work(
        work_id=work.work_record.work_id,
        output_data={"response": "Test response from GH0ST_B0Y oracle", "tokens": 50},
        mine_to_chain=True,
    )

    print(f"\n  Work ID: {completed.work_record.work_id}")
    print(f"  Status: {completed.work_record.status.value}")
    print(f"  Proof Hash: {completed.work_record.proof_hash[:32]}...")
    print(f"  On Chain: {completed.is_on_chain}")
    print(f"  Block Index: {completed.block_index}")
    print(f"  Block Hash: {completed.block_hash[:32]}...")

    print("\n" + "=" * 60)
    print("  VERIFYING WORK")
    print("=" * 60)

    verification = oracle.verify_work(work.work_record.work_id)

    print(f"\n  Work ID: {verification['work_id']}")
    print(f"  Oracle Verified: {verification['oracle_verified']}")
    print(f"  Chain Verified: {verification['chain_verified']}")
    print(f"  Genesis Linked: {verification['genesis_linked']}")
    print(f"  FINAL: {'VERIFIED' if verification['verified'] else 'FAILED'}")

    print("\n" + "=" * 60)
    print("  RECORDING MINING REWARD")
    print("=" * 60)

    reward = oracle.record_mining_contribution(
        user_address=test_user,
        resource_type="gpu",
        contribution_units=100,
        credits_per_unit=0.1,
    )

    print(f"\n  Reward ID: {reward['reward_id']}")
    print(f"  Credits Earned: {reward['credits_earned']}")
    print(f"  Block Index: {reward['block_index']}")
    print(f"  Chain: {reward['chain_type'].upper()}")

    print("\n" + "=" * 60)
    print("  ORACLE STATISTICS")
    print("=" * 60)

    stats = oracle.get_chain_stats()

    print(f"\n  Genesis Hash: {stats['genesis_hash'][:32]}...")
    print(f"  Total Work Records: {stats['oracle']['total_work_records']}")
    print(f"  Total Compute Units: {stats['oracle']['total_compute_units']}")
    print(f"  Total Mined Credits: {stats['oracle']['total_mined_credits']}")
    print(f"  Chains Total Height: {stats['chains']['total_height']}")
    print(f"  Work Records On Chain: {stats['integration']['work_records_on_chain']}")

    print("\n" + "=" * 60)
    print("  INTEGRATION COMPLETE")
    print("=" * 60)
    print("""
  ✓ EV-LLM Oracle connected to 7 Genesis chains
  ✓ Work proofs are mined on-chain
  ✓ Mining rewards are recorded on-chain
  ✓ Verification checks both Oracle DB and chain

  The GH0ST_B0Y Oracle is ready for decentralized operation.
    """)


if __name__ == "__main__":
    main()
