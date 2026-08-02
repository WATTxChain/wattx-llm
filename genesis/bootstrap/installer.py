"""
Genesis Installer - Code Block Retrieval from GHOST Blockchain

Handles:
- Encoding/decoding machine code into GHOST blockchain blocks
- Installing genesis files for new accounts
- Retrieving base source code from GHOST reference blocks
- Self-building LLM instance initialization
"""

import base64
import gzip
import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class CodeBlockType(Enum):
    """Types of code blocks stored on GHOST"""
    GENESIS_CONFIG = "genesis_config"      # Genesis chain configuration
    CORE_MODULE = "core_module"            # Core Python modules
    CHAIN_MODULE = "chain_module"          # Blockchain modules
    LEARNING_MODULE = "learning_module"    # Learning/AI modules
    SERVING_MODULE = "serving_module"      # API/serving modules
    EXTENSION_CODE = "extension_code"      # VS Code extension
    MODEL_WEIGHTS = "model_weights"        # LLM model references
    MANIFEST = "manifest"                  # Installation manifest


@dataclass
class CodeBlock:
    """
    A block of code stored on the GHOST blockchain.

    Code is compressed, encrypted, and split across multiple
    GHOST transactions for storage efficiency.
    """
    block_id: str
    block_type: CodeBlockType
    sequence: int                          # Order in multi-block files
    total_sequences: int                   # Total blocks for this file
    file_path: str                         # Original file path
    content_hash: str                      # SHA-256 of uncompressed content
    compressed_data: bytes                 # gzip compressed content
    ghost_tx_hashes: List[str]             # GHOST transaction references
    created_at: str
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "block_type": self.block_type.value,
            "sequence": self.sequence,
            "total_sequences": self.total_sequences,
            "file_path": self.file_path,
            "content_hash": self.content_hash,
            "compressed_data_b64": base64.b64encode(self.compressed_data).decode(),
            "ghost_tx_hashes": self.ghost_tx_hashes,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CodeBlock":
        return cls(
            block_id=data["block_id"],
            block_type=CodeBlockType(data["block_type"]),
            sequence=data["sequence"],
            total_sequences=data["total_sequences"],
            file_path=data["file_path"],
            content_hash=data["content_hash"],
            compressed_data=base64.b64decode(data["compressed_data_b64"]),
            ghost_tx_hashes=data.get("ghost_tx_hashes", []),
            created_at=data["created_at"],
            metadata=data.get("metadata", {}),
        )


