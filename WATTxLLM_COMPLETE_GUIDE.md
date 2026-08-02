# WATTxLLM
## Complete Technical Guide
### Decentralized Self-Building AI Infrastructure

---

**Version:** 1.0.0
**Date:** January 2026
**Status:** Technical Specification Draft

---

# Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture](#2-system-architecture)
3. [Multi-Chain Resource Architecture](#3-multi-chain-resource-architecture)
4. [Single Node Bootstrap Guide](#4-single-node-bootstrap-guide)
5. [Storage Layer Specification](#5-storage-layer-specification)
6. [EVM-Compatible LLM Database](#6-evm-compatible-llm-database)
7. [Self-Building Protocol](#7-self-building-protocol)
8. [Network Topology](#8-network-topology)
9. [Token Economics](#9-token-economics)
10. [Security Considerations](#10-security-considerations)
11. [Appendix: Complete Code](#11-appendix-complete-code)

---

# 1. Executive Summary

## 1.1 Vision

WATTxLLM is a decentralized, self-building AI infrastructure that transforms idle computing resources worldwide into a unified supercomputer. The system bootstraps from a single node, learns from existing LLM APIs, and progressively builds its own capabilities while maintaining multiple specialized blockchains for different resource types.

## 1.2 Core Principles

| Principle | Description |
|-----------|-------------|
| **Self-Building** | System generates code to improve itself |
| **Self-Sufficient** | Operates independently after bootstrap |
| **Waste Nothing** | Every idle cycle contributes value |
| **Library-First** | All knowledge stored, organized, linked |
| **Multi-Chain** | Separate chains for each resource type |
| **EVM-Compatible** | Ethereum tooling compatibility |

## 1.3 Key Components

```
WATTxLLM STACK
├── Application Layer
│   ├── WATTxchange (Compute Marketplace)
│   └── Help The Homeless (Charitable Mining)
├── Service Layer
│   ├── LLM Inference Engine
│   ├── Code Generation
│   ├── Knowledge Extraction
│   └── VPN/Proxy Services
├── Chain Layer
│   ├── Storage Chain
│   ├── Compute Chain
│   ├── Bandwidth Chain
│   ├── Knowledge Chain
│   └── Governance Chain
├── Data Layer
│   ├── Encrypted Storage
│   ├── RAM Cache
│   ├── Knowledge Library
│   └── Model Repository
└── Infrastructure Layer
    ├── P2P Network
    ├── Consensus Engine
    └── Node Client
```

---

# 2. System Architecture

## 2.1 Oracle VM Architecture

Each node in the WATTxLLM network is an "Oracle VM" - a complete, self-contained unit that:

1. **Computes**: Runs LLM inference, training, general compute
2. **Stores**: Maintains library shards, models, knowledge
3. **Syncs**: Exchanges knowledge with other Oracle VMs
4. **Verifies**: Validates facts, code, computations
5. **Links**: Maintains knowledge graph connections
6. **Mines**: Creates blocks on resource-specific chains

## 2.2 Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              ORACLE VM                                       │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                         COMPUTE LAYER                                │    │
│  │                                                                       │    │
│  │   ┌───────────┐   ┌───────────┐   ┌───────────┐   ┌───────────┐    │    │
│  │   │    LLM    │   │   Hash    │   │  General  │   │   Code    │    │    │
│  │   │ Inference │   │   Power   │   │  Compute  │   │   Exec    │    │    │
│  │   └─────┬─────┘   └─────┬─────┘   └─────┬─────┘   └─────┬─────┘    │    │
│  │         │               │               │               │          │    │
│  └─────────┼───────────────┼───────────────┼───────────────┼──────────┘    │
│            │               │               │               │                │
│  ┌─────────▼───────────────▼───────────────▼───────────────▼──────────┐    │
│  │                       KNOWLEDGE LAYER                               │    │
│  │                                                                       │    │
│  │   ┌─────────────────┐   ┌─────────────────┐   ┌─────────────────┐   │    │
│  │   │  Instructions   │   │      Code       │   │   Knowledge     │   │    │
│  │   │     Library     │   │    Library      │   │     Graph       │   │    │
│  │   └────────┬────────┘   └────────┬────────┘   └────────┬────────┘   │    │
│  │            │                     │                     │            │    │
│  └────────────┼─────────────────────┼─────────────────────┼────────────┘    │
│               │                     │                     │                  │
│  ┌────────────▼─────────────────────▼─────────────────────▼────────────┐    │
│  │                         CHAIN LAYER                                  │    │
│  │                                                                       │    │
│  │   ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐      │    │
│  │   │ Storage │ │ Compute │ │Bandwidth│ │Knowledge│ │  Govern │      │    │
│  │   │  Chain  │ │  Chain  │ │  Chain  │ │  Chain  │ │  Chain  │      │    │
│  │   └─────────┘ └─────────┘ └─────────┘ └─────────┘ └─────────┘      │    │
│  │                                                                       │    │
│  └───────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                         STORAGE LAYER                                  │  │
│  │                                                                         │  │
│  │   ┌───────────┐   ┌───────────┐   ┌───────────┐   ┌───────────┐      │  │
│  │   │ Encrypted │   │    RAM    │   │   RAID    │   │  Archive  │      │  │
│  │   │   Vault   │   │   Cache   │   │  Storage  │   │  Storage  │      │  │
│  │   └───────────┘   └───────────┘   └───────────┘   └───────────┘      │  │
│  │                                                                         │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

# 3. Multi-Chain Resource Architecture

## 3.1 Chain Types

WATTxLLM uses multiple specialized blockchains, each tracking a different resource type:

### 3.1.1 Storage Chain

**Purpose:** Tracks data locations, hashes, replicas, and storage proofs.

```
Block Data Structure:
{
    "action": "store" | "replicate" | "retrieve" | "delete",
    "data_hash": "sha256 hash of stored data",
    "size_bytes": number,
    "locations": ["node_id1", "node_id2", "node_id3"],
    "encryption": "AES-256-GCM" | "none",
    "ttl": number (seconds) | null,
    "proof_of_storage": "merkle proof"
}
```

### 3.1.2 Compute Chain

**Purpose:** Tracks tasks, results, and compute proofs.

```
Block Data Structure:
{
    "action": "submit" | "assign" | "complete" | "verify",
    "task_id": "unique task identifier",
    "task_type": "inference" | "training" | "hash" | "general",
    "input_hash": "sha256 of input",
    "output_hash": "sha256 of output",
    "compute_units": number,
    "node_id": "executor node",
    "proof_of_compute": "verifiable computation proof"
}
```

### 3.1.3 Bandwidth Chain

**Purpose:** Tracks data transfers, routing, and network services.

```
Block Data Structure:
{
    "action": "transfer" | "route" | "proxy" | "vpn",
    "bytes_transferred": number,
    "source_node": "node_id",
    "destination_node": "node_id",
    "service_type": "relay" | "exit" | "bridge",
    "latency_ms": number,
    "proof_of_bandwidth": "bandwidth proof"
}
```

### 3.1.4 Knowledge Chain

**Purpose:** Tracks learnings, instructions, code, and knowledge graph updates.

```
Block Data Structure:
{
    "action": "learn" | "link" | "verify" | "archive",
    "knowledge_id": "unique identifier",
    "knowledge_type": "instruction" | "code" | "fact" | "embedding",
    "content_hash": "sha256 of content",
    "source": "interaction" | "external_api" | "self_generated",
    "links": [{"target": "id", "type": "relation_type"}],
    "confidence": 0.0-1.0
}
```

### 3.1.5 Governance Chain

**Purpose:** Tracks votes, proposals, decisions, and node status.

```
Block Data Structure:
{
    "action": "propose" | "vote" | "execute" | "heartbeat",
    "proposal_id": "unique identifier" | null,
    "vote": "yes" | "no" | "abstain" | null,
    "node_stats": {
        "uptime": number,
        "compute_contributed": number,
        "storage_provided": number,
        "reputation": 0.0-1.0
    }
}
```

## 3.2 Chain Interaction

```
                     ┌─────────────────────┐
                     │   Governance Chain  │
                     │   (Coordinates all) │
                     └──────────┬──────────┘
                                │
         ┌──────────────────────┼──────────────────────┐
         │                      │                      │
         ▼                      ▼                      ▼
┌─────────────────┐   ┌─────────────────┐   ┌─────────────────┐
│  Storage Chain  │◄─►│  Compute Chain  │◄─►│ Bandwidth Chain │
│                 │   │                 │   │                 │
│ - Data location │   │ - Task tracking │   │ - Transfers     │
│ - Replicas      │   │ - Results       │   │ - VPN/Proxy     │
│ - Proofs        │   │ - Proofs        │   │ - Routing       │
└────────┬────────┘   └────────┬────────┘   └─────────────────┘
         │                     │
         └──────────┬──────────┘
                    │
                    ▼
          ┌─────────────────┐
          │ Knowledge Chain │
          │                 │
          │ - Learnings     │
          │ - Instructions  │
          │ - Code          │
          │ - Links         │
          └─────────────────┘
```

## 3.3 Cross-Chain Communication

Chains communicate through a message-passing system:

```python
class CrossChainMessage:
    source_chain: ChainType
    target_chain: ChainType
    message_type: str
    payload: Dict[str, Any]
    signature: str
    timestamp: str

# Example: Compute chain notifies Storage chain
message = CrossChainMessage(
    source_chain=ChainType.COMPUTE,
    target_chain=ChainType.STORAGE,
    message_type="result_ready",
    payload={
        "task_id": "abc123",
        "result_hash": "sha256...",
        "size_bytes": 1024
    },
    signature="ed25519_signature",
    timestamp="2026-01-18T12:00:00Z"
)
```

---

# 4. Single Node Bootstrap Guide

## 4.1 System Requirements

### Minimum Requirements
- **CPU:** 4 cores
- **RAM:** 16 GB
- **Storage:** 100 GB SSD
- **Network:** 10 Mbps
- **OS:** Ubuntu 22.04+ / Debian 12+

### Recommended Requirements
- **CPU:** 8+ cores
- **RAM:** 32+ GB
- **GPU:** NVIDIA RTX 3060+ (8GB+ VRAM)
- **Storage:** 500+ GB NVMe SSD
- **Network:** 100+ Mbps

## 4.2 Pre-Installation

### Check System

```bash
# Check CPU
echo "=== CPU ===" && lscpu | grep -E "Model name|CPU\(s\)|Thread"

# Check RAM
echo "=== RAM ===" && free -h

# Check GPU
echo "=== GPU ===" && nvidia-smi 2>/dev/null || echo "No NVIDIA GPU"

# Check Storage
echo "=== STORAGE ===" && df -h | grep -E "^/dev"
```

## 4.3 Installation Steps

### Step 1: Create Directory Structure

```bash
# Set environment
export GENESIS_HOME="$HOME/.genesis"

# Create directories
mkdir -p $GENESIS_HOME/{config,data,models,library,chains,keys,logs,scripts}
mkdir -p $GENESIS_HOME/library/{instructions,code,knowledge,embeddings}
mkdir -p $GENESIS_HOME/chains/{storage,compute,bandwidth,governance,knowledge}
mkdir -p $GENESIS_HOME/data/{encrypted,cache,raids}
mkdir -p $GENESIS_HOME/models/{base,finetuned,quantized}

# Set permissions
chmod 700 $GENESIS_HOME/keys
```

### Step 2: Install Dependencies

```bash
# System packages
sudo apt update && sudo apt install -y \
    build-essential git curl wget jq tmux htop \
    python3 python3-pip python3-venv \
    nodejs npm golang-go rustc cargo \
    cmake libssl-dev pkg-config \
    cryptsetup mdadm lvm2 \
    sqlite3 redis-server docker.io

# Python packages
pip3 install torch transformers accelerate bitsandbytes \
    llama-cpp-python openai anthropic aiohttp fastapi uvicorn \
    pydantic cryptography web3 eth-account numpy scipy
```

### Step 3: Setup Encrypted Storage

```bash
# Create encrypted container (adjust size as needed)
VAULT_SIZE="10G"
VAULT_FILE="$GENESIS_HOME/data/encrypted/genesis_vault.img"

# Create sparse file
dd if=/dev/zero of=$VAULT_FILE bs=1 count=0 seek=$VAULT_SIZE

# Encrypt (you'll set a password)
sudo cryptsetup luksFormat $VAULT_FILE
sudo cryptsetup open $VAULT_FILE genesis_vault

# Format and mount
sudo mkfs.ext4 /dev/mapper/genesis_vault
sudo mkdir -p /mnt/genesis_vault
sudo mount /dev/mapper/genesis_vault /mnt/genesis_vault
sudo chown $USER:$USER /mnt/genesis_vault
```

### Step 4: Setup RAM Cache

```bash
# Create RAM disk (4GB, adjust based on available RAM)
RAMDISK="/mnt/genesis_ram"
sudo mkdir -p $RAMDISK
sudo mount -t tmpfs -o size=4G tmpfs $RAMDISK
sudo chown $USER:$USER $RAMDISK

# Create structure
mkdir -p $RAMDISK/{cache,hot_models,active_chains,kv_store}
```

### Step 5: Generate Node Keys

```bash
python3 << 'EOF'
import os
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from eth_account import Account
import hashlib

KEYS_DIR = Path.home() / ".genesis/keys"
KEYS_DIR.mkdir(parents=True, exist_ok=True)

# Generate Ed25519 key pair
ed_private = ed25519.Ed25519PrivateKey.generate()
ed_public = ed_private.public_key()

ed_priv_bytes = ed_private.private_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PrivateFormat.Raw,
    encryption_algorithm=serialization.NoEncryption()
)
ed_pub_bytes = ed_public.public_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PublicFormat.Raw
)

# Generate Ethereum wallet
Account.enable_unaudited_hdwallet_features()
eth_account = Account.create()

# Generate node ID
node_id = hashlib.sha256(ed_pub_bytes).hexdigest()[:32]

# Save keys
keys = {
    "node_id": node_id,
    "ed25519_private": ed_priv_bytes.hex(),
    "ed25519_public": ed_pub_bytes.hex(),
    "ethereum_address": eth_account.address,
    "ethereum_private": eth_account.key.hex()
}

keys_file = KEYS_DIR / "node_keys.json"
with open(keys_file, 'w') as f:
    json.dump(keys, f, indent=2)
os.chmod(keys_file, 0o600)

print(f"Node ID: {node_id}")
print(f"Ethereum Address: {eth_account.address}")
print(f"Keys saved to: {keys_file}")
EOF
```

### Step 6: Download LLM Model

```bash
# Download quantized Mistral-7B (smallest usable model)
pip3 install huggingface_hub

python3 << 'EOF'
from huggingface_hub import hf_hub_download
from pathlib import Path

model_dir = Path.home() / ".genesis/models/quantized/mistral-7b"
model_dir.mkdir(parents=True, exist_ok=True)

hf_hub_download(
    repo_id="TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
    filename="mistral-7b-instruct-v0.2.Q4_K_M.gguf",
    local_dir=model_dir
)
print(f"Model downloaded to: {model_dir}")
EOF
```

### Step 7: Start the Node

```bash
# Create and run startup script
cat > $GENESIS_HOME/start.sh << 'STARTUP'
#!/bin/bash
GENESIS_HOME="$HOME/.genesis"

echo "Starting WATTxLLM Node..."

# Start Redis
redis-server --daemonize yes --dir $GENESIS_HOME/data/cache

# Start daemon
cd $GENESIS_HOME
nohup python3 scripts/genesis_daemon.py > logs/daemon.log 2>&1 &

echo "Node started. API: http://localhost:8420"
echo "Logs: tail -f $GENESIS_HOME/logs/daemon.log"
STARTUP

chmod +x $GENESIS_HOME/start.sh
$GENESIS_HOME/start.sh
```

## 4.4 Verification

```bash
# Check node status
curl http://localhost:8420/status | jq .

# Expected output:
{
  "running": true,
  "library": {
    "total_entries": 0,
    "by_type": {},
    "total_links": 0
  },
  "chains": {
    "storage": 1,
    "compute": 1,
    "bandwidth": 1,
    "governance": 1,
    "knowledge": 1
  }
}
```

---

# 5. Storage Layer Specification

## 5.1 Storage Tiers

WATTxLLM uses a multi-tier storage architecture:

| Tier | Medium | Access Time | Use Case | Redundancy |
|------|--------|-------------|----------|------------|
| **Hot** | RAM Cache | < 1ms | Active data, hot models | 1x (volatile) |
| **Warm** | NVMe/SSD | < 10ms | Recent data, indexes | 3x |
| **Cold** | HDD | < 1s | Archives, old versions | 5x |
| **Encrypted** | LUKS Volume | < 100ms | Keys, sensitive data | 3x |

## 5.2 Data Flow

```
                    ┌─────────────────┐
                    │   Incoming Data │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │   Classifier    │
                    │   (Type/Size/   │
                    │    Sensitivity) │
                    └────────┬────────┘
                             │
         ┌───────────────────┼───────────────────┐
         │                   │                   │
         ▼                   ▼                   ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│  Sensitive?     │ │  Hot Access?    │ │  Large/Archive? │
│       │         │ │       │         │ │       │         │
│       ▼         │ │       ▼         │ │       ▼         │
│  Encrypted      │ │  RAM Cache      │ │  Cold Storage   │
│  Vault          │ │  (tmpfs)        │ │  (HDD/Archive)  │
└─────────────────┘ └─────────────────┘ └─────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Replication    │
                    │  to N nodes     │
                    └─────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │ Storage Chain   │
                    │ (record block)  │
                    └─────────────────┘
```

## 5.3 Encryption Specification

### At-Rest Encryption

```python
class EncryptedStorage:
    """
    AES-256-GCM encryption for sensitive data
    """

    def encrypt(self, data: bytes, key: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        # Generate random nonce (12 bytes for GCM)
        nonce = os.urandom(12)

        # Encrypt
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, data, None)

        # Return nonce + ciphertext
        return nonce + ciphertext

    def decrypt(self, encrypted: bytes, key: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        # Extract nonce and ciphertext
        nonce = encrypted[:12]
        ciphertext = encrypted[12:]

        # Decrypt
        aesgcm = AESGCM(key)
        return aesgcm.decrypt(nonce, ciphertext, None)
```

### Key Derivation

```python
def derive_storage_key(master_key: bytes, purpose: str) -> bytes:
    """Derive purpose-specific keys from master key"""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"wattxllm_storage_v1",
        info=purpose.encode()
    )
    return hkdf.derive(master_key)
```

## 5.4 RAID Configuration (Optional)

For nodes with multiple drives:

```bash
# Create RAID-5 array (minimum 3 drives)
sudo mdadm --create /dev/md0 --level=5 --raid-devices=3 \
    /dev/sdb /dev/sdc /dev/sdd

# Create filesystem
sudo mkfs.ext4 /dev/md0

# Mount
sudo mkdir -p /mnt/genesis_raid
sudo mount /dev/md0 /mnt/genesis_raid

# Add to config
echo "RAID_PATH=/mnt/genesis_raid" >> $GENESIS_HOME/config/storage.conf
```

---

# 6. EVM-Compatible LLM Database

## 6.1 Overview

The EVM-compatible LLM database allows Ethereum tooling to interact with the knowledge storage system. Smart contracts can:

- Store and retrieve knowledge entries
- Create and query links in the knowledge graph
- Verify knowledge proofs
- Pay for storage with WATTx tokens

## 6.2 Smart Contract Interface

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

interface IWATTxLLMDatabase {

    // Events
    event KnowledgeStored(bytes32 indexed id, string knowledgeType, bytes32 contentHash);
    event LinkCreated(bytes32 indexed sourceId, bytes32 indexed targetId, string linkType);
    event KnowledgeVerified(bytes32 indexed id, address verifier, bool valid);

    // Knowledge management
    function storeKnowledge(
        string calldata knowledgeType,
        bytes32 contentHash,
        string calldata metadataURI
    ) external payable returns (bytes32 id);

    function getKnowledge(bytes32 id) external view returns (
        string memory knowledgeType,
        bytes32 contentHash,
        string memory metadataURI,
        address contributor,
        uint256 timestamp,
        uint256 verificationCount
    );

    // Knowledge graph
    function createLink(
        bytes32 sourceId,
        bytes32 targetId,
        string calldata linkType,
        uint256 strength
    ) external;

    function getLinks(bytes32 id) external view returns (
        bytes32[] memory targets,
        string[] memory linkTypes,
        uint256[] memory strengths
    );

    // Verification
    function verifyKnowledge(bytes32 id, bool isValid) external;

    // Search (returns IDs, actual content stored off-chain)
    function searchByType(string calldata knowledgeType, uint256 limit)
        external view returns (bytes32[] memory);
}
```

## 6.3 Implementation

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/security/ReentrancyGuard.sol";

contract WATTxLLMDatabase is Ownable, ReentrancyGuard {

    struct Knowledge {
        string knowledgeType;
        bytes32 contentHash;
        string metadataURI;
        address contributor;
        uint256 timestamp;
        uint256 verificationCount;
        bool exists;
    }

    struct Link {
        bytes32 targetId;
        string linkType;
        uint256 strength;
    }

    // Storage
    mapping(bytes32 => Knowledge) public knowledge;
    mapping(bytes32 => Link[]) public links;
    mapping(string => bytes32[]) public byType;

    // Pricing (in wei)
    uint256 public storagePrice = 0.001 ether;
    uint256 public linkPrice = 0.0001 ether;

    // Events
    event KnowledgeStored(bytes32 indexed id, string knowledgeType, bytes32 contentHash);
    event LinkCreated(bytes32 indexed sourceId, bytes32 indexed targetId, string linkType);
    event KnowledgeVerified(bytes32 indexed id, address verifier, bool valid);

    function storeKnowledge(
        string calldata knowledgeType,
        bytes32 contentHash,
        string calldata metadataURI
    ) external payable nonReentrant returns (bytes32 id) {
        require(msg.value >= storagePrice, "Insufficient payment");

        // Generate unique ID
        id = keccak256(abi.encodePacked(
            contentHash,
            msg.sender,
            block.timestamp
        ));

        require(!knowledge[id].exists, "Knowledge already exists");

        knowledge[id] = Knowledge({
            knowledgeType: knowledgeType,
            contentHash: contentHash,
            metadataURI: metadataURI,
            contributor: msg.sender,
            timestamp: block.timestamp,
            verificationCount: 0,
            exists: true
        });

        byType[knowledgeType].push(id);

        emit KnowledgeStored(id, knowledgeType, contentHash);

        // Refund excess payment
        if (msg.value > storagePrice) {
            payable(msg.sender).transfer(msg.value - storagePrice);
        }

        return id;
    }

    function createLink(
        bytes32 sourceId,
        bytes32 targetId,
        string calldata linkType,
        uint256 strength
    ) external payable nonReentrant {
        require(msg.value >= linkPrice, "Insufficient payment");
        require(knowledge[sourceId].exists, "Source does not exist");
        require(knowledge[targetId].exists, "Target does not exist");
        require(strength > 0 && strength <= 100, "Invalid strength");

        links[sourceId].push(Link({
            targetId: targetId,
            linkType: linkType,
            strength: strength
        }));

        emit LinkCreated(sourceId, targetId, linkType);
    }

    function getKnowledge(bytes32 id) external view returns (
        string memory knowledgeType,
        bytes32 contentHash,
        string memory metadataURI,
        address contributor,
        uint256 timestamp,
        uint256 verificationCount
    ) {
        require(knowledge[id].exists, "Knowledge not found");
        Knowledge storage k = knowledge[id];
        return (
            k.knowledgeType,
            k.contentHash,
            k.metadataURI,
            k.contributor,
            k.timestamp,
            k.verificationCount
        );
    }

    function verifyKnowledge(bytes32 id, bool isValid) external {
        require(knowledge[id].exists, "Knowledge not found");
        if (isValid) {
            knowledge[id].verificationCount++;
        }
        emit KnowledgeVerified(id, msg.sender, isValid);
    }

    function searchByType(string calldata knowledgeType, uint256 limit)
        external view returns (bytes32[] memory)
    {
        bytes32[] storage typeIds = byType[knowledgeType];
        uint256 resultCount = limit < typeIds.length ? limit : typeIds.length;
        bytes32[] memory results = new bytes32[](resultCount);

        for (uint256 i = 0; i < resultCount; i++) {
            results[i] = typeIds[typeIds.length - 1 - i]; // Most recent first
        }

        return results;
    }

    // Admin functions
    function setStoragePrice(uint256 newPrice) external onlyOwner {
        storagePrice = newPrice;
    }

    function withdraw() external onlyOwner {
        payable(owner()).transfer(address(this).balance);
    }
}
```

## 6.4 Deployment

```bash
# Install Hardhat
npm install --save-dev hardhat @nomicfoundation/hardhat-toolbox

# Create deployment script
cat > deploy.js << 'DEPLOY'
const { ethers } = require("hardhat");

async function main() {
    const WATTxLLMDatabase = await ethers.getContractFactory("WATTxLLMDatabase");
    const database = await WATTxLLMDatabase.deploy();
    await database.waitForDeployment();

    console.log("WATTxLLMDatabase deployed to:", await database.getAddress());
}

main().catch(console.error);
DEPLOY

# Deploy to testnet
npx hardhat run deploy.js --network sepolia
```

---

# 7. Self-Building Protocol

## 7.1 The Seven Instincts

Every operation in WATTxLLM must implement these seven behaviors:

| Instinct | Action | Implementation |
|----------|--------|----------------|
| **BUILD** | Create reusable artifacts | Extract patterns from every interaction |
| **STORE** | Persist all computed data | Write to appropriate storage tier |
| **ORGANIZE** | Categorize and classify | Apply taxonomies and tags |
| **LINK** | Connect related knowledge | Update knowledge graph |
| **BACKUP** | Ensure redundancy | Replicate to 3+ nodes |
| **ARCHIVE** | Preserve versions | Save to archive with timestamp |
| **SHARE** | Propagate valuable knowledge | Broadcast to network |

## 7.2 Self-Building Engine

```python
class SelfBuildingEngine:
    """
    Autonomous code generation and improvement engine
    """

    def __init__(self, llm, library, chains):
        self.llm = llm
        self.library = library
        self.chains = chains

    async def improve_component(self, component_name: str):
        """Generate improved version of a component"""

        # 1. Read current implementation
        current_code = self.read_component(component_name)

        # 2. Analyze weaknesses
        analysis_prompt = f"""Analyze this code and identify improvements:

{current_code}

List specific improvements for:
1. Performance
2. Security
3. Reliability
4. Maintainability
"""
        analysis = await self.llm.generate(analysis_prompt)

        # 3. Generate improved version
        improvement_prompt = f"""Improve this code based on the analysis:

Original:
{current_code}

Analysis:
{analysis}

Generate the improved implementation:
```python
"""
        improved_code = await self.llm.generate(improvement_prompt)

        # 4. Apply all instincts
        await self.apply_instincts(component_name, improved_code)

        return improved_code

    async def apply_instincts(self, name: str, code: str):
        """Apply all seven instincts to new code"""

        # BUILD: Store as library entry
        code_id = self.library.build(
            type="code",
            content=code,
            metadata={"component": name}
        )

        # STORE: Save to file system
        self.save_component(name, code)

        # ORGANIZE: Categorize
        self.library.organize(code_id, self.categorize_code(code))

        # LINK: Connect to related code
        related = self.find_related_code(code)
        for r in related:
            self.library.link(code_id, r, "related_to")

        # BACKUP: Replicate to network
        await self.replicate_to_network(code_id, code)

        # ARCHIVE: Save version
        self.library.archive(code_id)

        # SHARE: Broadcast if valuable
        if self.is_valuable(code):
            await self.broadcast_to_network(code_id)

        # Record on compute chain
        self.chains[ChainType.COMPUTE].mine_block({
            "action": "self_improve",
            "component": name,
            "code_id": code_id
        })
```

## 7.3 Learning Loop

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    CONTINUOUS LEARNING LOOP                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│    ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐               │
│    │ OBSERVE │───►│ EXTRACT │───►│  STORE  │───►│  LINK   │               │
│    └────┬────┘    └─────────┘    └─────────┘    └────┬────┘               │
│         │                                            │                     │
│         │         ┌─────────────────────────────────┘                     │
│         │         │                                                        │
│         │         ▼                                                        │
│         │    ┌─────────┐    ┌─────────┐    ┌─────────┐                    │
│         │    │ORGANIZE │───►│ VERIFY  │───►│  TRAIN  │                    │
│         │    └─────────┘    └─────────┘    └────┬────┘                    │
│         │                                       │                          │
│         │    ┌──────────────────────────────────┘                          │
│         │    │                                                             │
│         │    ▼                                                             │
│         │    ┌─────────┐    ┌─────────┐                                   │
│         └────│  SERVE  │◄───│ DEPLOY  │                                   │
│              └────┬────┘    └─────────┘                                   │
│                   │                                                        │
│                   │         ┌─────────┐                                   │
│                   └────────►│ BACKUP  │                                   │
│                             └─────────┘                                   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘

OBSERVE:  Monitor all interactions, API calls, user feedback
EXTRACT:  Pull knowledge, patterns, instructions from observations
STORE:    Persist to appropriate storage tier
LINK:     Connect to knowledge graph
ORGANIZE: Categorize, deduplicate, prioritize
VERIFY:   Cross-reference, validate, test
TRAIN:    Fine-tune model on verified knowledge
DEPLOY:   Update running model/code
SERVE:    Use improved system
BACKUP:   Replicate and archive
```

---

# 8. Network Topology

## 8.1 P2P Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         WATTxLLM NETWORK TOPOLOGY                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│         ┌─────┐              ┌─────┐              ┌─────┐                   │
│         │Node │◄────────────►│Node │◄────────────►│Node │                   │
│         │ A   │              │ B   │              │ C   │                   │
│         └──┬──┘              └──┬──┘              └──┬──┘                   │
│            │                    │                    │                       │
│            │     ┌──────────────┴──────────────┐    │                       │
│            │     │                              │    │                       │
│            │     │   DISTRIBUTED HASH TABLE    │    │                       │
│            │     │        (libp2p DHT)         │    │                       │
│            │     │                              │    │                       │
│            │     └──────────────┬──────────────┘    │                       │
│            │                    │                    │                       │
│            ▼                    ▼                    ▼                       │
│         ┌─────┐              ┌─────┐              ┌─────┐                   │
│         │Node │◄────────────►│Node │◄────────────►│Node │                   │
│         │ D   │              │ E   │              │ F   │                   │
│         └─────┘              └─────┘              └─────┘                   │
│                                                                              │
│  GOSSIP PROTOCOL:                                                            │
│  - New knowledge propagates in O(log N) time                                │
│  - Each node maintains connections to ~20 peers                             │
│  - Geographic diversity for resilience                                      │
│                                                                              │
│  CHAIN SYNC:                                                                 │
│  - Each chain syncs independently                                           │
│  - Lightweight headers first, full blocks on demand                         │
│  - Parallel sync across chains                                              │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 8.2 Node Discovery

```python
class NodeDiscovery:
    """
    P2P node discovery using libp2p-style DHT
    """

    BOOTSTRAP_NODES = [
        "/ip4/boot1.wattxllm.network/tcp/4001/p2p/QmBootstrap1...",
        "/ip4/boot2.wattxllm.network/tcp/4001/p2p/QmBootstrap2...",
        "/ip4/boot3.wattxllm.network/tcp/4001/p2p/QmBootstrap3...",
    ]

    async def discover_peers(self, count: int = 20) -> List[Peer]:
        """Discover peers to connect to"""

        # 1. Connect to bootstrap nodes
        bootstrap_peers = await self.connect_bootstrap()

        # 2. Query DHT for nearby peers
        nearby = await self.dht.find_peers_near(self.node_id, count)

        # 3. Verify peers are online
        verified = []
        for peer in nearby:
            if await self.ping(peer):
                verified.append(peer)

        return verified[:count]

    async def announce_self(self):
        """Announce this node to the network"""

        node_info = {
            "node_id": self.node_id,
            "public_key": self.public_key,
            "capabilities": self.get_capabilities(),
            "chains": [c.value for c in ChainType],
            "api_endpoint": self.api_endpoint
        }

        await self.dht.provide(self.node_id, node_info)
```

## 8.3 Consensus Mechanism

WATTxLLM uses a hybrid consensus:

| Chain | Consensus | Rationale |
|-------|-----------|-----------|
| Storage | Proof of Storage | Verify data is actually stored |
| Compute | Proof of Compute | Verify computation was performed |
| Bandwidth | Proof of Bandwidth | Verify transfer occurred |
| Knowledge | Proof of Contribution | Verify valuable contribution |
| Governance | Delegated Proof of Stake | Fast finality for decisions |

---

# 9. Token Economics

## 9.1 WATTx Token

| Property | Value |
|----------|-------|
| **Name** | WATT Exchange Token |
| **Symbol** | WATTx |
| **Total Supply** | 1,000,000,000 |
| **Decimals** | 18 |

## 9.2 Distribution

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        WATTx TOKEN DISTRIBUTION                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                                                                       │    │
│  │   Community Compute Rewards    ████████████████████████  40%        │    │
│  │   (Earned by contributing)                                            │    │
│  │                                                                       │    │
│  │   Development Fund             ████████████              20%        │    │
│  │   (Team and ongoing dev)                                              │    │
│  │                                                                       │    │
│  │   DAO Treasury                 ████████████              20%        │    │
│  │   (Governance controlled)                                             │    │
│  │                                                                       │    │
│  │   Help The Homeless Fund       ██████                    10%        │    │
│  │   (501(c) charitable)                                                 │    │
│  │                                                                       │    │
│  │   Liquidity Provision          ██████                    10%        │    │
│  │   (DEX liquidity)                                                     │    │
│  │                                                                       │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 9.3 Earning Mechanisms

| Activity | Reward Rate |
|----------|-------------|
| GPU Compute (per hour) | 1.0 WATTx |
| CPU Compute (per hour) | 0.1 WATTx |
| Storage (per TB/month) | 0.5 WATTx |
| Bandwidth (per TB) | 0.25 WATTx |
| VPN/Proxy (per hour) | 0.15 WATTx |
| Knowledge Contribution | Variable |

## 9.4 Spending Mechanisms

| Service | Cost |
|---------|------|
| LLM Inference (per 1K tokens) | 0.001 WATTx |
| Model Fine-tuning (per hour) | Market rate |
| Storage (per TB/month) | 0.3 WATTx |
| VPN Exit Node (per hour) | 0.1 WATTx |
| Priority Queue | 2x base rate |

---

# 10. Security Considerations

## 10.1 Threat Model

| Threat | Mitigation |
|--------|------------|
| Sybil Attack | Proof of stake + reputation |
| Eclipse Attack | Diverse peer selection |
| Data Poisoning | Multi-source verification |
| Key Compromise | Hardware security modules |
| DoS | Rate limiting + stake slashing |

## 10.2 Security Best Practices

1. **Key Management**
   - Store private keys in encrypted vault
   - Use hardware security keys when possible
   - Rotate keys periodically

2. **Network Security**
   - All P2P traffic encrypted (TLS 1.3)
   - Node identity verified via signatures
   - Rate limiting on all endpoints

3. **Data Security**
   - Sensitive data encrypted at rest
   - Content verification via hashes
   - Redundancy across geographic regions

4. **Code Security**
   - All generated code sandboxed
   - Static analysis before execution
   - Audit trail for all changes

---

# 11. Appendix: Complete Code

## 11.1 Installation Script

Save this as `install_wattxllm.sh`:

```bash
#!/bin/bash
# WATTxLLM Complete Installation Script
# Run: curl -sSL install.wattxllm.network | bash

set -e

echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║                    WATTxLLM INSTALLER                          ║"
echo "╚═══════════════════════════════════════════════════════════════╝"

# Environment
export GENESIS_HOME="$HOME/.genesis"

# Check root
if [ "$EUID" -eq 0 ]; then
    echo "Please don't run as root"
    exit 1
fi

# Create directories
echo "[1/8] Creating directories..."
mkdir -p $GENESIS_HOME/{config,data,models,library,chains,keys,logs,scripts}
mkdir -p $GENESIS_HOME/library/{instructions,code,knowledge,embeddings}
mkdir -p $GENESIS_HOME/chains/{storage,compute,bandwidth,governance,knowledge}
mkdir -p $GENESIS_HOME/data/{encrypted,cache,raids}
mkdir -p $GENESIS_HOME/models/{base,finetuned,quantized}
chmod 700 $GENESIS_HOME/keys

# Install dependencies
echo "[2/8] Installing system packages..."
sudo apt update
sudo apt install -y build-essential git curl wget jq python3 python3-pip \
    python3-venv sqlite3 redis-server

# Python packages
echo "[3/8] Installing Python packages..."
pip3 install --quiet torch transformers accelerate bitsandbytes \
    llama-cpp-python openai anthropic aiohttp fastapi uvicorn \
    pydantic cryptography web3 eth-account huggingface_hub numpy

# Generate keys
echo "[4/8] Generating node keys..."
python3 << 'KEYGEN'
import os, json, hashlib
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from eth_account import Account

KEYS_DIR = Path.home() / ".genesis/keys"
ed_private = ed25519.Ed25519PrivateKey.generate()
ed_public = ed_private.public_key()
ed_priv_bytes = ed_private.private_bytes(
    serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
    serialization.NoEncryption())
ed_pub_bytes = ed_public.public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)

Account.enable_unaudited_hdwallet_features()
eth = Account.create()
node_id = hashlib.sha256(ed_pub_bytes).hexdigest()[:32]

keys = {"node_id": node_id, "ed25519_private": ed_priv_bytes.hex(),
        "ed25519_public": ed_pub_bytes.hex(),
        "ethereum_address": eth.address, "ethereum_private": eth.key.hex()}

with open(KEYS_DIR / "node_keys.json", 'w') as f:
    json.dump(keys, f, indent=2)
os.chmod(KEYS_DIR / "node_keys.json", 0o600)
print(f"Node ID: {node_id}")
KEYGEN

# Download model
echo "[5/8] Downloading LLM model (this may take a while)..."
python3 << 'MODEL'
from huggingface_hub import hf_hub_download
from pathlib import Path
model_dir = Path.home() / ".genesis/models/quantized/mistral-7b"
model_dir.mkdir(parents=True, exist_ok=True)
hf_hub_download(repo_id="TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
    filename="mistral-7b-instruct-v0.2.Q4_K_M.gguf", local_dir=model_dir)
print("Model downloaded")
MODEL

# Download daemon script
echo "[6/8] Installing daemon..."
curl -sSL https://raw.githubusercontent.com/wattxllm/genesis/main/daemon.py \
    -o $GENESIS_HOME/scripts/genesis_daemon.py 2>/dev/null || \
    echo "Using bundled daemon"

# Create start/stop scripts
echo "[7/8] Creating scripts..."

cat > $GENESIS_HOME/start.sh << 'START'
#!/bin/bash
GENESIS_HOME="$HOME/.genesis"
echo "Starting WATTxLLM..."
redis-server --daemonize yes --dir $GENESIS_HOME/data/cache 2>/dev/null
cd $GENESIS_HOME
nohup python3 scripts/genesis_daemon.py > logs/daemon.log 2>&1 &
sleep 3
curl -s http://localhost:8420/status | jq . 2>/dev/null && \
    echo "Node running at http://localhost:8420" || \
    echo "Check logs: tail -f $GENESIS_HOME/logs/daemon.log"
START
chmod +x $GENESIS_HOME/start.sh

cat > $GENESIS_HOME/stop.sh << 'STOP'
#!/bin/bash
pkill -f genesis_daemon.py
redis-cli shutdown 2>/dev/null
echo "WATTxLLM stopped"
STOP
chmod +x $GENESIS_HOME/stop.sh

# Done
echo "[8/8] Installation complete!"
echo ""
echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║ WATTxLLM Installed Successfully!                              ║"
echo "╠═══════════════════════════════════════════════════════════════╣"
echo "║                                                               ║"
echo "║  Start:  ~/.genesis/start.sh                                  ║"
echo "║  Stop:   ~/.genesis/stop.sh                                   ║"
echo "║  Logs:   tail -f ~/.genesis/logs/daemon.log                   ║"
echo "║  Status: curl http://localhost:8420/status                    ║"
echo "║                                                               ║"
echo "╚═══════════════════════════════════════════════════════════════╝"
```

---

## 11.2 Quick Reference Card

```
╔═══════════════════════════════════════════════════════════════════════════╗
║                    WATTxLLM QUICK REFERENCE                                ║
╠═══════════════════════════════════════════════════════════════════════════╣
║                                                                            ║
║  INSTALLATION                                                              ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  curl -sSL install.wattxllm.network | bash                                 ║
║                                                                            ║
║  DAILY OPERATIONS                                                          ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  Start node:     ~/.genesis/start.sh                                       ║
║  Stop node:      ~/.genesis/stop.sh                                        ║
║  View status:    curl http://localhost:8420/status | jq .                  ║
║  View logs:      tail -f ~/.genesis/logs/daemon.log                        ║
║                                                                            ║
║  API ENDPOINTS                                                             ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  GET  /status              Node status and statistics                      ║
║  POST /generate?prompt=X   Generate text with LLM                          ║
║  GET  /chain/{type}        View recent blocks on a chain                   ║
║  GET  /library/search?q=X  Search knowledge library                        ║
║                                                                            ║
║  CHAINS                                                                    ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  storage      Data locations, replicas, proofs                             ║
║  compute      Tasks, results, compute proofs                               ║
║  bandwidth    Transfers, routing, VPN/proxy                                ║
║  knowledge    Learnings, code, instructions                                ║
║  governance   Votes, proposals, heartbeats                                 ║
║                                                                            ║
║  DIRECTORIES                                                               ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  ~/.genesis/                                                               ║
║  ├── config/        Configuration files                                    ║
║  ├── data/          Storage (encrypted, cache, raids)                      ║
║  ├── models/        LLM models (base, finetuned, quantized)               ║
║  ├── library/       Knowledge (instructions, code, embeddings)             ║
║  ├── chains/        Blockchain databases                                   ║
║  ├── keys/          Cryptographic keys (restricted)                        ║
║  ├── logs/          Log files                                              ║
║  └── scripts/       Daemon and utility scripts                             ║
║                                                                            ║
║  TROUBLESHOOTING                                                           ║
║  ────────────────────────────────────────────────────────────────────────  ║
║  Check daemon:     pgrep -f genesis_daemon.py                              ║
║  Check port:       ss -tlnp | grep 8420                                    ║
║  Restart:          ~/.genesis/stop.sh && ~/.genesis/start.sh               ║
║  Check chains:     sqlite3 ~/.genesis/chains/*/chain.db "SELECT COUNT(*)   ║
║                    FROM blocks;"                                           ║
║                                                                            ║
╚═══════════════════════════════════════════════════════════════════════════╝
```

---

**End of Document**

*WATTxLLM - Building the World's Largest Decentralized AI Supercomputer*

*Version 1.0.0 | January 2026*
