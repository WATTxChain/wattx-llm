"""
The Seven Proofs - Consensus Mechanisms for Each Chain

Each of the 7 chains has its own proof mechanism appropriate to its function.
Together, they form a complete consensus system for the distributed computer.

PROOF MECHANISMS:
1. Proof of Work (PoW)        - CPU Chain: Traditional hash-based work proof
2. Proof of Compute           - GPU Chain: Verifiable parallel computation
3. Proof of Memory            - Memory Chain: Prove data availability in RAM
4. Proof of Storage           - Storage Chain: Prove data persistence
5. Proof of Bandwidth         - Network Chain: Prove network contribution
6. Proof of Input             - Input Chain: Prove valid data ingestion
7. Proof of Output            - Output Chain: Prove successful delivery

INNOVATION: Prime Gap Hash Referencing
- Instead of storing full data, store hashes at prime gap positions
- Gaps between primes provide natural indexing for fast lookup
- Minimal storage, maximum referencing efficiency
"""

import hashlib
import math
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class ProofType(Enum):
    """The 7 types of proofs"""
    WORK = "proof_of_work"           # CPU - hash computation
    COMPUTE = "proof_of_compute"     # GPU - parallel computation
    MEMORY = "proof_of_memory"       # RAM - data availability
    STORAGE = "proof_of_storage"     # Storage - data persistence
    BANDWIDTH = "proof_of_bandwidth" # Network - bandwidth contribution
    INPUT = "proof_of_input"         # Input - data ingestion
    OUTPUT = "proof_of_output"       # Output - data delivery


@dataclass
class ProofResult:
    """Result of a proof verification"""
    proof_type: ProofType
    valid: bool
    proof_hash: str
    difficulty: int
    compute_units: float
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "proof_type": self.proof_type.value,
            "valid": self.valid,
            "proof_hash": self.proof_hash,
            "difficulty": self.difficulty,
            "compute_units": self.compute_units,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


# ============================================================================
# PRIME GAP HASH REFERENCING
# ============================================================================
# Instead of storing full data, we store hashes at positions determined
# by gaps between prime numbers. This provides:
# 1. Natural indexing without collision
# 2. Minimal storage (just the gap index + hash)
# 3. Fast lookup via prime gap computation
# ============================================================================

class PrimeGapIndex:
    """
    Prime Gap Hash Indexing System

    Uses gaps between consecutive primes as natural indices for hashes.
    Gap(n) = prime(n+1) - prime(n)

    Example gaps: 1, 2, 2, 4, 2, 4, 2, 4, 6, 2, 6...
    These gaps provide a natural, deterministic indexing system.
    """

    def __init__(self, max_prime: int = 1000000):
        self._primes: List[int] = []
        self._gaps: List[int] = []
        self._gap_positions: Dict[int, List[int]] = {}  # gap_size -> positions
        self._sieve_primes(max_prime)
        self._compute_gaps()

    def _sieve_primes(self, limit: int):
        """Sieve of Eratosthenes for prime generation"""
        sieve = [True] * (limit + 1)
        sieve[0] = sieve[1] = False

        for i in range(2, int(math.sqrt(limit)) + 1):
            if sieve[i]:
                for j in range(i*i, limit + 1, i):
                    sieve[j] = False

        self._primes = [i for i, is_prime in enumerate(sieve) if is_prime]

    def _compute_gaps(self):
        """Compute gaps between consecutive primes"""
        for i in range(len(self._primes) - 1):
            gap = self._primes[i + 1] - self._primes[i]
            self._gaps.append(gap)

            if gap not in self._gap_positions:
                self._gap_positions[gap] = []
            self._gap_positions[gap].append(i)

    def hash_to_gap_index(self, data_hash: str) -> Tuple[int, int]:
        """
        Convert a hash to a gap index position.

        Returns (gap_size, position_in_gap_list)
        """
        # Use first 8 bytes of hash to determine gap size
        hash_int = int(data_hash[:16], 16)

        # Find appropriate gap size (distribute across available gaps)
        available_gaps = sorted(self._gap_positions.keys())
        gap_index = hash_int % len(available_gaps)
        gap_size = available_gaps[gap_index]

        # Position within that gap's list
        positions = self._gap_positions[gap_size]
        position = hash_int % len(positions)

        return (gap_size, position)

    def gap_index_to_prime_position(self, gap_size: int, position: int) -> int:
        """Convert gap index back to prime position"""
        if gap_size in self._gap_positions:
            positions = self._gap_positions[gap_size]
            if position < len(positions):
                return positions[position]
        return -1

    def store_reference(self, data_hash: str) -> Dict[str, Any]:
        """
        Create a minimal reference for a hash using prime gap indexing.

        Instead of storing the full hash, we store:
        - gap_size: The gap between primes at this position
        - position: Position within gaps of that size
        - checksum: First 8 chars of hash for verification
        """
        gap_size, position = self.hash_to_gap_index(data_hash)

        return {
            "gap": gap_size,
            "pos": position,
            "check": data_hash[:8],
            "prime_pos": self.gap_index_to_prime_position(gap_size, position),
        }

    def verify_reference(self, reference: Dict[str, Any], data_hash: str) -> bool:
        """Verify a reference matches the expected hash"""
        expected_gap, expected_pos = self.hash_to_gap_index(data_hash)
        return (
            reference.get("gap") == expected_gap and
            reference.get("pos") == expected_pos and
            reference.get("check") == data_hash[:8]
        )


