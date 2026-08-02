# WATTxLLM Multi-Chain Integration Plan

## Fork Strategy: GHOST + WATTx Genesis

```
ORIGINAL WATTx GENESIS (Jan-03-2026 NYT headline - Norway)
    │
    ├──► WATTxLLM GENESIS CHAIN (Control/Governance)
    │           │
    │           ├──► CPU Chain (The Mind)
    │           ├──► GPU Chain (The Parallel)
    │           ├──► MEMORY Chain (The Living)
    │           ├──► STORAGE Chain (The Persistent)
    │           ├──► NETWORK Chain (The Connected)
    │           ├──► INPUT Chain (The Inward)
    │           └──► OUTPUT Chain (The Multiplier)
    │
    └──► GHOST MAINNET BRIDGE (Privacy Layer)
                │
                ├──► RingCT for transaction privacy
                ├──► View Keys per LLM instance
                └──► PoS for payment settlements
```

## Privacy Architecture: View Key Per Instance

### How It Works

1. **LLM Instance Creation**:
   - Generate unique view key pair (public + private)
   - Public view key shared with authorized parties
   - Private view key held by instance owner

2. **Data Encryption Flow**:
   ```
   User Data → AES-256-GCM (existing) → RingCT Commitment → Chain Storage
                     │
                     └── Key derived from view key + chain type
   ```

3. **Cross-User Data Sharing**:
   - Without view key: See encrypted blob only
   - With view key: Decrypt and verify transaction amounts/data
   - Ring signatures hide which user sent data

## Hardware Resource Sharing & Payment System

### Provider Registration

```python
# Provider registers hardware on NETWORK chain
{
    "action": "register_provider",
    "payload": {
        "provider_id": "...",
        "ghost_address": "...",  # For payments
        "hardware": {
            "cpu_cores": 16,
            "gpu_vram_gb": 24,
            "memory_gb": 64,
            "storage_tb": 2,
            "bandwidth_mbps": 1000
        },
        "pricing": {
            "cpu_per_hour": 0.001,    # GHOST tokens
            "gpu_per_hour": 0.01,
            "memory_per_gb_hour": 0.0001,
            "storage_per_gb_month": 0.0001,
            "bandwidth_per_gb": 0.00001
        },
        "availability_hours": [0, 24],  # 24/7
        "min_stake": 100  # GHOST tokens staked
    }
}
```

### Usage Metering

```python
# Recorded on respective chains with RingCT amounts
{
    "action": "usage_record",
    "payload": {
        "session_id": "...",
        "provider_id": "...",
        "consumer_id": "...",  # Hidden via ring signature
        "chain_type": "gpu",
        "units_consumed": 3.5,  # Hours, hidden via RingCT
        "amount_due": "...",    # Pedersen commitment
        "timestamp_start": "...",
        "timestamp_end": "..."
    }
}
```

### Payment Settlement (via GHOST Bridge)

1. Usage records accumulated per epoch (1 hour)
2. Bulletproof aggregation of all payments
3. Single GHOST transaction settles all providers
4. Provider can verify their payment with view key
5. Consumers remain anonymous (ring signatures)

## GHOST Integration Points

### Source Code to Integrate

From `github.com/ghost-coin/ghost-core`:

| Component | Path | Purpose |
|-----------|------|---------|
| RingCT | `src/ringct/` | Amount hiding |
| Bulletproofs | `src/secp256k1-zkp/` | Zero-knowledge proofs |
| Stealth Addresses | `src/key/stealth*` | Receiver privacy |
| PoS Consensus | `src/pos/` | Staking validation |
| HD Wallets | `src/wallet/` | View key derivation |

### Bridge Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    WATTxLLM Node                        │
│                                                         │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐ │
│  │ Genesis     │    │ 7 Chain     │    │ GHOST       │ │
│  │ Controller  │───►│ Managers    │───►│ Bridge      │ │
│  └─────────────┘    └─────────────┘    └──────┬──────┘ │
│                                               │        │
└───────────────────────────────────────────────┼────────┘
                                                │
                                                ▼
                                    ┌───────────────────┐
                                    │  GHOST Mainnet    │
                                    │  (Payment Layer)  │
                                    └───────────────────┘
```

## Implementation Phases

### Phase 1: Core Multi-Chain (Current)
- [x] 7 chains with shared genesis
- [x] SQLite storage per chain
- [x] Call logging utility
- [ ] Find original WATTx genesis hash

### Phase 2: Privacy Layer
- [ ] Port GHOST RingCT to Python (or use C++ bindings)
- [ ] Implement view key generation per instance
- [ ] Add encryption layer to BlockData
- [ ] Create key management system

### Phase 3: Hardware Marketplace
- [ ] Provider registration on NETWORK chain
- [ ] Resource metering on each chain type
- [ ] Usage aggregation system
- [ ] GHOST bridge for payments

### Phase 4: GHOST Fork (Future)
- [ ] Fork GHOST mainnet
- [ ] Integrate WATTx genesis as anchor
- [ ] Custom consensus for AI compute verification
- [ ] Native multi-chain support in core

## Storage Optimization (For Limited Space)

Since you're low on storage:

1. **Reference Over Store**: Hash data, store on provider nodes
2. **Pruning**: Implement ghostwriting window (500 blocks)
3. **IPFS/Filecoin**: Offload large model weights
4. **Tiered Storage**:
   - Hot: Local SSD (recent blocks)
   - Warm: Provider network (older blocks)
   - Cold: GHOST mainnet anchors only

## Useful Concepts from Amadeus

While their code isn't available, these ideas are worth adopting:

1. **Useful Proof of Work**: Mining = AI training contribution
2. **No-Code Agent Deployment**: Democratize LLM access
3. **Fast Finality**: Target sub-second for real-time AI

## REMINDER: Find Original WATTx Genesis

**Action Required**: Locate the genesis hash from the original WATTx blockchain:

- Date: January 3, 2026
- Encoded message: NYT headline about Norway
- Topic: "Being on top of the world"

This hash will anchor the new fork and maintain provenance from the original chain.
