# GENESIS SINGLE NODE BOOTSTRAP
## Copy-Paste Commands to Start Building

---

# PREREQUISITES CHECK

Run these first to check your system:

```bash
# Check CPU
echo "=== CPU ===" && lscpu | grep -E "Model name|CPU\(s\)|Thread|Core"

# Check GPU
echo "=== GPU ===" && (nvidia-smi 2>/dev/null || lspci | grep -i vga)

# Check RAM
echo "=== RAM ===" && free -h

# Check Storage
echo "=== STORAGE ===" && df -h | grep -E "^/dev"

# Check Network
echo "=== NETWORK ===" && ip addr | grep -E "inet " | grep -v 127.0.0.1
```

---

# STEP 1: CREATE DIRECTORY STRUCTURE

```bash
# Create GENESIS home directory
export GENESIS_HOME="$HOME/.genesis"
mkdir -p $GENESIS_HOME

# Create all subdirectories
mkdir -p $GENESIS_HOME/{config,data,models,library,chains,keys,logs,temp}
mkdir -p $GENESIS_HOME/library/{instructions,code,knowledge,embeddings}
mkdir -p $GENESIS_HOME/chains/{storage,compute,bandwidth,governance}
mkdir -p $GENESIS_HOME/data/{encrypted,cache,raids}
mkdir -p $GENESIS_HOME/models/{base,finetuned,quantized}

# Set permissions
chmod 700 $GENESIS_HOME/keys
chmod 755 $GENESIS_HOME

# Verify
tree $GENESIS_HOME 2>/dev/null || ls -la $GENESIS_HOME

echo "GENESIS_HOME created at: $GENESIS_HOME"
```

---

# STEP 2: INSTALL DEPENDENCIES

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install base dependencies
sudo apt install -y \
    build-essential \
    git \
    curl \
    wget \
    jq \
    tmux \
    htop \
    nvtop \
    python3 \
    python3-pip \
    python3-venv \
    nodejs \
    npm \
    golang-go \
    rustc \
    cargo \
    cmake \
    libssl-dev \
    pkg-config \
    cryptsetup \
    mdadm \
    lvm2 \
    sqlite3 \
    redis-server \
    docker.io \
    docker-compose

# Install Python ML dependencies
pip3 install --upgrade pip
pip3 install \
    torch \
    transformers \
    accelerate \
    bitsandbytes \
    sentencepiece \
    protobuf \
    huggingface_hub \
    llama-cpp-python \
    openai \
    anthropic \
    aiohttp \
    fastapi \
    uvicorn \
    pydantic \
    cryptography \
    web3 \
    eth-account \
    py-solc-x \
    ipfshttpclient \
    numpy \
    scipy \
    scikit-learn

# Install Node.js dependencies globally
sudo npm install -g \
    hardhat \
    @openzeppelin/contracts \
    ethers \
    typescript \
    ts-node

# Install Rust dependencies
cargo install \
    cargo-watch \
    sqlx-cli

echo "Dependencies installed"
```

---

# STEP 3: SETUP ENCRYPTED STORAGE

```bash
# === OPTION A: Encrypted file container (easier) ===

# Create encrypted container (10GB, adjust as needed)
ENCRYPTED_SIZE="10G"
ENCRYPTED_FILE="$GENESIS_HOME/data/encrypted/genesis_vault.img"

# Create sparse file
dd if=/dev/zero of=$ENCRYPTED_FILE bs=1 count=0 seek=$ENCRYPTED_SIZE

# Setup encryption (you'll be prompted for a password)
sudo cryptsetup luksFormat $ENCRYPTED_FILE
sudo cryptsetup open $ENCRYPTED_FILE genesis_vault

# Create filesystem
sudo mkfs.ext4 /dev/mapper/genesis_vault

# Create mount point and mount
sudo mkdir -p /mnt/genesis_vault
sudo mount /dev/mapper/genesis_vault /mnt/genesis_vault
sudo chown $USER:$USER /mnt/genesis_vault

# Create encrypted storage directories
mkdir -p /mnt/genesis_vault/{models,keys,sensitive,chains}

echo "Encrypted storage mounted at /mnt/genesis_vault"

# === Create unlock script ===
cat > $GENESIS_HOME/scripts/unlock_vault.sh << 'UNLOCK_SCRIPT'
#!/bin/bash
VAULT_FILE="$HOME/.genesis/data/encrypted/genesis_vault.img"
if [ ! -e /dev/mapper/genesis_vault ]; then
    sudo cryptsetup open $VAULT_FILE genesis_vault
    sudo mount /dev/mapper/genesis_vault /mnt/genesis_vault
    echo "Vault unlocked and mounted"
else
    echo "Vault already open"
fi
UNLOCK_SCRIPT
chmod +x $GENESIS_HOME/scripts/unlock_vault.sh

# === Create lock script ===
cat > $GENESIS_HOME/scripts/lock_vault.sh << 'LOCK_SCRIPT'
#!/bin/bash
sudo umount /mnt/genesis_vault 2>/dev/null
sudo cryptsetup close genesis_vault 2>/dev/null
echo "Vault locked"
LOCK_SCRIPT
chmod +x $GENESIS_HOME/scripts/lock_vault.sh
```

---

# STEP 4: SETUP RAM DISK (DECENTRALIZED RAM CACHE)

```bash
# Create RAM disk for high-speed caching
RAMDISK_SIZE="4G"  # Adjust based on available RAM
RAMDISK_MOUNT="/mnt/genesis_ram"