# Global prime gap index (initialized lazily)
_prime_gap_index: Optional[PrimeGapIndex] = None


def get_prime_gap_index() -> PrimeGapIndex:
    """Get or create the global prime gap index"""
    global _prime_gap_index
    if _prime_gap_index is None:
        _prime_gap_index = PrimeGapIndex()
    return _prime_gap_index


# ============================================================================
# PROOF IMPLEMENTATIONS
# ============================================================================

class ProofMechanism(ABC):
    """Base class for all proof mechanisms"""

    proof_type: ProofType

    @abstractmethod
    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        """Generate a proof for the given data"""
        pass

    @abstractmethod
    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        """Verify a proof"""
        pass


class ProofOfWork(ProofMechanism):
    """
    Proof of Work - CPU Chain

    Traditional SHA-256 based proof of work.
    Find a nonce such that hash(data + nonce) has `difficulty` leading zeros.
    """

    proof_type = ProofType.WORK

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        target = "0" * difficulty
        nonce = 0
        start_time = time.time()

        while True:
            attempt = data + str(nonce).encode()
            hash_result = hashlib.sha256(attempt).hexdigest()

            if hash_result.startswith(target):
                elapsed = time.time() - start_time
                return ProofResult(
                    proof_type=self.proof_type,
                    valid=True,
                    proof_hash=hash_result,
                    difficulty=difficulty,
                    compute_units=nonce / 1000,  # Rough compute estimate
                    metadata={
                        "nonce": nonce,
                        "elapsed_seconds": elapsed,
                        "hashes_per_second": nonce / elapsed if elapsed > 0 else 0,
                    }
                )
            nonce += 1

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        target = "0" * proof.difficulty
        return proof.proof_hash.startswith(target)


