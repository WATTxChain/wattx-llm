#!/usr/bin/env python3
"""
nuChain zkRollup - Layer 2 on Altcoinchain
═══════════════════════════════════════════════════════════════════════════════

A zkRollup implementation integrated with the ViRtUaL_B0Y 7-chain system.
Uses Cysic-compatible hardware zkProof generation.

Architecture:
  L1 (Altcoinchain) ←→ nuChain zkRollup ←→ ViRtUaL_B0Y 7-Chain System

Chain Roles in zkRollup:
  CPU:     ZK circuit compilation, state root computation
  GPU:     Parallel proof generation (Cysic acceleration)
  MEMORY:  Transaction mempool, state caching
  STORAGE: State tree storage, proof archival (IPFS)
  NETWORK: Sequencer coordination, cross-chain messaging
  INPUT:   Transaction ingestion from L1
  OUTPUT:  Proof broadcasting, L1 submission

Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9
In Memory of GHOST - April 7, 2025
"""

import hashlib
import json
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum
from collections import OrderedDict
import struct


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

NUCHAIN_VERSION = "1.0.0"
NUCHAIN_CHAIN_ID = 23300  # nuChain L2 chain ID

# L1 Contract on Altcoinchain
L1_CONTRACTS = {
    "bridge": "0x0000000000000000000000000000000000000000",  # To be deployed
    "verifier": "0x0000000000000000000000000000000000000000",  # To be deployed
    "watt": "0x6645143e49B3a15d8F205658903a55E520444698",  # WATT token on Altcoinchain
}

# Rollup parameters
BATCH_SIZE = 100  # Transactions per batch
PROOF_WINDOW = 3600  # Seconds to submit proof
CHALLENGE_PERIOD = 86400  # 24 hours for fraud proofs


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class TxType(Enum):
    """Transaction types in nuChain"""
    TRANSFER = "transfer"
    DEPOSIT = "deposit"
    WITHDRAW = "withdraw"
    MINT = "mint"
    BURN = "burn"
    CONTRACT_CALL = "contract_call"
    NFT_STAKE = "nft_stake"
    NFT_UNSTAKE = "nft_unstake"
    WATT_CLAIM = "watt_claim"


class BatchStatus(Enum):
    """Batch lifecycle status"""
    PENDING = "pending"
    SEQUENCED = "sequenced"
    PROVING = "proving"
    PROVED = "proved"
    SUBMITTED = "submitted"
    FINALIZED = "finalized"
    CHALLENGED = "challenged"


@dataclass
class L2Transaction:
    """A transaction on nuChain L2"""
    tx_hash: str
    tx_type: TxType
    from_addr: str
    to_addr: str
    value: int  # In smallest unit (wei)
    data: bytes
    nonce: int
    gas_limit: int
    gas_price: int
    signature: bytes
    timestamp: float = field(default_factory=time.time)

    # NFT trait modifiers (from Mining Game)
    nft_gas_discount: float = 1.0  # Gas discount from efficiency
    nft_priority_boost: int = 0    # Priority from stake weight

    def to_bytes(self) -> bytes:
        """Serialize transaction for hashing"""
        return json.dumps({
            "type": self.tx_type.value,
            "from": self.from_addr,
            "to": self.to_addr,
            "value": self.value,
            "data": self.data.hex(),
            "nonce": self.nonce,
            "gas_limit": self.gas_limit,
            "gas_price": self.gas_price,
        }, sort_keys=True).encode()

    def compute_hash(self) -> str:
        """Compute transaction hash"""
        return hashlib.sha256(self.to_bytes()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tx_hash": self.tx_hash,
            "tx_type": self.tx_type.value,
            "from": self.from_addr,
            "to": self.to_addr,
            "value": self.value,
            "data": self.data.hex(),
            "nonce": self.nonce,
            "gas_limit": self.gas_limit,
            "gas_price": self.gas_price,
            "timestamp": self.timestamp,
            "nft_gas_discount": self.nft_gas_discount,
            "nft_priority_boost": self.nft_priority_boost,
        }