sudo mkdir -p $RAMDISK_MOUNT
sudo mount -t tmpfs -o size=$RAMDISK_SIZE tmpfs $RAMDISK_MOUNT
sudo chown $USER:$USER $RAMDISK_MOUNT

# Create RAM disk structure
mkdir -p $RAMDISK_MOUNT/{cache,hot_models,active_chains,kv_store}

# Add to fstab for persistence (optional)
echo "tmpfs $RAMDISK_MOUNT tmpfs size=$RAMDISK_SIZE,mode=1777 0 0" | sudo tee -a /etc/fstab

echo "RAM disk mounted at $RAMDISK_MOUNT with $RAMDISK_SIZE"

# === Create RAM cache manager script ===
cat > $GENESIS_HOME/scripts/ram_cache_manager.py << 'RAMCACHE'
#!/usr/bin/env python3
"""
RAM Cache Manager - Manages hot data in RAM disk
"""
import os
import shutil
import json
import time
from pathlib import Path
from collections import OrderedDict

class RAMCacheManager:
    def __init__(self, ram_path="/mnt/genesis_ram", max_size_gb=4):
        self.ram_path = Path(ram_path)
        self.max_size = max_size_gb * 1024 * 1024 * 1024
        self.cache_index = OrderedDict()
        self.index_file = self.ram_path / "cache_index.json"
        self.load_index()

    def load_index(self):
        if self.index_file.exists():
            with open(self.index_file) as f:
                self.cache_index = OrderedDict(json.load(f))

    def save_index(self):
        with open(self.index_file, 'w') as f:
            json.dump(dict(self.cache_index), f)

    def get_current_size(self):
        total = 0
        for path in self.ram_path.rglob('*'):
            if path.is_file():
                total += path.stat().st_size
        return total

    def cache(self, key: str, data: bytes, priority: int = 5):
        """Cache data in RAM with LRU eviction"""
        data_size = len(data)

        # Evict if necessary
        while self.get_current_size() + data_size > self.max_size:
            if not self.cache_index:
                raise MemoryError("Cannot fit data in cache")
            oldest_key = next(iter(self.cache_index))
            self.evict(oldest_key)

        # Write to RAM
        cache_path = self.ram_path / "cache" / key
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(data)

        # Update index
        self.cache_index[key] = {
            "size": data_size,
            "priority": priority,
            "accessed": time.time()
        }
        self.cache_index.move_to_end(key)
        self.save_index()

    def get(self, key: str) -> bytes:
        """Retrieve from RAM cache"""
        if key not in self.cache_index:
            return None

        cache_path = self.ram_path / "cache" / key
        if not cache_path.exists():
            del self.cache_index[key]
            return None

        # Update access time (LRU)
        self.cache_index[key]["accessed"] = time.time()
        self.cache_index.move_to_end(key)
        self.save_index()

        return cache_path.read_bytes()

    def evict(self, key: str):
        """Evict item from cache (persist to disk first)"""
        cache_path = self.ram_path / "cache" / key
        persist_path = Path.home() / ".genesis/data/cache" / key

        # Persist to disk before evicting
        if cache_path.exists():
            persist_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(cache_path), str(persist_path))

        if key in self.cache_index:
            del self.cache_index[key]
        self.save_index()

if __name__ == "__main__":
    cache = RAMCacheManager()
    print(f"RAM Cache initialized: {cache.get_current_size() / 1024 / 1024:.2f} MB used")
RAMCACHE
chmod +x $GENESIS_HOME/scripts/ram_cache_manager.py
```

---

# STEP 5: GENERATE NODE KEYS

```bash
# Generate cryptographic keys for the node
mkdir -p $GENESIS_HOME/keys

# Generate main node key (Ed25519)
cat > $GENESIS_HOME/scripts/generate_keys.py << 'KEYGEN'
#!/usr/bin/env python3
"""
Generate cryptographic keys for GENESIS node
"""
import os
import json
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives import serialization
from eth_account import Account

KEYS_DIR = Path.home() / ".genesis/keys"

def generate_node_keys():
    """Generate all keys needed for node operation"""

    # 1. Ed25519 for signing (node identity)
    ed_private = ed25519.Ed25519PrivateKey.generate()
    ed_public = ed_private.public_key()

    ed_private_bytes = ed_private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption()
    )
    ed_public_bytes = ed_public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw
    )

    # 2. X25519 for encryption (key exchange)
    x_private = x25519.X25519PrivateKey.generate()
    x_public = x_private.public_key()

    x_private_bytes = x_private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption()
    )
    x_public_bytes = x_public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw
    )

    # 3. Ethereum wallet for EVM chains
    Account.enable_unaudited_hdwallet_features()
    eth_account = Account.create()

    # 4. Generate node ID from public key
    import hashlib
    node_id = hashlib.sha256(ed_public_bytes).hexdigest()[:32]

    # Save keys
    keys = {
        "node_id": node_id,
        "ed25519": {
            "private": ed_private_bytes.hex(),
            "public": ed_public_bytes.hex()
        },
        "x25519": {
            "private": x_private_bytes.hex(),
            "public": x_public_bytes.hex()
        },
        "ethereum": {
            "address": eth_account.address,
            "private": eth_account.key.hex()
        }
    }

    # Save to encrypted location (or at least restricted permissions)
    keys_file = KEYS_DIR / "node_keys.json"
    with open(keys_file, 'w') as f:
        json.dump(keys, f, indent=2)
    os.chmod(keys_file, 0o600)

    # Save public keys separately (can be shared)
    public_keys = {
        "node_id": node_id,
        "ed25519_public": ed_public_bytes.hex(),
        "x25519_public": x_public_bytes.hex(),
        "ethereum_address": eth_account.address
    }

    public_file = KEYS_DIR / "public_keys.json"
    with open(public_file, 'w') as f:
        json.dump(public_keys, f, indent=2)

    print(f"Node ID: {node_id}")
    print(f"Ethereum Address: {eth_account.address}")
    print(f"Keys saved to: {KEYS_DIR}")

    return keys

