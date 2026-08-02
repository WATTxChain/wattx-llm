#!/usr/bin/env python3
"""
IPFS Bridge - Connect X25X Chains to IPFS
═══════════════════════════════════════════════════════════════════════════════

Routes data to appropriate chains based on operation type:

  STORAGE  -> Store files, pin content, archive data
  MEMORY   -> Cache hot content, retrieve frequently accessed
  NETWORK  -> Peer connections, DHT operations, pubsub
  INPUT    -> Ingest new content, import files
  OUTPUT   -> Deliver content, export, stream
  CPU      -> Content addressing, DAG operations
  GPU      -> Large file chunking, parallel hashing

Each operation:
1. Performs IPFS action (add, cat, pin, etc.)
2. Generates X25X proof for the operation
3. Records proof on appropriate blockchain
4. Returns CID with on-chain verification

Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9
In Memory of GHOST - April 7, 2025
"""

import asyncio
import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import struct

# Genesis imports
from genesis.chains.multi_chain import (
    MultiChainManager,
    ChainType,
    BlockData,
    GENESIS_HASH,
)
from genesis.chains.x25x_proof import (
    X25XProofEngine,
    X25XHasher,
    X25X_VERSION,
)


class IPFSOperation(Enum):
    """IPFS operations mapped to chain types"""
    # STORAGE chain operations
    ADD = "add"
    PIN = "pin"
    UNPIN = "unpin"
    ARCHIVE = "archive"

    # MEMORY chain operations
    CAT = "cat"
    GET = "get"
    CACHE = "cache"

    # NETWORK chain operations
    CONNECT = "connect"
    PEERS = "peers"
    PUBSUB = "pubsub"
    DHT = "dht"

    # INPUT chain operations
    IMPORT = "import"
    INGEST = "ingest"

    # OUTPUT chain operations
    EXPORT = "export"
    STREAM = "stream"
    DELIVER = "deliver"

    # CPU chain operations
    DAG = "dag"
    BLOCK = "block"
    CID = "cid"

    # GPU chain operations
    CHUNK = "chunk"
    HASH_PARALLEL = "hash_parallel"


# Map operations to chain types
OPERATION_CHAIN_MAP: Dict[IPFSOperation, ChainType] = {
    # Storage operations
    IPFSOperation.ADD: ChainType.STORAGE,
    IPFSOperation.PIN: ChainType.STORAGE,
    IPFSOperation.UNPIN: ChainType.STORAGE,
    IPFSOperation.ARCHIVE: ChainType.STORAGE,

    # Memory operations
    IPFSOperation.CAT: ChainType.MEMORY,
    IPFSOperation.GET: ChainType.MEMORY,
    IPFSOperation.CACHE: ChainType.MEMORY,

    # Network operations
    IPFSOperation.CONNECT: ChainType.NETWORK,
    IPFSOperation.PEERS: ChainType.NETWORK,
    IPFSOperation.PUBSUB: ChainType.NETWORK,
    IPFSOperation.DHT: ChainType.NETWORK,

    # Input operations
    IPFSOperation.IMPORT: ChainType.INPUT,
    IPFSOperation.INGEST: ChainType.INPUT,

    # Output operations
    IPFSOperation.EXPORT: ChainType.OUTPUT,
    IPFSOperation.STREAM: ChainType.OUTPUT,
    IPFSOperation.DELIVER: ChainType.OUTPUT,

    # CPU operations
    IPFSOperation.DAG: ChainType.CPU,
    IPFSOperation.BLOCK: ChainType.CPU,
    IPFSOperation.CID: ChainType.CPU,

    # GPU operations
    IPFSOperation.CHUNK: ChainType.GPU,
    IPFSOperation.HASH_PARALLEL: ChainType.GPU,
}