@dataclass
class StateLeaf:
    """A leaf in the state tree (account state)"""
    address: str
    balance: int
    nonce: int
    code_hash: str = "0x" + "0" * 64  # Contract code hash
    storage_root: str = "0x" + "0" * 64  # Storage trie root

    # NFT-related state
    staked_nfts: List[int] = field(default_factory=list)
    watt_earned: int = 0
    mining_power: int = 0  # From NFT hashrate

    def to_bytes(self) -> bytes:
        """Serialize for Merkle tree"""
        return json.dumps({
            "address": self.address,
            "balance": self.balance,
            "nonce": self.nonce,
            "code_hash": self.code_hash,
            "storage_root": self.storage_root,
            "staked_nfts": self.staked_nfts,
            "watt_earned": self.watt_earned,
            "mining_power": self.mining_power,
        }, sort_keys=True).encode()

    def leaf_hash(self) -> str:
        """Compute leaf hash for Merkle tree"""
        return hashlib.sha256(self.to_bytes()).hexdigest()


@dataclass
class TransactionBatch:
    """A batch of transactions to be proved"""
    batch_id: int
    transactions: List[L2Transaction]
    pre_state_root: str
    post_state_root: str
    timestamp: float
    sequencer: str
    status: BatchStatus = BatchStatus.PENDING
    proof: Optional[bytes] = None
    proof_hash: Optional[str] = None
    l1_tx_hash: Optional[str] = None

    def batch_hash(self) -> str:
        """Compute batch commitment hash"""
        tx_hashes = [tx.tx_hash for tx in self.transactions]
        data = json.dumps({
            "batch_id": self.batch_id,
            "tx_hashes": tx_hashes,
            "pre_state_root": self.pre_state_root,
            "post_state_root": self.post_state_root,
            "timestamp": self.timestamp,
            "sequencer": self.sequencer,
        }, sort_keys=True).encode()
        return hashlib.sha256(data).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "tx_count": len(self.transactions),
            "pre_state_root": self.pre_state_root,
            "post_state_root": self.post_state_root,
            "timestamp": self.timestamp,
            "sequencer": self.sequencer,
            "status": self.status.value,
            "batch_hash": self.batch_hash(),
            "proof_hash": self.proof_hash,
            "l1_tx_hash": self.l1_tx_hash,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# MERKLE TREE (Sparse Merkle Tree for State)
# ═══════════════════════════════════════════════════════════════════════════════

class SparseMerkleTree:
    """
    Sparse Merkle Tree for L2 state.
    Used for efficient state proofs in zkRollup.
    """

    TREE_DEPTH = 160  # 160-bit address space
    EMPTY_HASH = hashlib.sha256(b"").hexdigest()

    def __init__(self):
        self.leaves: Dict[str, str] = {}  # address -> leaf_hash
        self._cache: Dict[int, Dict[str, str]] = {}  # level -> {path: hash}
        self._root: Optional[str] = None

    def _hash_pair(self, left: str, right: str) -> str:
        """Hash two nodes together"""
        return hashlib.sha256(f"{left}{right}".encode()).hexdigest()

    def _get_empty_hash(self, level: int) -> str:
        """Get empty hash for a given level (cached)"""
        if level == 0:
            return self.EMPTY_HASH
        # For sparse tree, empty subtrees have deterministic hashes
        empty = self.EMPTY_HASH
        for _ in range(level):
            empty = self._hash_pair(empty, empty)
        return empty

    def _address_to_path(self, address: str) -> List[int]:
        """Convert address to binary path"""
        # Remove 0x prefix and convert to int
        addr_int = int(address, 16) if address.startswith("0x") else int(address, 16)
        # Convert to binary path (160 bits)
        path = []
        for i in range(self.TREE_DEPTH):
            path.append((addr_int >> (self.TREE_DEPTH - 1 - i)) & 1)
        return path

    def update(self, address: str, leaf_hash: str):
        """Update a leaf in the tree"""
        self.leaves[address.lower()] = leaf_hash
        self._root = None  # Invalidate root cache

    def get_root(self) -> str:
        """Compute the Merkle root"""
        if self._root is not None:
            return self._root

        if not self.leaves:
            return self._get_empty_hash(self.TREE_DEPTH)

        # Build tree from leaves
        current_level = {}
        for address, leaf_hash in self.leaves.items():
            path = self._address_to_path(address)
            path_key = "".join(str(b) for b in path)
            current_level[path_key] = leaf_hash

        # Compute root level by level
        for level in range(self.TREE_DEPTH - 1, -1, -1):
            next_level = {}
            processed = set()

            for path_key in current_level:
                parent_key = path_key[:level] if level > 0 else ""
                if parent_key in processed:
                    continue

                # Get left and right children
                left_key = parent_key + "0" + "0" * (self.TREE_DEPTH - level - 1)
                right_key = parent_key + "1" + "0" * (self.TREE_DEPTH - level - 1)

                left_hash = current_level.get(left_key[:len(path_key)], self._get_empty_hash(self.TREE_DEPTH - level - 1))
                right_hash = current_level.get(right_key[:len(path_key)], self._get_empty_hash(self.TREE_DEPTH - level - 1))

                next_level[parent_key] = self._hash_pair(left_hash, right_hash)
                processed.add(parent_key)

            current_level = next_level if next_level else current_level

        self._root = current_level.get("", self._get_empty_hash(self.TREE_DEPTH))
        return self._root

    def get_proof(self, address: str) -> List[Tuple[str, int]]:
        """Get Merkle proof for an address"""
        # Returns list of (sibling_hash, direction) pairs
        # This is a simplified version - full implementation would track siblings
        path = self._address_to_path(address)
        proof = []
        for i, direction in enumerate(path):
            sibling_hash = self._get_empty_hash(self.TREE_DEPTH - i - 1)
            proof.append((sibling_hash, 1 - direction))
        return proof


