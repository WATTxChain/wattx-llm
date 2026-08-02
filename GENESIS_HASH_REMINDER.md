# REMINDER: Find Original WATTx Genesis Hash

## What You Need to Find

The original WATTx blockchain genesis block hash that contains an encoded message from:

- **Date**: January 3, 2026 (Jan-03-2026)
- **Source**: New York Times headline
- **Topic**: Norway - "being on top of the world"

## Why This Matters

This genesis hash will serve as the cryptographic anchor for forking WATTxLLM from the original WATTx blockchain, maintaining provenance even though:
- The original chain data was lost
- All peers were disconnected after the update
- The blockchain itself no longer has active nodes

## Where to Look

1. **Old backups**: Check for any `chain.db`, `wallet.dat`, or similar files
2. **Email/notes**: Any record of the genesis hash when you first created it
3. **Browser history**: If you ever looked up the hash online
4. **Old devices**: Previous laptops, phones, or cloud backups
5. **NYT Archives**: Find the exact headline to reconstruct if needed

## NYT Headline Search

If you need to reconstruct, search for:
- NYT January 3, 2026
- Norway headlines
- "Top of the world" references
- Arctic/Nordic news from that date

## How It Will Be Used

```python
# In genesis/chains/multi_chain.py
ORIGINAL_WATTX_GENESIS = {
    "version": 1,
    "timestamp": "2026-01-03T00:00:00Z",
    "nyt_headline": "...",  # The Norway headline
    "message": "...",
    "original_hash": "..."  # THE HASH YOU NEED TO FIND
}

# Fork point
WATTX_LLM_FORK = {
    "parent_genesis": ORIGINAL_WATTX_GENESIS["original_hash"],
    "fork_timestamp": "2026-01-18T00:00:00Z",
    # ... current genesis config
}
```

## Status

- [ ] Find the original genesis hash
- [ ] Verify the NYT headline encoding
- [ ] Update `multi_chain.py` with fork reference
- [ ] Test chain validation with parent reference
