#!/usr/bin/env python3
"""
Chain Monitor - Real-time monitoring for a single Genesis chain
Usage: python chain_monitor.py <chain_type>
Environment: GENESIS_HOME - path to genesis data directory (default: ~/.genesis)

X25X Fork: Each chain uses optimized algorithm profile
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from genesis.chains.multi_chain import MultiChainManager, ChainType, GENESIS_HASH

# X25X Integration
try:
    from genesis.chains.x25x_proof import (
        X25XProofEngine,
        CHAIN_PROFILES,
        X25X_VERSION,
    )
    X25X_AVAILABLE = True
except ImportError:
    X25X_AVAILABLE = False
    X25X_VERSION = "N/A"

# Get genesis home from environment or use default
GENESIS_HOME = os.environ.get('GENESIS_HOME', os.path.expanduser('~/.genesis'))

CHAIN_COLORS = {
    "cpu": "\033[94m",      # Blue
    "gpu": "\033[92m",      # Green
    "memory": "\033[93m",   # Yellow
    "storage": "\033[95m",  # Magenta
    "network": "\033[96m",  # Cyan
    "input": "\033[91m",    # Red
    "output": "\033[97m",   # White
}
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"


def print_header(chain_type: str, chain_info: dict, x25x_profile: dict = None):
    color = CHAIN_COLORS.get(chain_type, "")
    print(f"\033[2J\033[H")  # Clear screen
    print(f"{color}{BOLD}")
    print("=" * 70)
    if x25x_profile:
        print(f"  {x25x_profile['name']}")
    else:
        print(f"  {chain_type.upper()} CHAIN - {chain_info['symbol']}")
    print(f"  {chain_info['name']}")
    print("=" * 70)
    print(f"{RESET}")
    print(f"  Purpose: {chain_info['purpose']}")
    print(f"  Message: \"{chain_info['message']}\"")

    # X25X Algorithm info
    if x25x_profile:
        print()
        print(f"  {color}{BOLD}X25X Algorithm Profile:{RESET}")
        print(f"  {DIM}Mode:{RESET} {x25x_profile['chain_mode']}")
        algos = x25x_profile['primary_algorithms'][:4]
        print(f"  {DIM}Algorithms:{RESET} {' -> '.join(algos)}")
        print(f"  {DIM}Difficulty:{RESET} {x25x_profile['difficulty_algorithm']}")
        print(f"  {DIM}Verify:{RESET} {x25x_profile['verification_algorithm']}")

    print()


def monitor_chain(chain_type_str: str):
    try:
        chain_type = ChainType(chain_type_str.lower())
    except ValueError:
        print(f"Invalid chain type: {chain_type_str}")
        print(f"Valid types: {[c.value for c in ChainType]}")
        sys.exit(1)

    manager = MultiChainManager(genesis_home=GENESIS_HOME)
    chain = manager.get_chain(chain_type)

    # Get chain info from genesis
    from genesis.chains.multi_chain import ORIGINAL_GENESIS
    chain_info = ORIGINAL_GENESIS['chains'][chain_type.value]

    # Get X25X profile
    x25x_profile = None
    if X25X_AVAILABLE:
        engine = X25XProofEngine(chain_type.value)
        x25x_profile = engine.get_profile_info()

    color = CHAIN_COLORS.get(chain_type.value, "")
    last_height = 0

    while True:
        print_header(chain_type.value, chain_info, x25x_profile)

        height = chain.get_height()
        stake = chain.get_total_stake()
        genesis_block = chain.get_genesis_block()
        fork_block = chain.get_fork_block()

        print(f"{color}  Genesis Hash:{RESET} {GENESIS_HASH[:32]}...")
        print(f"{color}  Fork Hash:{RESET}    {fork_block.hash[:32]}...")
        print(f"{color}  Height:{RESET}       {height} blocks")
        print(f"{color}  Total Stake:{RESET}  {stake:.4f}")

        if X25X_AVAILABLE:
            print(f"{color}  X25X Version:{RESET} {X25X_VERSION}")

        print()

        # Show recent blocks
        print(f"{color}{BOLD}  Recent Blocks:{RESET}")
        print(f"  {'-' * 64}")

        blocks = chain.get_recent_blocks(5)
        for block in reversed(blocks):
            action = block.data.action if block.data else 'unknown'

            # Check for X25X proof
            x25x_indicator = ""
            if block.data and block.data.x25x_proof:
                proof = block.data.x25x_proof
                algo_count = len(proof.get('algorithm_chain', []))
                x25x_indicator = f" [X25X:{algo_count}]"

            print(f"  {color}#{block.index:4}{RESET} | {block.hash[:20]}... | {action}{x25x_indicator}")

        print()
        print(f"  {color}Watching for new blocks...{RESET}")
        print(f"  Last update: {time.strftime('%H:%M:%S')}")

        if height > last_height and last_height > 0:
            print(f"\n  {BOLD}*** NEW BLOCK MINED ***{RESET}")
        last_height = height

        time.sleep(2)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                     X25X Genesis Chain Monitor                            ║
╚═══════════════════════════════════════════════════════════════════════════╝

Usage: python chain_monitor.py <chain_type>

Chain types:
  cpu     - The Mind          (Full X25X sequential chain)
  gpu     - The Parallel      (SIMD-optimized parallel)
  memory  - The Living        (Memory-hard merkle tree)
  storage - The Persistent    (I/O streaming hashes)
  network - The Connected     (Bandwidth-efficient adaptive)
  input   - The Inward        (Fast streaming ingestion)
  output  - The Multiplier    (Verification-optimized merkle)

X25X Version: {X25X_VERSION if X25X_AVAILABLE else 'Not Available'}
Genesis Hash: {GENESIS_HASH}
""")
        sys.exit(1)

    monitor_chain(sys.argv[1])