# ═══════════════════════════════════════════════════════════════════════════════
# ZK PROOF STRUCTURE (Cysic-Compatible)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ZKProof:
    """
    Zero-Knowledge Proof structure compatible with Cysic hardware acceleration.

    Cysic uses specialized hardware for:
    - MSM (Multi-Scalar Multiplication)
    - NTT (Number Theoretic Transform)
    - Polynomial commitment
    """

    # Proof type (Groth16, PLONK, etc.)
    proof_system: str = "groth16"

    # Proof components
    pi_a: List[str] = field(default_factory=list)  # G1 point
    pi_b: List[List[str]] = field(default_factory=list)  # G2 point
    pi_c: List[str] = field(default_factory=list)  # G1 point

    # Public inputs
    public_inputs: List[str] = field(default_factory=list)

    # Cysic hardware metadata
    cysic_accelerated: bool = False
    hardware_id: Optional[str] = None
    compute_time_ms: int = 0

    # Proof metadata
    circuit_hash: str = ""
    batch_id: int = 0
    timestamp: float = field(default_factory=time.time)

    def to_bytes(self) -> bytes:
        """Serialize proof for verification"""
        return json.dumps(asdict(self), sort_keys=True).encode()

    def proof_hash(self) -> str:
        """Hash of the proof"""
        return hashlib.sha256(self.to_bytes()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ═══════════════════════════════════════════════════════════════════════════════
# NUCHAIN ROLLUP ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class NuChainRollup:
    """
    nuChain zkRollup engine integrated with ViRtUaL_B0Y 7-chain system.
    """

    def __init__(self, genesis_hash: str = None):
        self.genesis_hash = genesis_hash or "fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9"
        self.chain_id = NUCHAIN_CHAIN_ID
        self.version = NUCHAIN_VERSION

        # State
        self.state_tree = SparseMerkleTree()
        self.accounts: Dict[str, StateLeaf] = {}

        # Transaction mempool (handled by MEMORY chain)
        self.mempool: OrderedDict[str, L2Transaction] = OrderedDict()

        # Batches
        self.batches: Dict[int, TransactionBatch] = {}
        self.current_batch_id = 0
        self.pending_txs: List[L2Transaction] = []

        # Sequencer state (handled by NETWORK chain)
        self.sequencer_address: Optional[str] = None
        self.last_batch_time = time.time()

        # Proofs (generated by GPU chain with Cysic)
        self.proofs: Dict[int, ZKProof] = {}

        # L1 bridge state (handled by INPUT/OUTPUT chains)
        self.pending_deposits: List[Dict] = []
        self.pending_withdrawals: List[Dict] = []

        # 7-chain integration
        self.chain_manager = None

        print(f"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║                         nuChain zkRollup v{NUCHAIN_VERSION}                              ║
║                                                                               ║
║  Layer 2 on Altcoinchain with Cysic Hardware zkProofs                        ║
║  Chain ID: {NUCHAIN_CHAIN_ID}                                                           ║
║                                                                               ║
║  Genesis: {self.genesis_hash[:20]}...                                ║
║  In Memory of GHOST - April 7, 2025                                           ║
╚═══════════════════════════════════════════════════════════════════════════════╝
""")

    def set_chain_manager(self, manager):
        """Connect to ViRtUaL_B0Y 7-chain system"""
        self.chain_manager = manager
        print("[nuChain] Connected to 7-chain system")

    # ═══════════════════════════════════════════════════════════════════════════
    # ACCOUNT MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════

    def get_account(self, address: str) -> StateLeaf:
        """Get or create account state"""
        address = address.lower()
        if address not in self.accounts:
            self.accounts[address] = StateLeaf(
                address=address,
                balance=0,
                nonce=0,
            )
        return self.accounts[address]

    def update_account(self, account: StateLeaf):
        """Update account in state tree"""
        self.accounts[account.address.lower()] = account
        self.state_tree.update(account.address, account.leaf_hash())

    def get_state_root(self) -> str:
        """Get current state root"""
        return self.state_tree.get_root()

    # ═══════════════════════════════════════════════════════════════════════════
    # TRANSACTION HANDLING
    # ═══════════════════════════════════════════════════════════════════════════

    def submit_transaction(self, tx: L2Transaction) -> str:
        """Submit transaction to mempool (MEMORY chain)"""
        # Validate transaction
        if not self._validate_transaction(tx):
            raise ValueError("Invalid transaction")

        # Compute hash if not set
        if not tx.tx_hash:
            tx.tx_hash = tx.compute_hash()

        # Add to mempool with priority based on NFT stake weight
        self.mempool[tx.tx_hash] = tx

        # Record on MEMORY chain if connected
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.MEMORY)
            data = BlockData(
                action="l2_tx_mempool",
                payload={
                    "tx_hash": tx.tx_hash,
                    "tx_type": tx.tx_type.value,
                    "from": tx.from_addr,
                    "to": tx.to_addr,
                    "value": tx.value,
                    "mempool_size": len(self.mempool),
                },
            )
            chain.mine_block(data, difficulty=1, use_x25x=True)

        return tx.tx_hash

    def _validate_transaction(self, tx: L2Transaction) -> bool:
        """Validate transaction"""
        # Get sender account
        sender = self.get_account(tx.from_addr)

        # Check nonce
        if tx.nonce != sender.nonce:
            return False

        # Check balance for transfers
        if tx.tx_type == TxType.TRANSFER:
            total_cost = tx.value + (tx.gas_limit * tx.gas_price)
            if sender.balance < total_cost:
                return False

        return True

    def _apply_transaction(self, tx: L2Transaction) -> bool:
        """Apply transaction to state"""
        sender = self.get_account(tx.from_addr)

        if tx.tx_type == TxType.TRANSFER:
            receiver = self.get_account(tx.to_addr)

            # Deduct from sender
            gas_cost = tx.gas_limit * tx.gas_price * tx.nft_gas_discount
            total_cost = tx.value + int(gas_cost)

            if sender.balance < total_cost:
                return False

            sender.balance -= total_cost
            sender.nonce += 1

            # Credit receiver
            receiver.balance += tx.value

            self.update_account(sender)
            self.update_account(receiver)

        elif tx.tx_type == TxType.DEPOSIT:
            # Deposit from L1
            receiver = self.get_account(tx.to_addr)
            receiver.balance += tx.value
            self.update_account(receiver)

        elif tx.tx_type == TxType.WITHDRAW:
            # Withdraw to L1
            if sender.balance < tx.value:
                return False
            sender.balance -= tx.value
            sender.nonce += 1
            self.update_account(sender)

            # Add to pending withdrawals
            self.pending_withdrawals.append({
                "address": tx.from_addr,
                "amount": tx.value,
                "tx_hash": tx.tx_hash,
                "timestamp": time.time(),
            })

        elif tx.tx_type == TxType.NFT_STAKE:
            # Stake NFT for mining power
            nft_id = int.from_bytes(tx.data[:32], 'big') if len(tx.data) >= 32 else 0
            sender.staked_nfts.append(nft_id)
            # Mining power would be calculated from NFT traits
            sender.mining_power += 100  # Placeholder
            sender.nonce += 1
            self.update_account(sender)

        elif tx.tx_type == TxType.WATT_CLAIM:
            # Claim earned WATT
            watt_amount = sender.watt_earned
            sender.watt_earned = 0
            sender.balance += watt_amount
            sender.nonce += 1
            self.update_account(sender)

        return True

    # ═══════════════════════════════════════════════════════════════════════════
    # BATCH PROCESSING (SEQUENCER - NETWORK CHAIN)
    # ═══════════════════════════════════════════════════════════════════════════

    def create_batch(self, sequencer: str = None) -> TransactionBatch:
        """Create a new batch from pending transactions"""
        sequencer = sequencer or self.sequencer_address or "0x" + "0" * 40

        # Get pre-state root
        pre_state_root = self.get_state_root()

        # Select transactions (prioritize by NFT stake weight)
        selected_txs = []
        sorted_mempool = sorted(
            self.mempool.values(),
            key=lambda tx: (tx.nft_priority_boost, tx.gas_price),
            reverse=True
        )

        for tx in sorted_mempool[:BATCH_SIZE]:
            selected_txs.append(tx)
            del self.mempool[tx.tx_hash]

        if not selected_txs:
            raise ValueError("No transactions to batch")

        # Apply transactions
        for tx in selected_txs:
            self._apply_transaction(tx)

        # Get post-state root
        post_state_root = self.get_state_root()

        # Create batch
        self.current_batch_id += 1
        batch = TransactionBatch(
            batch_id=self.current_batch_id,
            transactions=selected_txs,
            pre_state_root=pre_state_root,
            post_state_root=post_state_root,
            timestamp=time.time(),
            sequencer=sequencer,
            status=BatchStatus.SEQUENCED,
        )

        self.batches[batch.batch_id] = batch

        # Record on NETWORK chain
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.NETWORK)
            data = BlockData(
                action="l2_batch_sequenced",
                payload={
                    "batch_id": batch.batch_id,
                    "tx_count": len(batch.transactions),
                    "pre_state_root": pre_state_root,
                    "post_state_root": post_state_root,
                    "batch_hash": batch.batch_hash(),
                },
            )
            chain.mine_block(data, difficulty=1, use_x25x=True)

        return batch

    # ═══════════════════════════════════════════════════════════════════════════
    # ZK PROOF GENERATION (GPU CHAIN + CYSIC)
    # ═══════════════════════════════════════════════════════════════════════════

    def generate_proof(self, batch_id: int, use_cysic: bool = True) -> ZKProof:
        """
        Generate ZK proof for a batch.
        Uses GPU chain for parallel computation and Cysic hardware acceleration.
        """
        batch = self.batches.get(batch_id)
        if not batch:
            raise ValueError(f"Batch {batch_id} not found")

        if batch.status != BatchStatus.SEQUENCED:
            raise ValueError(f"Batch {batch_id} not ready for proving")

        batch.status = BatchStatus.PROVING

        start_time = time.time()

        # Build circuit inputs
        public_inputs = [
            batch.pre_state_root,
            batch.post_state_root,
            batch.batch_hash(),
            str(len(batch.transactions)),
        ]

        # Simulate proof generation
        # In production, this would call Cysic hardware or run actual ZK prover
        proof = ZKProof(
            proof_system="groth16",
            pi_a=[
                hashlib.sha256(f"pi_a_0_{batch_id}".encode()).hexdigest(),
                hashlib.sha256(f"pi_a_1_{batch_id}".encode()).hexdigest(),
            ],
            pi_b=[
                [
                    hashlib.sha256(f"pi_b_0_0_{batch_id}".encode()).hexdigest(),
                    hashlib.sha256(f"pi_b_0_1_{batch_id}".encode()).hexdigest(),
                ],
                [
                    hashlib.sha256(f"pi_b_1_0_{batch_id}".encode()).hexdigest(),
                    hashlib.sha256(f"pi_b_1_1_{batch_id}".encode()).hexdigest(),
                ],
            ],
            pi_c=[
                hashlib.sha256(f"pi_c_0_{batch_id}".encode()).hexdigest(),
                hashlib.sha256(f"pi_c_1_{batch_id}".encode()).hexdigest(),
            ],
            public_inputs=public_inputs,
            cysic_accelerated=use_cysic,
            hardware_id="cysic-zk-001" if use_cysic else None,
            compute_time_ms=int((time.time() - start_time) * 1000),
            circuit_hash=hashlib.sha256(b"nuchain_state_transition_v1").hexdigest(),
            batch_id=batch_id,
        )

        # Store proof
        self.proofs[batch_id] = proof
        batch.proof = proof.to_bytes()
        batch.proof_hash = proof.proof_hash()
        batch.status = BatchStatus.PROVED

        # Record on GPU chain (proof generation)
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.GPU)
            data = BlockData(
                action="l2_proof_generated",
                payload={
                    "batch_id": batch_id,
                    "proof_hash": proof.proof_hash(),
                    "proof_system": proof.proof_system,
                    "cysic_accelerated": proof.cysic_accelerated,
                    "compute_time_ms": proof.compute_time_ms,
                    "public_inputs": public_inputs,
                },
            )
            chain.mine_block(data, difficulty=2, use_x25x=True)

        # Store proof on IPFS via STORAGE chain
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.STORAGE)
            data = BlockData(
                action="l2_proof_stored",
                payload={
                    "batch_id": batch_id,
                    "proof_hash": proof.proof_hash(),
                    "proof_size": len(proof.to_bytes()),
                },
            )
            chain.mine_block(data, difficulty=1, use_x25x=True)

        return proof

    # ═══════════════════════════════════════════════════════════════════════════
    # L1 SUBMISSION (OUTPUT CHAIN)
    # ═══════════════════════════════════════════════════════════════════════════

    def submit_to_l1(self, batch_id: int) -> Dict[str, Any]:
        """
        Submit batch proof to L1 (Altcoinchain).
        Handled by OUTPUT chain.
        """
        batch = self.batches.get(batch_id)
        proof = self.proofs.get(batch_id)

        if not batch or not proof:
            raise ValueError(f"Batch {batch_id} or proof not found")

        if batch.status != BatchStatus.PROVED:
            raise ValueError(f"Batch {batch_id} not proved")

        # Prepare L1 submission data
        submission = {
            "batch_id": batch_id,
            "batch_hash": batch.batch_hash(),
            "pre_state_root": batch.pre_state_root,
            "post_state_root": batch.post_state_root,
            "proof_hash": proof.proof_hash(),
            "tx_count": len(batch.transactions),
            "timestamp": time.time(),
        }

        # In production, this would call L1 contract
        # For now, simulate L1 tx hash
        l1_tx_hash = hashlib.sha256(json.dumps(submission).encode()).hexdigest()

        batch.l1_tx_hash = l1_tx_hash
        batch.status = BatchStatus.SUBMITTED

        # Record on OUTPUT chain
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.OUTPUT)
            data = BlockData(
                action="l2_l1_submission",
                payload={
                    "batch_id": batch_id,
                    "l1_tx_hash": l1_tx_hash,
                    "l1_contract": L1_CONTRACTS["verifier"],
                    "submission_data": submission,
                },
            )
            chain.mine_block(data, difficulty=1, use_x25x=True)

        return {
            "success": True,
            "batch_id": batch_id,
            "l1_tx_hash": l1_tx_hash,
            "status": batch.status.value,
        }

    # ═══════════════════════════════════════════════════════════════════════════
    # L1 DEPOSITS (INPUT CHAIN)
    # ═══════════════════════════════════════════════════════════════════════════

    def process_deposit(self, from_l1: str, to_l2: str, amount: int, l1_tx_hash: str) -> str:
        """
        Process deposit from L1 to L2.
        Handled by INPUT chain.
        """
        # Create deposit transaction
        tx = L2Transaction(
            tx_hash="",
            tx_type=TxType.DEPOSIT,
            from_addr=from_l1,
            to_addr=to_l2,
            value=amount,
            data=bytes.fromhex(l1_tx_hash),
            nonce=0,
            gas_limit=21000,
            gas_price=0,  # Deposits are gas-free
            signature=b"",
        )
        tx.tx_hash = tx.compute_hash()

        # Apply immediately (deposits bypass mempool)
        self._apply_transaction(tx)

        # Record on INPUT chain
        if self.chain_manager:
            from genesis.chains.multi_chain import BlockData, ChainType
            chain = self.chain_manager.get_chain(ChainType.INPUT)
            data = BlockData(
                action="l2_deposit",
                payload={
                    "l1_tx_hash": l1_tx_hash,
                    "from_l1": from_l1,
                    "to_l2": to_l2,
                    "amount": amount,
                    "l2_tx_hash": tx.tx_hash,
                },
            )
            chain.mine_block(data, difficulty=1, use_x25x=True)

        return tx.tx_hash

    # ═══════════════════════════════════════════════════════════════════════════
    # ROLLUP STATUS
    # ═══════════════════════════════════════════════════════════════════════════

    def get_status(self) -> Dict[str, Any]:
        """Get rollup status"""
        return {
            "version": self.version,
            "chain_id": self.chain_id,
            "genesis_hash": self.genesis_hash,
            "state_root": self.get_state_root(),
            "total_accounts": len(self.accounts),
            "mempool_size": len(self.mempool),
            "total_batches": len(self.batches),
            "current_batch_id": self.current_batch_id,
            "pending_deposits": len(self.pending_deposits),
            "pending_withdrawals": len(self.pending_withdrawals),
            "l1_contracts": L1_CONTRACTS,
            "batch_stats": {
                "pending": sum(1 for b in self.batches.values() if b.status == BatchStatus.PENDING),
                "sequenced": sum(1 for b in self.batches.values() if b.status == BatchStatus.SEQUENCED),
                "proving": sum(1 for b in self.batches.values() if b.status == BatchStatus.PROVING),
                "proved": sum(1 for b in self.batches.values() if b.status == BatchStatus.PROVED),
                "submitted": sum(1 for b in self.batches.values() if b.status == BatchStatus.SUBMITTED),
                "finalized": sum(1 for b in self.batches.values() if b.status == BatchStatus.FINALIZED),
            },
        }


# ═══════════════════════════════════════════════════════════════════════════════
# DEMO
# ═══════════════════════════════════════════════════════════════════════════════

def demo():
    """Demo the nuChain zkRollup"""
    rollup = NuChainRollup()

    # Create some test accounts
    alice = "0x" + "a" * 40
    bob = "0x" + "b" * 40

    # Process a deposit for Alice
    print("\n[1] Processing deposit for Alice...")
    deposit_hash = rollup.process_deposit(
        from_l1="0x" + "1" * 40,
        to_l2=alice,
        amount=1000000000000000000,  # 1 ETH equivalent
        l1_tx_hash="abc123",
    )
    print(f"    Deposit tx: {deposit_hash[:16]}...")
    print(f"    Alice balance: {rollup.get_account(alice).balance}")

    # Submit transfer from Alice to Bob
    print("\n[2] Submitting transfer from Alice to Bob...")
    tx = L2Transaction(
        tx_hash="",
        tx_type=TxType.TRANSFER,
        from_addr=alice,
        to_addr=bob,
        value=100000000000000000,  # 0.1 ETH
        data=b"",
        nonce=0,
        gas_limit=21000,
        gas_price=1000000000,
        signature=b"sig",
    )
    tx_hash = rollup.submit_transaction(tx)
    print(f"    Transaction: {tx_hash[:16]}...")
    print(f"    Mempool size: {len(rollup.mempool)}")

    # Create batch
    print("\n[3] Creating batch...")
    batch = rollup.create_batch(sequencer="0x" + "5" * 40)
    print(f"    Batch ID: {batch.batch_id}")
    print(f"    Transactions: {len(batch.transactions)}")
    print(f"    Pre-state root: {batch.pre_state_root[:16]}...")
    print(f"    Post-state root: {batch.post_state_root[:16]}...")

    # Generate proof
    print("\n[4] Generating ZK proof (Cysic-accelerated)...")
    proof = rollup.generate_proof(batch.batch_id, use_cysic=True)
    print(f"    Proof hash: {proof.proof_hash()[:16]}...")
    print(f"    Cysic accelerated: {proof.cysic_accelerated}")
    print(f"    Compute time: {proof.compute_time_ms}ms")

    # Submit to L1
    print("\n[5] Submitting to L1...")
    result = rollup.submit_to_l1(batch.batch_id)
    print(f"    L1 tx hash: {result['l1_tx_hash'][:16]}...")
    print(f"    Status: {result['status']}")

    # Show final status
    print("\n[6] Rollup Status:")
    status = rollup.get_status()
    print(f"    State root: {status['state_root'][:16]}...")
    print(f"    Total accounts: {status['total_accounts']}")
    print(f"    Total batches: {status['total_batches']}")

    print(f"\n    Alice balance: {rollup.get_account(alice).balance}")
    print(f"    Bob balance: {rollup.get_account(bob).balance}")


if __name__ == "__main__":
    demo()