if __name__ == "__main__":
    generate_node_keys()
KEYGEN

# Run key generation
python3 $GENESIS_HOME/scripts/generate_keys.py
```

---

# STEP 6: DOWNLOAD AND SETUP LOCAL LLM

```bash
# Create model download script
cat > $GENESIS_HOME/scripts/download_models.py << 'DOWNLOAD_MODELS'
#!/usr/bin/env python3
"""
Download base models for GENESIS LLM
"""
import os
from pathlib import Path
from huggingface_hub import snapshot_download, hf_hub_download

MODELS_DIR = Path.home() / ".genesis/models"

# Models to download (smallest to largest)
MODELS = {
    "tinyllama": {
        "repo": "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
        "type": "base",
        "size": "1.1B",
        "vram": "2GB"
    },
    "phi-2": {
        "repo": "microsoft/phi-2",
        "type": "base",
        "size": "2.7B",
        "vram": "4GB"
    },
    "mistral-7b": {
        "repo": "mistralai/Mistral-7B-Instruct-v0.2",
        "type": "base",
        "size": "7B",
        "vram": "8GB"
    },
    "llama3-8b": {
        "repo": "meta-llama/Meta-Llama-3-8B-Instruct",
        "type": "base",
        "size": "8B",
        "vram": "10GB",
        "requires_auth": True
    },
    # Quantized versions (GGUF for llama.cpp)
    "mistral-7b-q4": {
        "repo": "TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
        "filename": "mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        "type": "quantized",
        "size": "4.4GB",
        "vram": "5GB"
    },
    "llama3-8b-q4": {
        "repo": "QuantFactory/Meta-Llama-3-8B-Instruct-GGUF",
        "filename": "Meta-Llama-3-8B-Instruct.Q4_K_M.gguf",
        "type": "quantized",
        "size": "4.9GB",
        "vram": "6GB"
    }
}

def download_model(name: str, config: dict):
    """Download a single model"""
    print(f"\n{'='*60}")
    print(f"Downloading: {name}")
    print(f"Size: {config['size']}, VRAM needed: {config['vram']}")
    print(f"{'='*60}")

    dest_dir = MODELS_DIR / config['type'] / name
    dest_dir.mkdir(parents=True, exist_ok=True)

    try:
        if "filename" in config:
            # Download single file (GGUF)
            hf_hub_download(
                repo_id=config['repo'],
                filename=config['filename'],
                local_dir=dest_dir
            )
        else:
            # Download full repo
            snapshot_download(
                repo_id=config['repo'],
                local_dir=dest_dir,
                ignore_patterns=["*.md", "*.txt"]
            )
        print(f"✓ Downloaded to: {dest_dir}")
        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=list(MODELS.keys()) + ["all", "minimal"],
                        default="minimal", help="Model to download")
    args = parser.parse_args()

    if args.model == "minimal":
        # Download smallest usable model
        download_model("mistral-7b-q4", MODELS["mistral-7b-q4"])
    elif args.model == "all":
        for name, config in MODELS.items():
            if not config.get("requires_auth"):
                download_model(name, config)
    else:
        download_model(args.model, MODELS[args.model])

if __name__ == "__main__":
    main()
DOWNLOAD_MODELS

# Download minimal model to start
python3 $GENESIS_HOME/scripts/download_models.py --model minimal