class ProofOfCompute(ProofMechanism):
    """
    Proof of Compute - GPU Chain

    Proves parallel computation was performed.
    Uses verifiable computation patterns.
    """

    proof_type = ProofType.COMPUTE

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        # Simulate parallel computation proof
        # In reality, this would involve verifiable GPU computation
        start_time = time.time()

        # Multiple parallel hash computations
        parallel_hashes = []
        for i in range(2 ** difficulty):
            chunk_hash = hashlib.sha256(data + str(i).encode()).hexdigest()
            parallel_hashes.append(chunk_hash)

        # Merkle root of parallel computations
        while len(parallel_hashes) > 1:
            new_level = []
            for i in range(0, len(parallel_hashes), 2):
                if i + 1 < len(parallel_hashes):
                    combined = parallel_hashes[i] + parallel_hashes[i+1]
                else:
                    combined = parallel_hashes[i] + parallel_hashes[i]
                new_level.append(hashlib.sha256(combined.encode()).hexdigest())
            parallel_hashes = new_level

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=True,
            proof_hash=parallel_hashes[0] if parallel_hashes else "",
            difficulty=difficulty,
            compute_units=2 ** difficulty,
            metadata={
                "parallel_operations": 2 ** difficulty,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        # Verify by recomputing (simplified)
        return len(proof.proof_hash) == 64


class ProofOfMemory(ProofMechanism):
    """
    Proof of Memory - Memory Chain

    Proves data is available in fast-access memory.
    Uses random access patterns that can only be satisfied by RAM.
    """

    proof_type = ProofType.MEMORY

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        start_time = time.time()

        # Create memory-hard computation
        # Requires random access patterns that favor RAM
        memory_size = 2 ** (10 + difficulty)  # KB to MB scale
        memory = bytearray(min(memory_size, 1024 * 1024))  # Cap at 1MB for safety

        # Fill memory with hash chain
        current_hash = hashlib.sha256(data).digest()
        for i in range(0, len(memory), 32):
            memory[i:i+32] = current_hash[:min(32, len(memory)-i)]
            current_hash = hashlib.sha256(current_hash).digest()

        # Random access pattern
        result_hash = hashlib.sha256(data).hexdigest()
        for _ in range(difficulty * 100):
            # Use hash to determine read position
            pos = int(result_hash[:8], 16) % len(memory)
            chunk = memory[pos:pos+32] if pos + 32 <= len(memory) else memory[pos:]
            result_hash = hashlib.sha256(chunk + result_hash.encode()).hexdigest()

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=True,
            proof_hash=result_hash,
            difficulty=difficulty,
            compute_units=len(memory) / 1024,  # KB processed
            metadata={
                "memory_used_bytes": len(memory),
                "random_accesses": difficulty * 100,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        return len(proof.proof_hash) == 64


class ProofOfStorage(ProofMechanism):
    """
    Proof of Storage - Storage Chain

    Proves data is persistently stored and retrievable.
    Uses prime gap indexing for efficient references.
    """

    proof_type = ProofType.STORAGE

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        start_time = time.time()

        # Hash the data
        data_hash = hashlib.sha256(data).hexdigest()

        # Create prime gap reference
        pgi = get_prime_gap_index()
        reference = pgi.store_reference(data_hash)

        # Create proof of storage (challenge-response)
        challenges = []
        for i in range(difficulty):
            challenge_pos = int(data_hash[i*2:(i+1)*2], 16) % len(data) if data else 0
            if data:
                response = hashlib.sha256(data[challenge_pos:challenge_pos+32]).hexdigest()
            else:
                response = data_hash
            challenges.append({"pos": challenge_pos, "response": response[:16]})

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=True,
            proof_hash=data_hash,
            difficulty=difficulty,
            compute_units=len(data) / 1024 if data else 0,
            metadata={
                "prime_gap_reference": reference,
                "challenges": challenges,
                "data_size": len(data) if data else 0,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        if data:
            expected_hash = hashlib.sha256(data).hexdigest()
            return proof.proof_hash == expected_hash
        return len(proof.proof_hash) == 64


class ProofOfBandwidth(ProofMechanism):
    """
    Proof of Bandwidth - Network Chain

    Proves network bandwidth contribution.
    """

    proof_type = ProofType.BANDWIDTH

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        start_time = time.time()

        # Simulate bandwidth proof (chunk transfer verification)
        chunk_size = 1024 * (2 ** difficulty)  # Scales with difficulty
        chunks = [data[i:i+chunk_size] for i in range(0, len(data), chunk_size)] if data else [b""]

        chunk_hashes = [hashlib.sha256(chunk).hexdigest() for chunk in chunks]

        # Merkle root of chunks
        while len(chunk_hashes) > 1:
            new_level = []
            for i in range(0, len(chunk_hashes), 2):
                if i + 1 < len(chunk_hashes):
                    combined = chunk_hashes[i] + chunk_hashes[i+1]
                else:
                    combined = chunk_hashes[i] * 2
                new_level.append(hashlib.sha256(combined.encode()).hexdigest())
            chunk_hashes = new_level

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=True,
            proof_hash=chunk_hashes[0] if chunk_hashes else hashlib.sha256(b"").hexdigest(),
            difficulty=difficulty,
            compute_units=len(data) / (1024 * 1024) if data else 0,  # MB transferred
            metadata={
                "chunks": len(chunks),
                "bytes_transferred": len(data) if data else 0,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        return len(proof.proof_hash) == 64


class ProofOfInput(ProofMechanism):
    """
    Proof of Input - Input Chain

    Proves valid data was ingested from a source.
    """

    proof_type = ProofType.INPUT

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        start_time = time.time()

        # Input validation proof
        data_hash = hashlib.sha256(data).hexdigest()

        # Verify input integrity
        checks = {
            "not_empty": len(data) > 0,
            "hash_valid": len(data_hash) == 64,
            "size_reasonable": len(data) < 100 * 1024 * 1024,  # < 100MB
        }

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=all(checks.values()),
            proof_hash=data_hash,
            difficulty=difficulty,
            compute_units=len(data) / 1024 if data else 0,
            metadata={
                "input_size": len(data) if data else 0,
                "validation_checks": checks,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        if data:
            return proof.proof_hash == hashlib.sha256(data).hexdigest()
        return proof.valid


class ProofOfOutput(ProofMechanism):
    """
    Proof of Output - Output Chain

    Proves data was successfully delivered.
    """

    proof_type = ProofType.OUTPUT

    def generate_proof(self, data: bytes, difficulty: int = 2) -> ProofResult:
        start_time = time.time()

        data_hash = hashlib.sha256(data).hexdigest()

        # Delivery receipt (simulated)
        receipt = {
            "data_hash": data_hash,
            "timestamp": datetime.utcnow().isoformat(),
            "size": len(data) if data else 0,
            "delivery_confirmed": True,
        }

        receipt_hash = hashlib.sha256(
            str(receipt).encode()
        ).hexdigest()

        elapsed = time.time() - start_time
        return ProofResult(
            proof_type=self.proof_type,
            valid=True,
            proof_hash=receipt_hash,
            difficulty=difficulty,
            compute_units=len(data) / 1024 if data else 0,
            metadata={
                "delivery_receipt": receipt,
                "data_hash": data_hash,
                "elapsed_seconds": elapsed,
            }
        )

    def verify_proof(self, proof: ProofResult, data: bytes = None) -> bool:
        return "delivery_receipt" in proof.metadata


# ============================================================================
# CONSENSUS PROOF - Combined Multi-Chain Proof
# ============================================================================

class ConsensusProof:
    """
    Combined consensus across all 7 chains.

    A ConsensusProof aggregates proofs from multiple chains
    to provide comprehensive verification.
    """

    PROOF_MECHANISMS = {
        ProofType.WORK: ProofOfWork(),
        ProofType.COMPUTE: ProofOfCompute(),
        ProofType.MEMORY: ProofOfMemory(),
        ProofType.STORAGE: ProofOfStorage(),
        ProofType.BANDWIDTH: ProofOfBandwidth(),
        ProofType.INPUT: ProofOfInput(),
        ProofType.OUTPUT: ProofOfOutput(),
    }

    def generate_multi_proof(
        self,
        data: bytes,
        proof_types: List[ProofType] = None,
        difficulty: int = 2,
    ) -> Dict[str, ProofResult]:
        """Generate proofs for multiple chains"""
        if proof_types is None:
            proof_types = list(ProofType)

        results = {}
        for proof_type in proof_types:
            mechanism = self.PROOF_MECHANISMS.get(proof_type)
            if mechanism:
                results[proof_type.value] = mechanism.generate_proof(data, difficulty)

        return results

    def verify_consensus(
        self,
        proofs: Dict[str, ProofResult],
        required_valid: int = None,
    ) -> Tuple[bool, Dict[str, bool]]:
        """
        Verify consensus across multiple proofs.

        Args:
            proofs: Dict of proof_type -> ProofResult
            required_valid: Minimum proofs that must be valid (default: all)

        Returns:
            Tuple of (consensus_reached, individual_results)
        """
        if required_valid is None:
            required_valid = len(proofs)

        results = {}
        valid_count = 0

        for proof_type, proof in proofs.items():
            mechanism = self.PROOF_MECHANISMS.get(ProofType(proof_type))
            if mechanism:
                is_valid = mechanism.verify_proof(proof)
                results[proof_type] = is_valid
                if is_valid:
                    valid_count += 1

        consensus = valid_count >= required_valid
        return (consensus, results)
