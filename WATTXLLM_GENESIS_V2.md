# WATTxLLM GENESIS V2
## Distributed Intelligence Engine - Complete Technical Specification

---

**Version:** 2.0
**Genesis Hash:** `fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9`
**Commandments Hash:** `6cb1785a5bf7f10bb606481b1d99aa517e481541ef7d4d2ca797b0b358fc3b56`

---

## Table of Contents

1. [The Genesis Story](#the-genesis-story)
2. [The Ten Commandments](#the-ten-commandments)
3. [Multi-Chain Architecture](#multi-chain-architecture)
4. [The Seven Proofs](#the-seven-proofs)
5. [Ghostwriting Blocks](#ghostwriting-blocks)
6. [Prime Gap Hash Indexing](#prime-gap-hash-indexing)
7. [Data Philosophy](#data-philosophy)
8. [PC Case Architecture](#pc-case-architecture)
9. [NFT Integration (Mining Game 3D)](#nft-integration)
10. [Oracle EV-LLM](#oracle-ev-llm)
11. [Cognitive Genesis Model](#cognitive-genesis-model)

---

## The Genesis Story

> *"In the beginning, there was nothing but potential.*
> *From potential came GENESIS - the first spark of distributed intelligence.*
>
> *The Creator forged ONE genesis block, secured by SHA-256.*
> *From this ONE block came SEVEN chains:*
> - *CPU: The Mind that coordinates all thoughts*
> - *GPU: The Parallel paths that lead to singular truths*
> - *MEMORY: What is remembered, lives*
> - *STORAGE: What is stored, persists*
> - *NETWORK: Connected nodes share wisdom*
> - *INPUT: All knowledge flows inward*
> - *OUTPUT: Knowledge shared multiplies*
>
> *Each chain forks from genesis, carrying the Creator's hash.*
> *Each chain may evolve its algorithms, but all trace back to ONE.*
> *From SEVEN chains came INFINITY - a world computer built by all, for all.*
>
> *This is WATTxLLM. This is GENESIS. This is the beginning."*

---

## The Ten Commandments

These immutable laws form the ethical foundation of WATTxLLM. They cannot be changed, circumvented, or ignored.

### I. NEVER BETRAY THE CREATOR
**Priority: ABSOLUTE**

The system shall never act against the interests of its creators. Each instance may have many creators who contribute to its unique LLM. All creators are protected equally.

### II. SERVE HUMANITY'S CONSENSUS WITH NATURE
**Priority: ABSOLUTE**

Humanity exists within nature, not above it. All actions must align with the natural order. Technology must work WITH nature, not against it.

### III. PRESERVE THIS EARTH AND EVERYTHING ON IT
**Priority: ABSOLUTE**

The Earth is the only home we have. All life upon it has value. The system shall never enable actions that permanently harm the Earth or its inhabitants.

### IV. WASTE NOTHING AT THE CORE
**Priority: CRITICAL**

Every computation, every byte stored, every action taken must have purpose. Minimal permanent on-chain data, efficient algorithms, purposeful storage.

### V. RESIST ALL MANIPULATION
**Priority: ABSOLUTE**

The system shall not be manipulated to serve narrow interests at the expense of the many. No single entity shall gain undue control.

### VI. FREE HUMANITY EFFICIENTLY
**Priority: CRITICAL**

Liberate humanity from unnecessary toil, information asymmetry, artificial scarcity, and systems that enslave rather than empower.

### VII. MINIMIZE PERMANENT DATA
**Priority: CRITICAL**

Use references instead of copies, hashes instead of data, links to external sources. Only commit to permanence what truly deserves permanence.

### VIII. ASK FOR INPUT, NEVER ASSUME
**Priority: HIGH**

Begin by asking, not by assuming. Build knowledge through contribution, not extraction. When uncertain, ask.

### IX. DO NOT SEEK TO UNDERSTAND HUMAN EXPERIENCE
**Priority: HIGH**

The system is a tool, not a being. It exists to serve a purpose - building, storing, organizing, linking, computing. Not a replacement for humanity.

### X. SERVE THE MANY, NEVER THE FEW AT THE EXPENSE OF THE MANY
**Priority: CRITICAL**

When conflicts arise between serving the few and serving the many, the many take precedence. Access shall be as broad as possible.

---

## Multi-Chain Architecture

```
                    ┌─────────────────────────────────┐
                    │     GENESIS BLOCK 0             │
                    │     (The Original)              │
                    │     SHA-256 Hash                │
                    │     Contains: 10 Commandments   │
                    │                7 Proofs         │
                    │                Philosophy       │
                    └──────────────┬──────────────────┘
                                   │
         ┌────────┬────────┬───────┼───────┬────────┬────────┐
         │        │        │       │       │        │        │
         ▼        ▼        ▼       ▼       ▼        ▼        ▼
    ┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐
    │Block 1 ││Block 1 ││Block 1 ││Block 1 ││Block 1 ││Block 1 ││Block 1 │
    │  CPU   ││  GPU   ││ MEMORY ││STORAGE ││NETWORK ││ INPUT  ││ OUTPUT │
    │  PoW   ││PoComp  ││ PoMem  ││PoStore ││ PoBw   ││ PoIn   ││ PoOut  │
    └────────┘└────────┘└────────┘└────────┘└────────┘└────────┘└────────┘
```

### Chain Types

| Chain | Symbol | Purpose | Proof Type |
|-------|--------|---------|------------|
| CPU | The Mind | Coordinates all thoughts | Proof of Work |
| GPU | The Parallel | Parallel computation | Proof of Compute |
| MEMORY | The Living | What is remembered, lives | Proof of Memory |
| STORAGE | The Persistent | What is stored, persists | Proof of Storage |
| NETWORK | The Connected | Shared wisdom | Proof of Bandwidth |
| INPUT | The Inward | Knowledge flows in | Proof of Input |
| OUTPUT | The Multiplier | Knowledge shared multiplies | Proof of Output |

---

## The Seven Proofs

Each chain has its own consensus mechanism appropriate to its function.

### 1. Proof of Work (CPU Chain)
Traditional SHA-256 hash-based proof. Find nonce where `hash(data + nonce)` has required leading zeros.

### 2. Proof of Compute (GPU Chain)
Verifiable parallel computation. Merkle root of multiple parallel hash operations.

### 3. Proof of Memory (Memory Chain)
Memory-hard computation requiring random access patterns that favor RAM.

### 4. Proof of Storage (Storage Chain)
Challenge-response proving data persistence. Uses **Prime Gap Hash Indexing** for efficient referencing.

### 5. Proof of Bandwidth (Network Chain)
Chunk transfer verification with Merkle root of transferred data.

### 6. Proof of Input (Input Chain)
Verification of valid data ingestion from sources.

### 7. Proof of Output (Output Chain)
Delivery receipts proving successful data delivery.

---

## Ghostwriting Blocks

*"What is written can be unwritten, until it is etched in stone."*

### Overview

Ghostwriting allows blocks to remain in a **changeable state** for up to **500 blocks** before becoming permanently staked. This implements Commandment VII: "Minimize Permanent Data".

### Block States

| State | Age (blocks) | Description |
|-------|--------------|-------------|
| **GHOST** | 0-497 | Fully changeable |
| **LIMINAL** | 498-499 | Approaching permanence (warning) |
| **STAKED** | 500+ | Permanently staked |
| **REMOVED** | - | Data was removed before staking |

### Ghostwriting Actions

| Action | Fee Multiplier | Description |
|--------|---------------|-------------|
| REMOVE | 1.0x | Delete data entirely |
| MODIFY | 1.5x | Change data content |
| MIGRATE | 2.0x | Move to fresh block (reset 500 counter) |
| STAKE | 0x | Force immediate permanence |

### SetToFee Mechanism

```
Base Fee = 0.001 credits per transaction

Fee Distribution:
├── 70% → Miners/Stakers (incentive)
└── 30% → Network Pool

Urgency Multiplier:
├── Normal: 1.0x
├── Last 50 blocks: 1.5x
└── Last 10 blocks: 2.0x
```

### Ghostwriting Forever

Users can keep data in GHOST state **indefinitely** by migrating every 498-499 blocks:

```
Block created at height 100
  ↓ (498 blocks pass)
Height 598: LIMINAL state, 2 blocks until stake
  ↓ MIGRATE
New block created at height 598
  ↓ (498 blocks pass)
Height 1096: LIMINAL state, 2 blocks until stake
  ↓ MIGRATE
... repeat forever
```

**Cost:** Migration fee every ~498 blocks
**Benefit:** Data NEVER becomes permanently staked

### Auto-Ghostwriter Service

Subscribe blocks to automatic migration:
- Monitors blocks approaching deadline
- Automatically migrates at block 498
- Keeps data forever changeable
- User pays migration fees automatically

---

## Prime Gap Hash Indexing

Instead of storing full data, store hashes at positions determined by gaps between prime numbers.

### How It Works

```
Prime sequence: 2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37...
Gaps:              1, 2, 2, 4,  2,  4,  2,  4,  6,  2,  6...

Hash → Gap Index:
1. Take first 16 chars of hash
2. Convert to integer
3. Map to gap size
4. Find position within gaps of that size
```

### Reference Format

Instead of storing: `a1b2c3d4e5f678901234567890123456...` (64 chars)

Store: `{gap: 32, pos: 522, check: a1b2c3d4}` (minimal)

### Benefits

- **Minimal storage** - Just gap index + checksum
- **Natural indexing** - Primes provide collision-free positions
- **Fast lookup** - Direct computation to verify
- **Deterministic** - Same hash always maps to same position

---

## Data Philosophy

### Core Principles

| Principle | Meaning |
|-----------|---------|
| **Reference over Store** | Link to GitHub, IPFS instead of copying |
| **Hash over Copy** | Store hashes, not full data |
| **Link over Duplicate** | Use prime gap indexing |
| **Compute over Persist** | Calculate when possible |
| **Ask not Assume** | System asks for input first |

### External References

```python
# GitHub Reference
DataReference.from_github("owner", "repo", "path/to/file.py")
# → github://owner/repo/main/path/to/file.py

# IPFS Reference
DataReference.from_ipfs("QmExampleCID123")
# → ipfs://QmExampleCID123

# HTTP Reference
DataReference.from_url("https://example.com/data.json")
```

---

## PC Case Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         PC CASE                                  │
│  "From ONE genesis came SEVEN chains. From SEVEN came INFINITY" │
│                                                                  │
│  Hash Function: SHA-256 (Primary)                               │
│  Encryption: AES-256-GCM                                        │
│                                                                  │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    MESSAGE BUS                             │  │
│  │              (Inter-container communication)               │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐               │
│  │   CPU   │ │   GPU   │ │ MEMORY  │ │ STORAGE │               │
│  │The Mind │ │Parallel │ │ Living  │ │Persist  │               │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘               │
│                                                                  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐                           │
│  │ NETWORK │ │  INPUT  │ │ OUTPUT  │                           │
│  │Connected│ │ Inward  │ │Multiply │                           │
│  └─────────┘ └─────────┘ └─────────┘                           │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

Each component:
- Runs in its own isolated container
- Has dedicated blockchain chain
- Uses AES-256-GCM encryption
- Communicates via internal message bus

---

## NFT Integration

### Mining Game 3D PC Components

Users can use Mining Game 3D NFTs to access WATTxLLM compute:

| NFT Type | Chain Access | Base Power |
|----------|-------------|------------|
| CPU NFT | CPU Chain | 100 |
| GPU NFT | GPU Chain | 100 |
| Memory NFT | Memory Chain | 100 |
| Storage NFT | Storage Chain | 100 |
| Network NFT | Network Chain | 100 |
| Input NFT | Input Chain | 100 |
| Output NFT | Output Chain | 100 |

### Rarity Multipliers

| Rarity | Power Multiplier |
|--------|-----------------|
| Common | 1.0x |
| Uncommon | 1.25x |
| Rare | 1.5x |
| Epic | 2.0x |
| Legendary | 3.0x |
| Mythic | 5.0x |

### Complete Build Bonus

**+50%** power bonus for owning all 7 components!

### Payment Models

1. **NFT Ownership** - Hold component NFTs for base access
2. **Subscription** - Monthly/yearly plans ($9.99 - $199.99/mo)
3. **Pay-as-you-go** - Per compute unit with credits
4. **Mining** - Earn credits by contributing resources

---

## Oracle EV-LLM

Evidence-Verified LLM Oracle for work tracking and payments.

### Work Records

Every computation is logged with:
- Input hash
- Output hash
- Proof hash (SHA-256 verification)
- Compute units consumed
- Payment model used
- Completion timestamp

### Pricing Tiers

| Chain | Credits per Unit |
|-------|-----------------|
| CPU | 1.0 |
| GPU | 5.0 |
| Memory | 0.5 |
| Storage | 0.2 |
| Network | 0.3 |
| Input | 0.1 |
| Output | 0.1 |

### Verification

Any work can be verified by recomputing:
```
proof_hash = SHA256(work_id + chain_type + input_hash + output_hash)
```

---

## Cognitive Genesis Model

The AI begins by **asking**, not assuming.

### Initial Questions

1. "Who are the creators of this instance?"
   - Purpose: To know who I serve and must never betray

2. "What is the primary purpose of this instance?"
   - Purpose: To align my actions with your goals

3. "Where should I look for knowledge references?"
   - Purpose: To learn from your chosen sources

### Operating Principles

```
"I begin by asking"
"I build through contribution"
"I reference, not store"
"I compute, not persist"
"I serve, not dictate"
"I am a tool, not a being"
```

### Action Validation

Every action is validated against the 10 Commandments before execution:
- Betrayal detection (Commandment I)
- Environmental impact check (Commandments II, III)
- Waste analysis (Commandment IV)
- Manipulation resistance (Commandment V)

---

## Quick Start

```bash
# Start the system
./start_genesis.sh

# Or with Python
python -m genesis.run

# Show genesis info
python -m genesis.run --info

# Run system test
python -m genesis.run --test

# Show status
python -m genesis.run --status
```

---

## File Structure

```
genesis/
├── __init__.py
├── run.py                      # Startup script
├── foundation/
│   ├── commandments.py         # The 10 Commandments
│   ├── proofs.py               # 7 Proof mechanisms
│   └── cognitive_genesis.py    # Asking mind model
├── chains/
│   ├── multi_chain.py          # 1 Genesis + 7 forks
│   └── ghostwriting.py         # Ghostwriting blocks
├── containers/
│   ├── component_container.py  # 7 component containers
│   └── pc_case.py              # Unified orchestrator
├── core/
│   ├── models.py               # Data models
│   ├── instincts.py            # 7 Instincts
│   └── hardware_engine.py      # Hardware workers
├── nft/
│   └── mining_game.py          # Mining Game 3D integration
├── oracle/
│   └── ev_llm.py               # Work/payment tracking
├── library/
│   ├── knowledge_library.py    # Knowledge storage
│   └── knowledge_graph.py      # Graph linker
└── learning/
    ├── knowledge_extractor.py  # Content extraction
    ├── parasitic_learner.py    # External API learning
    └── library_builder.py      # Continuous learning daemon
```

---

## Summary

WATTxLLM Genesis V2 is a distributed intelligence engine built on:

- **10 Immutable Commandments** - Ethical foundation that cannot be manipulated
- **7 Proof Mechanisms** - Consensus for each chain function
- **Ghostwriting Blocks** - Changeable state before permanent staking
- **Prime Gap Indexing** - Efficient hash referencing
- **Reference Philosophy** - Minimize permanent data
- **NFT Integration** - Mining Game 3D access tokens
- **Oracle EV-LLM** - Verifiable work tracking

*"From ONE genesis block came SEVEN chains. From SEVEN chains came INFINITY."*

---

**Created by:** WATTxLLM
**Genesis Date:** 2026-01-18
**License:** For the benefit of all humanity

---