echo "Model downloaded. Check: ls -la $GENESIS_HOME/models/"
```

---

# STEP 7: CREATE THE GENESIS CORE DAEMON

```bash
# Create the main Genesis daemon
cat > $GENESIS_HOME/scripts/genesis_daemon.py << 'GENESIS_DAEMON'
#!/usr/bin/env python3
"""
GENESIS Core Daemon
The self-building, self-improving AI node
"""
import os
import sys
import json
import asyncio
import hashlib
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from enum import Enum
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(Path.home() / ".genesis/logs/daemon.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("GENESIS")

GENESIS_HOME = Path.home() / ".genesis"

# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class ChainType(Enum):
    STORAGE = "storage"
    COMPUTE = "compute"
    BANDWIDTH = "bandwidth"
    GOVERNANCE = "governance"
    KNOWLEDGE = "knowledge"

@dataclass
class Block:
    index: int
    timestamp: str
    data: Dict[str, Any]
    previous_hash: str
    nonce: int
    hash: str
    chain_type: str

@dataclass
class KnowledgeEntry:
    id: str
    type: str  # instruction, code, fact, embedding
    content: str
    metadata: Dict[str, Any]
    embeddings: Optional[List[float]]
    timestamp: str
    source: str
    hash: str

# ═══════════════════════════════════════════════════════════════════════════════
# BLOCKCHAIN IMPLEMENTATION
# ═══════════════════════════════════════════════════════════════════════════════

class GenesisChain:
    """
    Lightweight blockchain for a specific resource type.
    Each chain tracks different things:
    - Storage chain: data locations, hashes, replicas
    - Compute chain: tasks, results, proofs
    - Bandwidth chain: transfers, routing, connections
    - Governance chain: votes, proposals, decisions
    - Knowledge chain: learnings, instructions, code
    """

    def __init__(self, chain_type: ChainType, db_path: Path):
        self.chain_type = chain_type
        self.db_path = db_path
        self.difficulty = 2  # Low difficulty for fast blocks
        self.init_db()

    def init_db(self):
        """Initialize SQLite database for chain"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS blocks (
                id INTEGER PRIMARY KEY,
                index_num INTEGER,
                timestamp TEXT,
                data TEXT,
                previous_hash TEXT,
                nonce INTEGER,
                hash TEXT,
                chain_type TEXT
            )
        ''')

        # Create genesis block if needed
        cursor.execute("SELECT COUNT(*) FROM blocks")
        if cursor.fetchone()[0] == 0:
            genesis = self.create_genesis_block()
            self.save_block(genesis, conn)

        conn.commit()
        conn.close()

    def create_genesis_block(self) -> Block:
        """Create the first block"""
        data = {
            "message": f"Genesis block for {self.chain_type.value} chain",
            "created": datetime.utcnow().isoformat(),
            "version": "0.1.0"
        }
        block = Block(
            index=0,
            timestamp=datetime.utcnow().isoformat(),
            data=data,
            previous_hash="0" * 64,
            nonce=0,
            hash="",
            chain_type=self.chain_type.value
        )
        block.hash = self.calculate_hash(block)
        return block

    def calculate_hash(self, block: Block) -> str:
        """Calculate SHA-256 hash of block"""
        block_string = json.dumps({
            "index": block.index,
            "timestamp": block.timestamp,
            "data": block.data,
            "previous_hash": block.previous_hash,
            "nonce": block.nonce
        }, sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()

    def mine_block(self, data: Dict[str, Any]) -> Block:
        """Mine a new block with proof of work"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Get last block
        cursor.execute("SELECT * FROM blocks ORDER BY index_num DESC LIMIT 1")
        row = cursor.fetchone()
        last_block = Block(
            index=row[1], timestamp=row[2], data=json.loads(row[3]),
            previous_hash=row[4], nonce=row[5], hash=row[6], chain_type=row[7]
        )

        # Create new block
        new_block = Block(
            index=last_block.index + 1,
            timestamp=datetime.utcnow().isoformat(),
            data=data,
            previous_hash=last_block.hash,
            nonce=0,
            hash="",
            chain_type=self.chain_type.value
        )

        # Mine (find valid nonce)
        target = "0" * self.difficulty
        while True:
            new_block.hash = self.calculate_hash(new_block)
            if new_block.hash.startswith(target):
                break
            new_block.nonce += 1

        self.save_block(new_block, conn)
        conn.close()

        logger.info(f"Mined block #{new_block.index} on {self.chain_type.value} chain")
        return new_block

    def save_block(self, block: Block, conn: sqlite3.Connection):
        """Save block to database"""
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO blocks (index_num, timestamp, data, previous_hash, nonce, hash, chain_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (block.index, block.timestamp, json.dumps(block.data),
              block.previous_hash, block.nonce, block.hash, block.chain_type))
        conn.commit()

    def get_chain(self) -> List[Block]:
        """Get full chain"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM blocks ORDER BY index_num")
        rows = cursor.fetchall()
        conn.close()

        return [Block(
            index=row[1], timestamp=row[2], data=json.loads(row[3]),
            previous_hash=row[4], nonce=row[5], hash=row[6], chain_type=row[7]
        ) for row in rows]

    def verify_chain(self) -> bool:
        """Verify chain integrity"""
        chain = self.get_chain()
        for i in range(1, len(chain)):
            current = chain[i]
            previous = chain[i-1]

            if current.previous_hash != previous.hash:
                return False
            if current.hash != self.calculate_hash(current):
                return False
        return True

# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE LIBRARY
# ═══════════════════════════════════════════════════════════════════════════════

class KnowledgeLibrary:
    """
    Manages the knowledge library with BUILD, STORE, ORGANIZE, LINK, BACKUP, ARCHIVE
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        """Initialize knowledge database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Main knowledge table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS knowledge (
                id TEXT PRIMARY KEY,
                type TEXT,
                content TEXT,
                metadata TEXT,
                embeddings BLOB,
                timestamp TEXT,
                source TEXT,
                hash TEXT
            )
        ''')

        # Links table (knowledge graph)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS links (
                id INTEGER PRIMARY KEY,
                source_id TEXT,
                target_id TEXT,
                link_type TEXT,
                strength REAL,
                created TEXT
            )
        ''')

        # Archive table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS archive (
                id INTEGER PRIMARY KEY,
                knowledge_id TEXT,
                version INTEGER,
                content TEXT,
                archived_at TEXT
            )
        ''')

        # Create indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_type ON knowledge(type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_source ON links(source_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_target ON links(target_id)")

        conn.commit()
        conn.close()

    def build(self, type: str, content: str, metadata: Dict = None, source: str = "local") -> str:
        """BUILD: Create new knowledge entry"""
        entry_id = hashlib.sha256(f"{type}:{content}:{datetime.utcnow().isoformat()}".encode()).hexdigest()[:16]
        content_hash = hashlib.sha256(content.encode()).hexdigest()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO knowledge (id, type, content, metadata, timestamp, source, hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (entry_id, type, content, json.dumps(metadata or {}),
              datetime.utcnow().isoformat(), source, content_hash))

        conn.commit()
        conn.close()

        logger.info(f"Built knowledge entry: {entry_id} ({type})")
        return entry_id

    def store(self, entry_id: str, embeddings: List[float] = None):
        """STORE: Persist with optional embeddings"""
        if embeddings:
            import struct
            embeddings_blob = struct.pack(f'{len(embeddings)}f', *embeddings)

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("UPDATE knowledge SET embeddings = ? WHERE id = ?",
                          (embeddings_blob, entry_id))
            conn.commit()
            conn.close()

    def organize(self, entry_id: str, categories: List[str]):
        """ORGANIZE: Add categories to metadata"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT metadata FROM knowledge WHERE id = ?", (entry_id,))
        row = cursor.fetchone()
        if row:
            metadata = json.loads(row[0])
            metadata["categories"] = categories
            cursor.execute("UPDATE knowledge SET metadata = ? WHERE id = ?",
                          (json.dumps(metadata), entry_id))

        conn.commit()
        conn.close()

    def link(self, source_id: str, target_id: str, link_type: str, strength: float = 1.0):
        """LINK: Create relationship between knowledge entries"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO links (source_id, target_id, link_type, strength, created)
            VALUES (?, ?, ?, ?, ?)
        ''', (source_id, target_id, link_type, strength, datetime.utcnow().isoformat()))

        conn.commit()
        conn.close()

    def archive(self, entry_id: str):
        """ARCHIVE: Save version to archive"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Get current version count
        cursor.execute("SELECT MAX(version) FROM archive WHERE knowledge_id = ?", (entry_id,))
        row = cursor.fetchone()
        version = (row[0] or 0) + 1

        # Get current content
        cursor.execute("SELECT content FROM knowledge WHERE id = ?", (entry_id,))
        content_row = cursor.fetchone()
        if content_row:
            cursor.execute('''
                INSERT INTO archive (knowledge_id, version, content, archived_at)
                VALUES (?, ?, ?, ?)
            ''', (entry_id, version, content_row[0], datetime.utcnow().isoformat()))

        conn.commit()
        conn.close()

    def search(self, query: str, type: str = None, limit: int = 10) -> List[Dict]:
        """Search knowledge library"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        if type:
            cursor.execute('''
                SELECT id, type, content, metadata, timestamp, source
                FROM knowledge
                WHERE type = ? AND content LIKE ?
                LIMIT ?
            ''', (type, f"%{query}%", limit))
        else:
            cursor.execute('''
                SELECT id, type, content, metadata, timestamp, source
                FROM knowledge
                WHERE content LIKE ?
                LIMIT ?
            ''', (f"%{query}%", limit))

        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row[0], "type": row[1], "content": row[2],
                "metadata": json.loads(row[3]), "timestamp": row[4], "source": row[5]
            })

        conn.close()
        return results

    def get_stats(self) -> Dict:
        """Get library statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT type, COUNT(*) FROM knowledge GROUP BY type")
        type_counts = dict(cursor.fetchall())

        cursor.execute("SELECT COUNT(*) FROM knowledge")
        total = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM links")
        link_count = cursor.fetchone()[0]

        conn.close()

        return {
            "total_entries": total,
            "by_type": type_counts,
            "total_links": link_count
        }