@dataclass
class IPFSResult:
    """Result of an IPFS operation with blockchain proof"""
    success: bool
    operation: str
    cid: Optional[str] = None
    data: Optional[bytes] = None
    size: int = 0

    # Blockchain proof
    chain_type: Optional[str] = None
    block_index: Optional[int] = None
    block_hash: Optional[str] = None
    x25x_proof: Optional[Dict[str, Any]] = None

    # Timing
    ipfs_time: float = 0.0
    mining_time: float = 0.0
    total_time: float = 0.0

    # Error info
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "operation": self.operation,
            "cid": self.cid,
            "size": self.size,
            "chain_type": self.chain_type,
            "block_index": self.block_index,
            "block_hash": self.block_hash,
            "x25x_proof": self.x25x_proof,
            "ipfs_time": self.ipfs_time,
            "mining_time": self.mining_time,
            "total_time": self.total_time,
            "error": self.error,
        }


class IPFSBridge:
    """
    Bridge between X25X Genesis Chains and IPFS

    Routes operations to appropriate chains and records proofs on-chain.
    """

    def __init__(
        self,
        genesis_home: str = None,
        ipfs_api: str = "/ip4/127.0.0.1/tcp/5001",
        auto_mine: bool = True,
        difficulty: int = 1,
    ):
        """
        Initialize IPFS Bridge.

        Args:
            genesis_home: Path to genesis data directory
            ipfs_api: IPFS API multiaddr
            auto_mine: Automatically mine proofs to chain
            difficulty: X25X mining difficulty
        """
        self.genesis_home = genesis_home
        self.ipfs_api = ipfs_api
        self.auto_mine = auto_mine
        self.difficulty = difficulty

        # Initialize chain manager
        self.chain_manager = MultiChainManager(genesis_home=genesis_home)

        # X25X engines for each chain
        self.engines: Dict[ChainType, X25XProofEngine] = {
            chain_type: X25XProofEngine(chain_type.value)
            for chain_type in ChainType
        }

        # Check IPFS availability
        self.ipfs_available = self._check_ipfs()

    def _check_ipfs(self) -> bool:
        """Check if IPFS daemon is running"""
        try:
            result = subprocess.run(
                ["ipfs", "id"],
                capture_output=True,
                timeout=5,
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False

    def _run_ipfs(self, *args, input_data: bytes = None, timeout: int = 30) -> Tuple[bool, bytes, str]:
        """
        Run an IPFS command.

        Returns:
            (success, stdout, stderr)
        """
        try:
            result = subprocess.run(
                ["ipfs"] + list(args),
                input=input_data,
                capture_output=True,
                timeout=timeout,
            )
            return (
                result.returncode == 0,
                result.stdout,
                result.stderr.decode('utf-8', errors='replace'),
            )
        except subprocess.TimeoutExpired:
            return False, b"", "Command timed out"
        except FileNotFoundError:
            return False, b"", "IPFS not found"

    def _get_chain_for_operation(self, operation: IPFSOperation) -> ChainType:
        """Get the appropriate chain for an operation"""
        return OPERATION_CHAIN_MAP.get(operation, ChainType.STORAGE)

    def _mine_proof(
        self,
        chain_type: ChainType,
        operation: IPFSOperation,
        cid: str,
        data_hash: str,
        size: int,
        metadata: Dict[str, Any] = None,
    ) -> Tuple[int, str, Dict[str, Any]]:
        """
        Mine an X25X proof to the appropriate chain.

        Returns:
            (block_index, block_hash, x25x_proof)
        """
        chain = self.chain_manager.get_chain(chain_type)

        block_data = BlockData(
            action=f"ipfs_{operation.value}",
            payload={
                "cid": cid,
                "data_hash": data_hash,
                "size": size,
                "operation": operation.value,
                "chain_type": chain_type.value,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "x25x_version": X25X_VERSION,
                "genesis_hash": GENESIS_HASH,
                **(metadata or {}),
            },
            size_bytes=size,
            encrypted=False,
        )

        block = chain.mine_block(block_data, difficulty=self.difficulty, use_x25x=True)

        return block.index, block.hash, block.data.x25x_proof

    # ═══════════════════════════════════════════════════════════════════════
    # STORAGE CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def add(self, data: Union[bytes, str, Path], pin: bool = True) -> IPFSResult:
        """
        Add content to IPFS and record on STORAGE chain.

        Args:
            data: Content to add (bytes, string, or file path)
            pin: Whether to pin the content

        Returns:
            IPFSResult with CID and blockchain proof
        """
        start_time = time.time()
        operation = IPFSOperation.ADD

        # Handle different input types
        if isinstance(data, Path) or (isinstance(data, str) and os.path.exists(data)):
            # File path
            path = Path(data)
            success, stdout, stderr = self._run_ipfs("add", "-q", str(path))
            content_for_hash = path.read_bytes()
        elif isinstance(data, str):
            # String content
            content_for_hash = data.encode('utf-8')
            success, stdout, stderr = self._run_ipfs("add", "-q", input_data=content_for_hash)
        else:
            # Bytes
            content_for_hash = data
            success, stdout, stderr = self._run_ipfs("add", "-q", input_data=data)

        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                error=stderr or "IPFS add failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        cid = stdout.decode('utf-8').strip()
        size = len(content_for_hash)
        data_hash = hashlib.sha256(content_for_hash).hexdigest()

        # Mine proof to STORAGE chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.STORAGE,
                operation=operation,
                cid=cid,
                data_hash=data_hash,
                size=size,
                metadata={"pinned": pin},
            )

        mining_time = time.time() - mining_start

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=cid,
            size=size,
            chain_type=ChainType.STORAGE.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=mining_time,
            total_time=time.time() - start_time,
        )

    def pin(self, cid: str) -> IPFSResult:
        """Pin content on IPFS and record on STORAGE chain"""
        start_time = time.time()
        operation = IPFSOperation.PIN

        success, stdout, stderr = self._run_ipfs("pin", "add", cid)
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                cid=cid,
                error=stderr or "IPFS pin failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        # Mine proof
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.STORAGE,
                operation=operation,
                cid=cid,
                data_hash=cid,  # Use CID as data hash for pin operations
                size=0,
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=cid,
            chain_type=ChainType.STORAGE.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # MEMORY CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def cat(self, cid: str) -> IPFSResult:
        """
        Retrieve content from IPFS and record access on MEMORY chain.
        """
        start_time = time.time()
        operation = IPFSOperation.CAT

        success, stdout, stderr = self._run_ipfs("cat", cid)
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                cid=cid,
                error=stderr or "IPFS cat failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        data = stdout
        size = len(data)
        data_hash = hashlib.sha256(data).hexdigest()

        # Mine proof to MEMORY chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.MEMORY,
                operation=operation,
                cid=cid,
                data_hash=data_hash,
                size=size,
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=cid,
            data=data,
            size=size,
            chain_type=ChainType.MEMORY.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # NETWORK CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def peers(self) -> IPFSResult:
        """Get connected peers and record on NETWORK chain"""
        start_time = time.time()
        operation = IPFSOperation.PEERS

        success, stdout, stderr = self._run_ipfs("swarm", "peers")
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                error=stderr or "IPFS peers failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        peers_list = stdout.decode('utf-8').strip().split('\n')
        peer_count = len([p for p in peers_list if p])

        # Mine proof to NETWORK chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.NETWORK,
                operation=operation,
                cid="swarm_peers",
                data_hash=hashlib.sha256(stdout).hexdigest(),
                size=peer_count,
                metadata={"peer_count": peer_count},
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            data=stdout,
            size=peer_count,
            chain_type=ChainType.NETWORK.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # INPUT CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def ingest(self, source: str, recursive: bool = False) -> IPFSResult:
        """
        Ingest content from a source (file/directory) to IPFS.
        Records on INPUT chain.
        """
        start_time = time.time()
        operation = IPFSOperation.INGEST

        args = ["add", "-q"]
        if recursive:
            args.append("-r")
        args.append(source)

        success, stdout, stderr = self._run_ipfs(*args, timeout=300)
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                error=stderr or "IPFS ingest failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        # Get the root CID (last line for recursive adds)
        cids = stdout.decode('utf-8').strip().split('\n')
        root_cid = cids[-1] if cids else None

        # Calculate total size
        total_size = 0
        if os.path.isfile(source):
            total_size = os.path.getsize(source)
        elif os.path.isdir(source):
            for root, dirs, files in os.walk(source):
                for f in files:
                    total_size += os.path.getsize(os.path.join(root, f))

        # Mine proof to INPUT chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine and root_cid:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.INPUT,
                operation=operation,
                cid=root_cid,
                data_hash=hashlib.sha256(stdout).hexdigest(),
                size=total_size,
                metadata={
                    "source": source,
                    "recursive": recursive,
                    "file_count": len(cids),
                },
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=root_cid,
            size=total_size,
            chain_type=ChainType.INPUT.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # OUTPUT CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def export(self, cid: str, output_path: str) -> IPFSResult:
        """
        Export content from IPFS to local filesystem.
        Records on OUTPUT chain.
        """
        start_time = time.time()
        operation = IPFSOperation.EXPORT

        success, stdout, stderr = self._run_ipfs("get", "-o", output_path, cid, timeout=300)
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                cid=cid,
                error=stderr or "IPFS export failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        # Get exported size
        export_size = 0
        if os.path.exists(output_path):
            if os.path.isfile(output_path):
                export_size = os.path.getsize(output_path)
            else:
                for root, dirs, files in os.walk(output_path):
                    for f in files:
                        export_size += os.path.getsize(os.path.join(root, f))

        # Mine proof to OUTPUT chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.OUTPUT,
                operation=operation,
                cid=cid,
                data_hash=cid,
                size=export_size,
                metadata={"output_path": output_path},
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=cid,
            size=export_size,
            chain_type=ChainType.OUTPUT.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # CPU CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def dag_put(self, data: Dict[str, Any]) -> IPFSResult:
        """
        Put a DAG node to IPFS.
        Records on CPU chain (content addressing).
        """
        start_time = time.time()
        operation = IPFSOperation.DAG

        json_data = json.dumps(data).encode('utf-8')
        success, stdout, stderr = self._run_ipfs("dag", "put", input_data=json_data)
        ipfs_time = time.time() - start_time

        if not success:
            return IPFSResult(
                success=False,
                operation=operation.value,
                error=stderr or "IPFS dag put failed",
                ipfs_time=ipfs_time,
                total_time=time.time() - start_time,
            )

        cid = stdout.decode('utf-8').strip()
        data_hash = hashlib.sha256(json_data).hexdigest()

        # Mine proof to CPU chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.CPU,
                operation=operation,
                cid=cid,
                data_hash=data_hash,
                size=len(json_data),
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=cid,
            size=len(json_data),
            chain_type=ChainType.CPU.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # GPU CHAIN OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def hash_content(self, data: bytes) -> IPFSResult:
        """
        Hash content using X25X parallel algorithms (without adding to IPFS).
        Records on GPU chain.
        """
        start_time = time.time()
        operation = IPFSOperation.HASH_PARALLEL

        # Use GPU chain's parallel X25X hashing
        engine = self.engines[ChainType.GPU]
        x25x_hash, algo_chain = engine.compute_chain_hash(data)

        ipfs_time = time.time() - start_time

        # Also compute IPFS-style CID (without actually adding)
        # This is the multihash that IPFS would use
        sha256_hash = hashlib.sha256(data).hexdigest()

        # Mine proof to GPU chain
        mining_start = time.time()
        block_index, block_hash, x25x_proof = None, None, None

        if self.auto_mine:
            block_index, block_hash, x25x_proof = self._mine_proof(
                chain_type=ChainType.GPU,
                operation=operation,
                cid=f"x25x:{x25x_hash.hex()}",
                data_hash=sha256_hash,
                size=len(data),
                metadata={
                    "x25x_hash": x25x_hash.hex(),
                    "algorithm_chain": algo_chain,
                },
            )

        return IPFSResult(
            success=True,
            operation=operation.value,
            cid=f"x25x:{x25x_hash.hex()[:32]}",
            size=len(data),
            chain_type=ChainType.GPU.value,
            block_index=block_index,
            block_hash=block_hash,
            x25x_proof=x25x_proof,
            ipfs_time=ipfs_time,
            mining_time=time.time() - mining_start,
            total_time=time.time() - start_time,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # UTILITY METHODS
    # ═══════════════════════════════════════════════════════════════════════

    def get_chain_stats(self) -> Dict[str, Any]:
        """Get statistics for all chains"""
        stats = self.chain_manager.get_stats()

        # Add IPFS status
        stats["ipfs_available"] = self.ipfs_available
        stats["x25x_version"] = X25X_VERSION

        return stats

    def verify_cid(self, cid: str) -> Dict[str, Any]:
        """
        Verify a CID exists on-chain.
        Searches all chains for records of this CID.
        """
        results = {
            "cid": cid,
            "found": False,
            "chains": [],
        }

        for chain_type in ChainType:
            chain = self.chain_manager.get_chain(chain_type)

            # Search recent blocks for this CID
            blocks = chain.get_recent_blocks(100)
            for block in blocks:
                if block.data and block.data.payload:
                    if block.data.payload.get("cid") == cid:
                        results["found"] = True
                        results["chains"].append({
                            "chain": chain_type.value,
                            "block_index": block.index,
                            "block_hash": block.hash,
                            "operation": block.data.action,
                            "timestamp": block.timestamp,
                            "x25x_proof": block.data.x25x_proof,
                        })

        return results


# ═══════════════════════════════════════════════════════════════════════════════
# CLI INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """CLI for IPFS Bridge"""
    import argparse

    parser = argparse.ArgumentParser(
        description="X25X Genesis IPFS Bridge",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  ipfs_bridge.py add "Hello, X25X!"          # Add content to IPFS + STORAGE chain
  ipfs_bridge.py cat QmXXX                   # Retrieve content + MEMORY chain
  ipfs_bridge.py ingest ./myfile.txt         # Ingest file + INPUT chain
  ipfs_bridge.py hash "data to hash"         # X25X parallel hash + GPU chain
  ipfs_bridge.py stats                       # Show chain statistics
  ipfs_bridge.py verify QmXXX                # Verify CID on-chain
        """,
    )

    parser.add_argument("command", choices=[
        "add", "cat", "pin", "ingest", "export", "hash", "dag", "peers", "stats", "verify"
    ])
    parser.add_argument("args", nargs="*", help="Command arguments")
    parser.add_argument("--no-mine", action="store_true", help="Don't mine to chain")
    parser.add_argument("--difficulty", type=int, default=1, help="Mining difficulty")

    args = parser.parse_args()

    bridge = IPFSBridge(auto_mine=not args.no_mine, difficulty=args.difficulty)

    print(f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                     X25X Genesis IPFS Bridge                              ║
╚═══════════════════════════════════════════════════════════════════════════╝
IPFS Available: {bridge.ipfs_available}
X25X Version: {X25X_VERSION}
""")

    if args.command == "add" and args.args:
        result = bridge.add(args.args[0])
    elif args.command == "cat" and args.args:
        result = bridge.cat(args.args[0])
    elif args.command == "pin" and args.args:
        result = bridge.pin(args.args[0])
    elif args.command == "ingest" and args.args:
        result = bridge.ingest(args.args[0])
    elif args.command == "export" and len(args.args) >= 2:
        result = bridge.export(args.args[0], args.args[1])
    elif args.command == "hash" and args.args:
        data = args.args[0].encode('utf-8')
        result = bridge.hash_content(data)
    elif args.command == "dag" and args.args:
        data = json.loads(args.args[0])
        result = bridge.dag_put(data)
    elif args.command == "peers":
        result = bridge.peers()
    elif args.command == "stats":
        stats = bridge.get_chain_stats()
        print(json.dumps(stats, indent=2))
        return
    elif args.command == "verify" and args.args:
        result = bridge.verify_cid(args.args[0])
        print(json.dumps(result, indent=2))
        return
    else:
        parser.print_help()
        return

    # Print result
    print(f"Operation: {result.operation}")
    print(f"Success: {result.success}")
    if result.cid:
        print(f"CID: {result.cid}")
    if result.size:
        print(f"Size: {result.size} bytes")
    if result.chain_type:
        print(f"Chain: {result.chain_type.upper()}")
    if result.block_index is not None:
        print(f"Block: #{result.block_index}")
        print(f"Hash: {result.block_hash[:40]}...")
    if result.x25x_proof:
        print(f"X25X: {' -> '.join(result.x25x_proof.get('algorithm_chain', []))}")
    if result.error:
        print(f"Error: {result.error}")
    print(f"Time: {result.total_time:.3f}s (IPFS: {result.ipfs_time:.3f}s, Mining: {result.mining_time:.3f}s)")


if __name__ == "__main__":
    main()