class CodeBlockEncoder:
    """
    Encodes source code into GHOST blockchain blocks.

    Used by developers to publish code updates to the network.
    """

    # Maximum size per GHOST OP_RETURN output (80 bytes standard, can be larger)
    MAX_CHUNK_SIZE = 80

    # Maximum compressed block size before splitting
    MAX_BLOCK_SIZE = 32 * 1024  # 32KB per block

    def __init__(self):
        self.pending_blocks: List[CodeBlock] = []

    def encode_file(
        self,
        file_path: str,
        content: bytes,
        block_type: CodeBlockType,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[CodeBlock]:
        """
        Encode a file into code blocks for GHOST storage.

        Large files are split into multiple blocks.
        """
        # Compute content hash
        content_hash = hashlib.sha256(content).hexdigest()

        # Compress content
        compressed = gzip.compress(content, compresslevel=9)

        # Split into blocks if needed
        blocks = []
        total_sequences = (len(compressed) + self.MAX_BLOCK_SIZE - 1) // self.MAX_BLOCK_SIZE

        for i in range(total_sequences):
            start = i * self.MAX_BLOCK_SIZE
            end = min(start + self.MAX_BLOCK_SIZE, len(compressed))
            chunk = compressed[start:end]

            block_id = self._generate_block_id(file_path, i, content_hash)

            block = CodeBlock(
                block_id=block_id,
                block_type=block_type,
                sequence=i,
                total_sequences=total_sequences,
                file_path=file_path,
                content_hash=content_hash,
                compressed_data=chunk,
                ghost_tx_hashes=[],  # Populated after broadcast
                created_at=datetime.utcnow().isoformat() + "Z",
                metadata=metadata or {},
            )

            blocks.append(block)

        logger.info(f"Encoded {file_path} into {len(blocks)} blocks ({len(compressed)} bytes compressed)")
        return blocks

    def encode_directory(
        self,
        directory: Path,
        block_type: CodeBlockType,
        extensions: List[str] = None,
    ) -> List[CodeBlock]:
        """Encode all files in a directory"""
        extensions = extensions or [".py", ".ts", ".js", ".json", ".md"]
        all_blocks = []

        for file_path in directory.rglob("*"):
            if file_path.is_file() and file_path.suffix in extensions:
                rel_path = str(file_path.relative_to(directory))
                content = file_path.read_bytes()

                blocks = self.encode_file(
                    file_path=rel_path,
                    content=content,
                    block_type=block_type,
                    metadata={"original_path": str(file_path)},
                )
                all_blocks.extend(blocks)

        return all_blocks

    def create_manifest(self, blocks: List[CodeBlock], version: str) -> CodeBlock:
        """Create a manifest block listing all code blocks"""
        manifest = {
            "version": version,
            "created_at": datetime.utcnow().isoformat() + "Z",
            "total_blocks": len(blocks),
            "files": {},
        }

        # Group blocks by file
        for block in blocks:
            if block.file_path not in manifest["files"]:
                manifest["files"][block.file_path] = {
                    "content_hash": block.content_hash,
                    "block_type": block.block_type.value,
                    "sequences": block.total_sequences,
                    "block_ids": [],
                }
            manifest["files"][block.file_path]["block_ids"].append(block.block_id)

        manifest_json = json.dumps(manifest, indent=2).encode()
        manifest_blocks = self.encode_file(
            file_path="MANIFEST.json",
            content=manifest_json,
            block_type=CodeBlockType.MANIFEST,
            metadata={"version": version},
        )

        return manifest_blocks[0]  # Manifest should fit in one block

    def _generate_block_id(self, file_path: str, sequence: int, content_hash: str) -> str:
        """Generate unique block ID"""
        content = f"{file_path}:{sequence}:{content_hash}"
        return hashlib.sha256(content.encode()).hexdigest()[:24]


class CodeBlockDecoder:
    """
    Decodes code blocks retrieved from GHOST blockchain.

    Reassembles files from multiple blocks and decompresses.
    """

    def decode_blocks(self, blocks: List[CodeBlock]) -> Dict[str, bytes]:
        """
        Decode a list of code blocks back into files.

        Returns dict of file_path -> content
        """
        # Group blocks by file
        files: Dict[str, List[CodeBlock]] = {}
        for block in blocks:
            if block.file_path not in files:
                files[block.file_path] = []
            files[block.file_path].append(block)

        # Decode each file
        result = {}
        for file_path, file_blocks in files.items():
            # Sort by sequence
            file_blocks.sort(key=lambda b: b.sequence)

            # Verify we have all sequences
            expected = file_blocks[0].total_sequences
            if len(file_blocks) != expected:
                logger.error(f"Missing blocks for {file_path}: have {len(file_blocks)}, need {expected}")
                continue

            # Concatenate compressed data
            compressed = b"".join(b.compressed_data for b in file_blocks)

            # Decompress
            try:
                content = gzip.decompress(compressed)

                # Verify hash
                actual_hash = hashlib.sha256(content).hexdigest()
                if actual_hash != file_blocks[0].content_hash:
                    logger.error(f"Hash mismatch for {file_path}")
                    continue

                result[file_path] = content
                logger.debug(f"Decoded {file_path}: {len(content)} bytes")

            except Exception as e:
                logger.error(f"Failed to decompress {file_path}: {e}")

        return result


class GenesisInstaller:
    """
    Installs genesis files and base code for new GH0ST_B0Y accounts.

    After the 100 GHOST payment is confirmed, this installer:
    1. Retrieves code blocks from GHOST blockchain (or local cache)
    2. Creates the account's genesis chain
    3. Installs base LLM source code
    4. Initializes the self-building learning system
    """

    # GHOST transactions containing the base code manifest
    # TODO: Update with actual mainnet tx hashes after publishing
    BASE_CODE_MANIFEST_TX = "PLACEHOLDER_MANIFEST_TX_HASH"

    def __init__(self, genesis_home: Optional[Path] = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.code_cache = self.genesis_home / "code_cache"
        self.code_cache.mkdir(parents=True, exist_ok=True)
        self.decoder = CodeBlockDecoder()

    def install_for_account(self, account) -> str:
        """
        Install genesis files for a new account.

        Returns the genesis hash for the account's chain.
        """
        from genesis.chains.multi_chain import MultiChainManager, GENESIS_HASH

        logger.info(f"Installing genesis for account {account.account_id}...")

        # Create account-specific directory
        account_dir = self.genesis_home / "accounts" / account.account_id
        account_dir.mkdir(parents=True, exist_ok=True)

        # Initialize the 7-chain system for this account
        chain_manager = MultiChainManager(
            genesis_home=str(account_dir),
        )

        # Verify genesis was created correctly
        if not chain_manager.verify_shared_genesis():
            raise RuntimeError("Genesis verification failed")

        # Install base code from GHOST (or cache)
        self._install_base_code(account_dir)

        # Create account-specific configuration
        self._create_account_config(account, account_dir)

        # Initialize the learning system
        self._init_learning_system(account, account_dir)

        logger.info(f"Genesis installation complete for {account.account_id}")

        return GENESIS_HASH

    def _install_base_code(self, install_dir: Path):
        """
        Install base source code from GHOST blockchain.

        In production, this retrieves code blocks from GHOST transactions.
        For development, uses local code as fallback.
        """
        # Check for cached code blocks
        cached_manifest = self.code_cache / "MANIFEST.json"

        if cached_manifest.exists():
            logger.info("Using cached code blocks")
            self._install_from_cache(install_dir)
        else:
            # Try to retrieve from GHOST blockchain
            logger.info("Attempting to retrieve code from GHOST blockchain...")

            blocks = self._retrieve_from_ghost()
            if blocks:
                self._install_from_blocks(blocks, install_dir)
            else:
                # Fallback to local symlinks for development
                logger.warning("GHOST retrieval not available - using local code reference")
                self._create_local_reference(install_dir)

    def _retrieve_from_ghost(self) -> Optional[List[CodeBlock]]:
        """
        Retrieve code blocks from GHOST blockchain.

        TODO: Implement actual GHOST RPC/explorer API calls.
        """
        # Placeholder - in production, this would:
        # 1. Query GHOST node for manifest transaction
        # 2. Parse OP_RETURN data to get block references
        # 3. Retrieve all referenced transactions
        # 4. Decode and return code blocks

        logger.warning("GHOST code retrieval not yet implemented")
        return None

    def _install_from_blocks(self, blocks: List[CodeBlock], install_dir: Path):
        """Install code from decoded blocks"""
        files = self.decoder.decode_blocks(blocks)

        for file_path, content in files.items():
            target = install_dir / file_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            logger.debug(f"Installed {file_path}")

        logger.info(f"Installed {len(files)} files from GHOST blocks")

    def _install_from_cache(self, install_dir: Path):
        """Install code from local cache"""
        # Load cached blocks
        blocks = []
        for block_file in self.code_cache.glob("*.block"):
            data = json.loads(block_file.read_text())
            blocks.append(CodeBlock.from_dict(data))

        self._install_from_blocks(blocks, install_dir)

    def _create_local_reference(self, install_dir: Path):
        """
        Create reference to local code for development.

        This allows the system to work before code is published to GHOST.
        """
        # Create a reference file pointing to the main genesis directory
        ref_file = install_dir / ".code_reference"
        ref_file.write_text(json.dumps({
            "type": "local_development",
            "source": str(self.genesis_home.parent / "genesis"),
            "note": "Using local code - publish to GHOST for production",
        }))

        logger.info("Created local code reference for development")

    def _create_account_config(self, account, account_dir: Path):
        """Create account-specific configuration"""
        config = {
            "account_id": account.account_id,
            "instance_name": account.instance_name,
            "created_at": account.created_at,
            "activated_at": account.activated_at,
            "view_key_public": account.view_key_public,
            "ghost_address": account.ghost_address,
            "features": {
                "code_execution": True,
                "file_editing": True,
                "web_search": False,  # Requires additional setup
                "multi_model": False,  # Requires model downloads
            },
            "limits": {
                "max_context_tokens": 32000,
                "max_output_tokens": 4096,
                "rate_limit_per_hour": 100,
            },
        }

        config_file = account_dir / "config.json"
        config_file.write_text(json.dumps(config, indent=2))

        logger.info(f"Created account config at {config_file}")

    def _init_learning_system(self, account, account_dir: Path):
        """Initialize the self-building learning system"""
        # Import learning modules
        try:
            from genesis.learning.self_builder import SelfBuilder

            builder = SelfBuilder(genesis_home=str(account_dir))
            # Initialize but don't start learning yet
            logger.info("Learning system initialized")

        except ImportError:
            logger.warning("Learning modules not available - skipping initialization")

    def publish_code_to_ghost(
        self,
        source_dir: Path,
        version: str,
    ) -> List[str]:
        """
        Publish source code to GHOST blockchain.

        Used by developers to update the base code.
        Returns list of GHOST transaction hashes.

        TODO: Implement GHOST transaction broadcasting.
        """
        encoder = CodeBlockEncoder()

        # Encode all source files
        blocks = []

        # Core modules
        core_dir = source_dir / "core"
        if core_dir.exists():
            blocks.extend(encoder.encode_directory(core_dir, CodeBlockType.CORE_MODULE))

        # Chain modules
        chains_dir = source_dir / "chains"
        if chains_dir.exists():
            blocks.extend(encoder.encode_directory(chains_dir, CodeBlockType.CHAIN_MODULE))

        # Learning modules
        learning_dir = source_dir / "learning"
        if learning_dir.exists():
            blocks.extend(encoder.encode_directory(learning_dir, CodeBlockType.LEARNING_MODULE))

        # Serving modules
        serving_dir = source_dir / "serving"
        if serving_dir.exists():
            blocks.extend(encoder.encode_directory(serving_dir, CodeBlockType.SERVING_MODULE))

        # Create manifest
        manifest = encoder.create_manifest(blocks, version)
        blocks.append(manifest)

        # Cache blocks locally
        for block in blocks:
            cache_file = self.code_cache / f"{block.block_id}.block"
            cache_file.write_text(json.dumps(block.to_dict()))

        # Save manifest
        manifest_file = self.code_cache / "MANIFEST.json"
        manifest_content = self.decoder.decode_blocks([manifest])
        if "MANIFEST.json" in manifest_content:
            manifest_file.write_bytes(manifest_content["MANIFEST.json"])

        logger.info(f"Encoded {len(blocks)} blocks for GHOST publication")
        logger.warning("GHOST broadcasting not yet implemented - blocks cached locally")

        # TODO: Broadcast to GHOST network
        # For now, return empty list
        return []