# ═══════════════════════════════════════════════════════════════════════════════
# LLM INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

class LLMInterface:
    """
    Interface to local and remote LLMs
    """

    def __init__(self, models_dir: Path):
        self.models_dir = models_dir
        self.local_model = None
        self.external_apis = {}
        self.load_local_model()

    def load_local_model(self):
        """Load local GGUF model with llama-cpp"""
        try:
            from llama_cpp import Llama

            # Find available GGUF model
            gguf_files = list(self.models_dir.rglob("*.gguf"))
            if gguf_files:
                model_path = gguf_files[0]
                logger.info(f"Loading model: {model_path}")

                self.local_model = Llama(
                    model_path=str(model_path),
                    n_ctx=4096,
                    n_threads=os.cpu_count() or 4,
                    n_gpu_layers=-1  # Use all GPU layers if available
                )
                logger.info("Local model loaded successfully")
            else:
                logger.warning("No GGUF models found")
        except Exception as e:
            logger.error(f"Failed to load local model: {e}")

    def setup_external_apis(self, config: Dict):
        """Setup external API connections"""
        if "openai" in config:
            import openai
            openai.api_key = config["openai"]
            self.external_apis["openai"] = True

        if "anthropic" in config:
            import anthropic
            self.external_apis["anthropic"] = anthropic.Client(api_key=config["anthropic"])

    async def generate(self, prompt: str, max_tokens: int = 512,
                       prefer_local: bool = True) -> str:
        """Generate text using available LLM"""

        if prefer_local and self.local_model:
            return self.generate_local(prompt, max_tokens)
        elif self.external_apis:
            return await self.generate_external(prompt, max_tokens)
        elif self.local_model:
            return self.generate_local(prompt, max_tokens)
        else:
            return "ERROR: No LLM available"

    def generate_local(self, prompt: str, max_tokens: int = 512) -> str:
        """Generate using local model"""
        if not self.local_model:
            return "ERROR: Local model not loaded"

        result = self.local_model(
            prompt,
            max_tokens=max_tokens,
            stop=["</s>", "[/INST]", "Human:", "User:"],
            echo=False
        )
        return result["choices"][0]["text"].strip()

    async def generate_external(self, prompt: str, max_tokens: int = 512) -> str:
        """Generate using external API"""
        if "openai" in self.external_apis:
            import openai
            response = await openai.ChatCompletion.acreate(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens
            )
            return response.choices[0].message.content
        return "ERROR: No external API available"

# ═══════════════════════════════════════════════════════════════════════════════
# SELF-BUILDING ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class SelfBuildingEngine:
    """
    The core self-building engine that:
    1. Learns from interactions
    2. Generates code to improve itself
    3. Builds knowledge libraries
    4. Mines blocks to record progress
    """

    def __init__(self, llm: LLMInterface, library: KnowledgeLibrary,
                 chains: Dict[ChainType, GenesisChain]):
        self.llm = llm
        self.library = library
        self.chains = chains
        self.learning_queue = asyncio.Queue()

    async def learn_from_interaction(self, prompt: str, response: str):
        """Extract and store knowledge from each interaction"""

        # 1. BUILD instruction
        instruction_id = self.library.build(
            type="instruction",
            content=f"Q: {prompt}\nA: {response}",
            metadata={"extracted": True},
            source="interaction"
        )

        # 2. Try to extract code
        if "```" in response:
            code_blocks = self.extract_code_blocks(response)
            for lang, code in code_blocks:
                code_id = self.library.build(
                    type="code",
                    content=code,
                    metadata={"language": lang},
                    source="generated"
                )
                # LINK code to instruction
                self.library.link(instruction_id, code_id, "generated_code")

        # 3. Mine to knowledge chain
        self.chains[ChainType.KNOWLEDGE].mine_block({
            "action": "learned",
            "instruction_id": instruction_id,
            "prompt_hash": hashlib.sha256(prompt.encode()).hexdigest()[:16]
        })

    def extract_code_blocks(self, text: str) -> List[tuple]:
        """Extract code blocks from text"""
        import re
        pattern = r'```(\w*)\n(.*?)```'
        matches = re.findall(pattern, text, re.DOTALL)
        return [(m[0] or "unknown", m[1].strip()) for m in matches]

    async def generate_improvement(self, component: str) -> str:
        """Generate code to improve a component"""
        prompt = f"""You are GENESIS, a self-improving AI system.
Generate Python code to improve the {component} component.
The code should be production-ready and well-documented.
Focus on efficiency, reliability, and extensibility.

Component to improve: {component}

Generate the improved code:
```python
"""
        response = await self.llm.generate(prompt, max_tokens=1024)
        return response

    async def build_missing_component(self, component_name: str, description: str):
        """Generate and save a new component"""
        prompt = f"""Generate a complete Python implementation for: {component_name}
Description: {description}

Requirements:
- Production-ready code
- Proper error handling
- Type hints
- Docstrings

```python
"""
        code = await self.llm.generate(prompt, max_tokens=2048)

        # Save to library
        code_id = self.library.build(
            type="code",
            content=code,
            metadata={"component": component_name, "description": description},
            source="self_generated"
        )

        # Save to file system
        component_file = GENESIS_HOME / "library" / "code" / f"{component_name}.py"
        component_file.write_text(code)

        # Mine to compute chain
        self.chains[ChainType.COMPUTE].mine_block({
            "action": "component_built",
            "component": component_name,
            "code_id": code_id
        })

        logger.info(f"Built component: {component_name}")
        return code_id

# ═══════════════════════════════════════════════════════════════════════════════
# MAIN DAEMON
# ═══════════════════════════════════════════════════════════════════════════════

class GenesisDaemon:
    """
    Main daemon that orchestrates everything
    """

    def __init__(self):
        self.chains = {}
        self.library = None
        self.llm = None
        self.builder = None
        self.running = False

    def initialize(self):
        """Initialize all components"""
        logger.info("Initializing GENESIS Daemon...")

        # Initialize chains
        for chain_type in ChainType:
            db_path = GENESIS_HOME / "chains" / chain_type.value / "chain.db"
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self.chains[chain_type] = GenesisChain(chain_type, db_path)
            logger.info(f"Initialized {chain_type.value} chain")

        # Initialize knowledge library
        library_db = GENESIS_HOME / "library" / "knowledge.db"
        self.library = KnowledgeLibrary(library_db)
        logger.info("Initialized knowledge library")

        # Initialize LLM
        self.llm = LLMInterface(GENESIS_HOME / "models")

        # Initialize self-building engine
        self.builder = SelfBuildingEngine(self.llm, self.library, self.chains)

        logger.info("GENESIS Daemon initialized")

    async def run(self):
        """Main daemon loop"""
        self.running = True
        self.initialize()

        logger.info("GENESIS Daemon starting main loop...")

        # Start background tasks
        tasks = [
            asyncio.create_task(self.heartbeat_loop()),
            asyncio.create_task(self.learning_loop()),
            asyncio.create_task(self.building_loop()),
            asyncio.create_task(self.api_server()),
        ]

        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("Daemon shutting down...")
        finally:
            self.running = False

    async def heartbeat_loop(self):
        """Regular heartbeat and status"""
        while self.running:
            # Mine heartbeat to governance chain
            stats = self.library.get_stats()
            self.chains[ChainType.GOVERNANCE].mine_block({
                "action": "heartbeat",
                "library_stats": stats,
                "chains": {ct.value: len(self.chains[ct].get_chain())
                          for ct in ChainType}
            })

            logger.info(f"Heartbeat - Library: {stats['total_entries']} entries, "
                       f"{stats['total_links']} links")

            await asyncio.sleep(60)  # Every minute

    async def learning_loop(self):
        """Continuous learning from available sources"""
        while self.running:
            # TODO: Connect to external LLM APIs and learn
            # For now, just log
            await asyncio.sleep(300)  # Every 5 minutes

    async def building_loop(self):
        """Self-building loop"""
        components_to_build = [
            ("p2p_network", "Peer-to-peer network layer for node communication"),
            ("consensus", "Consensus mechanism for distributed agreement"),
            ("storage_manager", "Distributed storage management"),
            ("api_gateway", "REST API gateway for external access"),
        ]

        for name, description in components_to_build:
            if self.running:
                component_file = GENESIS_HOME / "library" / "code" / f"{name}.py"
                if not component_file.exists():
                    logger.info(f"Building missing component: {name}")
                    await self.builder.build_missing_component(name, description)
                    await asyncio.sleep(30)  # Pause between builds

    async def api_server(self):
        """Simple API server for interaction"""
        from fastapi import FastAPI
        from uvicorn import Config, Server

        app = FastAPI(title="GENESIS Node API")

        @app.get("/status")
        async def status():
            return {
                "running": self.running,
                "library": self.library.get_stats(),
                "chains": {ct.value: len(self.chains[ct].get_chain())
                          for ct in ChainType}
            }

        @app.post("/generate")
        async def generate(prompt: str):
            response = await self.llm.generate(prompt)
            await self.builder.learn_from_interaction(prompt, response)
            return {"response": response}

        @app.get("/chain/{chain_type}")
        async def get_chain(chain_type: str):
            ct = ChainType(chain_type)
            return [asdict(b) for b in self.chains[ct].get_chain()[-10:]]

        config = Config(app=app, host="0.0.0.0", port=8420, log_level="warning")
        server = Server(config)
        await server.serve()

# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    daemon = GenesisDaemon()

    try:
        asyncio.run(daemon.run())
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise
GENESIS_DAEMON

chmod +x $GENESIS_HOME/scripts/genesis_daemon.py

echo "Genesis daemon created at: $GENESIS_HOME/scripts/genesis_daemon.py"
```

---

# STEP 8: CREATE STARTUP SCRIPT

```bash
# Create master startup script
cat > $GENESIS_HOME/start.sh << 'START_SCRIPT'
#!/bin/bash
# GENESIS Node Startup Script

GENESIS_HOME="$HOME/.genesis"
LOG_DIR="$GENESIS_HOME/logs"
SCRIPTS_DIR="$GENESIS_HOME/scripts"

echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║                    GENESIS NODE STARTUP                        ║"
echo "║           Self-Building Decentralized AI Computer              ║"
echo "╚═══════════════════════════════════════════════════════════════╝"

# Create log directory
mkdir -p $LOG_DIR

# Function to check if something is running
is_running() {
    pgrep -f "$1" > /dev/null
}

# 1. Unlock encrypted vault (optional)
echo "[1/6] Checking encrypted vault..."
if [ -f "$GENESIS_HOME/data/encrypted/genesis_vault.img" ]; then
    if [ ! -e /dev/mapper/genesis_vault ]; then
        echo "      Unlocking vault (enter password)..."
        $SCRIPTS_DIR/unlock_vault.sh
    else
        echo "      Vault already unlocked"
    fi
fi

# 2. Mount RAM disk
echo "[2/6] Setting up RAM disk..."
RAMDISK_MOUNT="/mnt/genesis_ram"
if ! mountpoint -q $RAMDISK_MOUNT 2>/dev/null; then
    sudo mkdir -p $RAMDISK_MOUNT
    sudo mount -t tmpfs -o size=4G tmpfs $RAMDISK_MOUNT
    sudo chown $USER:$USER $RAMDISK_MOUNT
    mkdir -p $RAMDISK_MOUNT/{cache,hot_models,active_chains,kv_store}
    echo "      RAM disk mounted at $RAMDISK_MOUNT"
else
    echo "      RAM disk already mounted"
fi

# 3. Start Redis (for caching)
echo "[3/6] Starting Redis..."
if ! is_running "redis-server"; then
    redis-server --daemonize yes --dir $GENESIS_HOME/data/cache
    echo "      Redis started"
else
    echo "      Redis already running"
fi

# 4. Check/download models
echo "[4/6] Checking models..."
if [ ! -d "$GENESIS_HOME/models/quantized" ] || [ -z "$(ls -A $GENESIS_HOME/models/quantized 2>/dev/null)" ]; then
    echo "      No models found. Downloading minimal model..."
    python3 $SCRIPTS_DIR/download_models.py --model minimal
else
    echo "      Models present"
fi

# 5. Start Genesis daemon
echo "[5/6] Starting Genesis daemon..."
if ! is_running "genesis_daemon.py"; then
    cd $GENESIS_HOME
    nohup python3 $SCRIPTS_DIR/genesis_daemon.py > $LOG_DIR/daemon.log 2>&1 &
    echo "      Daemon started (PID: $!)"
    echo "      Logs: $LOG_DIR/daemon.log"
else
    echo "      Daemon already running"
fi

# 6. Wait for API to be ready
echo "[6/6] Waiting for API..."
for i in {1..30}; do
    if curl -s http://localhost:8420/status > /dev/null 2>&1; then
        echo "      API ready at http://localhost:8420"
        break
    fi
    sleep 1
done

echo ""
echo "═══════════════════════════════════════════════════════════════"
echo "GENESIS Node is running!"
echo ""
echo "API Endpoints:"
echo "  Status:   curl http://localhost:8420/status"
echo "  Generate: curl -X POST 'http://localhost:8420/generate?prompt=Hello'"
echo "  Chains:   curl http://localhost:8420/chain/storage"
echo ""
echo "Logs:       tail -f $LOG_DIR/daemon.log"
echo "Stop:       pkill -f genesis_daemon.py"
echo "═══════════════════════════════════════════════════════════════"
START_SCRIPT

chmod +x $GENESIS_HOME/start.sh
echo "Startup script created: $GENESIS_HOME/start.sh"
```

---

# STEP 9: CREATE STOP SCRIPT

```bash
cat > $GENESIS_HOME/stop.sh << 'STOP_SCRIPT'
#!/bin/bash
# GENESIS Node Shutdown Script

echo "Stopping GENESIS Node..."

# Stop daemon
pkill -f genesis_daemon.py
echo "  Daemon stopped"

# Stop Redis
redis-cli shutdown 2>/dev/null
echo "  Redis stopped"

# Lock vault (optional)
if [ -e /dev/mapper/genesis_vault ]; then
    echo "  Locking vault..."
    sudo umount /mnt/genesis_vault 2>/dev/null
    sudo cryptsetup close genesis_vault
fi

echo "GENESIS Node stopped"
STOP_SCRIPT

chmod +x $GENESIS_HOME/stop.sh
```

---

# STEP 10: START THE NODE

```bash
# Start GENESIS
$GENESIS_HOME/start.sh
```

---

# STEP 11: VERIFY IT'S WORKING

```bash
# Check status
curl http://localhost:8420/status | jq .

# Check chains
curl http://localhost:8420/chain/storage | jq .
curl http://localhost:8420/chain/compute | jq .
curl http://localhost:8420/chain/knowledge | jq .

# Generate something (this will mine to knowledge chain)
curl -X POST "http://localhost:8420/generate?prompt=Write%20a%20hello%20world%20function%20in%20Python"

# Watch logs
tail -f $GENESIS_HOME/logs/daemon.log

# Check library stats
sqlite3 $GENESIS_HOME/library/knowledge.db "SELECT type, COUNT(*) FROM knowledge GROUP BY type;"

# Check chain lengths
for chain in storage compute bandwidth governance knowledge; do
    echo "$chain chain:"
    sqlite3 $GENESIS_HOME/chains/$chain/chain.db "SELECT COUNT(*) FROM blocks;"
done
```

---

# QUICK REFERENCE COMMANDS

```bash
# === DAILY OPERATIONS ===

# Start node
~/.genesis/start.sh

# Stop node
~/.genesis/stop.sh

# View status
curl -s http://localhost:8420/status | jq .

# Generate text
curl -X POST "http://localhost:8420/generate?prompt=YOUR_PROMPT_HERE"

# View logs
tail -f ~/.genesis/logs/daemon.log

# === STORAGE MANAGEMENT ===

# Unlock vault
~/.genesis/scripts/unlock_vault.sh

# Lock vault
~/.genesis/scripts/lock_vault.sh

# Check disk usage
du -sh ~/.genesis/*

# === CHAIN INSPECTION ===

# View last 5 blocks on any chain
sqlite3 ~/.genesis/chains/knowledge/chain.db \
    "SELECT index_num, timestamp, data FROM blocks ORDER BY index_num DESC LIMIT 5;"

# Verify chain integrity
python3 -c "
from pathlib import Path
import sys
sys.path.insert(0, str(Path.home() / '.genesis/scripts'))
from genesis_daemon import GenesisChain, ChainType
chain = GenesisChain(ChainType.KNOWLEDGE, Path.home() / '.genesis/chains/knowledge/chain.db')
print('Chain valid:', chain.verify_chain())
"

# === LIBRARY MANAGEMENT ===

# Search knowledge
sqlite3 ~/.genesis/library/knowledge.db \
    "SELECT id, type, substr(content, 1, 100) FROM knowledge WHERE content LIKE '%python%' LIMIT 5;"

# Count entries by type
sqlite3 ~/.genesis/library/knowledge.db \
    "SELECT type, COUNT(*) FROM knowledge GROUP BY type;"

# View links
sqlite3 ~/.genesis/library/knowledge.db \
    "SELECT * FROM links LIMIT 10;"

# === TROUBLESHOOTING ===

# Check if daemon is running
pgrep -f genesis_daemon.py

# Check port
ss -tlnp | grep 8420

# Restart daemon
pkill -f genesis_daemon.py && sleep 2 && ~/.genesis/start.sh

# Reset everything (CAUTION: deletes all data)
# rm -rf ~/.genesis && # then re-run setup
```

---

# WHAT HAPPENS WHEN YOU START

1. **Encrypted vault** unlocks (if configured)
2. **RAM disk** mounts for high-speed caching
3. **Redis** starts for key-value storage
4. **LLM model** loads into memory
5. **Chains initialize**:
   - Storage chain (tracks data)
   - Compute chain (tracks tasks)
   - Bandwidth chain (tracks transfers)
   - Governance chain (tracks decisions)
   - Knowledge chain (tracks learnings)
6. **Knowledge library** initializes (SQLite)
7. **API server** starts on port 8420
8. **Background loops** begin:
   - Heartbeat (every 60s)
   - Learning (every 5min)
   - Building (generates missing components)

---

# NEXT: CONNECTING MULTIPLE NODES

Once this node is running, the next step is P2P networking. See `GENESIS_MULTI_NODE.md` (to be created).
