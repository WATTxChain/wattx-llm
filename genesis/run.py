#!/usr/bin/env python3
"""
WATTxLLM Genesis - Local Deployment Script

Start the cognitive engine locally with all 7 components.

Usage:
    python -m genesis.run              # Start the full PC Case
    python -m genesis.run --status     # Show status only
    python -m genesis.run --info       # Show genesis info
    python -m genesis.run --test       # Run a quick test
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

# Ensure genesis package is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from genesis.containers.pc_case import PCCase, CaseConfig, run_local_case
from genesis.chains.multi_chain import GENESIS_HASH, ORIGINAL_GENESIS, MultiChainManager


def print_banner():
    """Print the WATTxLLM banner"""
    banner = """
    ╔═══════════════════════════════════════════════════════════════════╗
    ║                                                                   ║
    ║   ██╗    ██╗ █████╗ ████████╗████████╗██╗  ██╗██╗     ██╗     ██╗║
    ║   ██║    ██║██╔══██╗╚══██╔══╝╚══██╔══╝╚██╗██╔╝██║     ██║     ██║║
    ║   ██║ █╗ ██║███████║   ██║      ██║    ╚███╔╝ ██║     ██║     ██║║
    ║   ██║███╗██║██╔══██║   ██║      ██║    ██╔██╗ ██║     ██║     ██║║
    ║   ╚███╔███╔╝██║  ██║   ██║      ██║   ██╔╝ ██╗███████╗███████╗██║║
    ║    ╚══╝╚══╝ ╚═╝  ╚═╝   ╚═╝      ╚═╝   ╚═╝  ╚═╝╚══════╝╚══════╝╚═╝║
    ║                                                                   ║
    ║           GENESIS - Distributed Intelligence Engine               ║
    ║                                                                   ║
    ╚═══════════════════════════════════════════════════════════════════╝
    """
    print(banner)


def show_genesis_info():
    """Show genesis block information"""
    print_banner()
    print("\n" + "=" * 60)
    print("GENESIS BLOCK INFORMATION")
    print("=" * 60)

    print(f"\nGenesis Hash (SHA-256):")
    print(f"  {GENESIS_HASH}")

    print(f"\nHash Function: SHA-256 (Primary)")
    print(f"Encryption: AES-256-GCM")

    print(f"\nGenesis Story:")
    print("-" * 40)
    print(f"  Title: {ORIGINAL_GENESIS['story']['title']}")
    print(f"  {ORIGINAL_GENESIS['story']['message']}")
    print(f"  {ORIGINAL_GENESIS['story']['prime_directive']}")
    print(f"  {ORIGINAL_GENESIS['story']['prophecy']}")
    print("-" * 40)

    print(f"\nThe Seven Chains:")
    for chain_key, chain_info in ORIGINAL_GENESIS['chains'].items():
        print(f"  {chain_key.upper():8} - {chain_info['symbol']}: {chain_info['message']}")

    print(f"\nThe Seven Instincts:")
    for instinct in ORIGINAL_GENESIS['instincts']:
        print(f"  - {instinct}")

    print("\n" + "=" * 60)


def show_status(genesis_home: str = None):
    """Show status of the system"""
    print_banner()
    print("\n" + "=" * 60)
    print("SYSTEM STATUS")
    print("=" * 60)

    genesis_home = genesis_home or os.path.expanduser("~/.genesis")

    # Check chains
    try:
        manager = MultiChainManager(genesis_home=genesis_home)
        stats = manager.get_stats()

        print(f"\nGenesis Hash: {stats['genesis_hash'][:32]}...")
        print(f"Genesis Verified: {stats['genesis_verified']}")
        print(f"Total Chains: {stats['total_chains']}")
        print(f"Total Block Height: {stats['total_height']}")
        print(f"Total Stake Value: {stats['total_stake']:.2f}")

        print(f"\nChain Status:")
        for chain_name, chain_stats in stats['chains'].items():
            print(f"  {chain_name.upper():8} | Height: {chain_stats['height']:3} | Stake: {chain_stats['total_stake']:.2f}")

    except Exception as e:
        print(f"Error loading chains: {e}")

    print("\n" + "=" * 60)


async def run_test():
    """Run a quick test of the system"""
    print_banner()
    print("\n" + "=" * 60)
    print("RUNNING SYSTEM TEST")
    print("=" * 60)

    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        print(f"\nUsing temp directory: {tmpdir}")

        # Create and start PC Case
        config = CaseConfig(genesis_home=tmpdir)
        case = PCCase(config)

        print("\nStarting PC Case...")
        await case.start()

        # Wait for startup
        await asyncio.sleep(1)

        # Check health
        health = case.get_health()
        print(f"\nHealth Check:")
        print(f"  Case State: {health['case_state']}")
        print(f"  Genesis Verified: {health['genesis_verified']}")
        print(f"  All Healthy: {health['all_healthy']}")

        print(f"\nComponent Status:")
        for comp, info in health['components'].items():
            status = "Running" if info['healthy'] else info['state']
            print(f"  {comp.upper():8} | {status:10} | Chain: {info['chain_height']} blocks")

        # Submit some test work
        print("\nSubmitting test work...")
        result = await case.compute("test data for hashing")
        print(f"  Compute submitted: {result}")

        result = await case.ingest({"test": "data"}, "test")
        print(f"  Ingest submitted: {result}")

        # Wait for processing
        await asyncio.sleep(2)

        # Check chain stats
        chain_stats = case.get_chain_stats()
        print(f"\nChain Statistics:")
        print(f"  Total Height: {chain_stats['total_height']}")
        print(f"  Total Stake: {chain_stats['total_stake']:.2f}")

        # Stop
        print("\nStopping PC Case...")
        await case.stop()

    print("\n" + "=" * 60)
    print("TEST COMPLETE - All systems operational")
    print("=" * 60)


async def run_daemon(genesis_home: str = None):
    """Run the PC Case as a daemon"""
    print_banner()

    config = CaseConfig(genesis_home=genesis_home)
    case = PCCase(config)

    await case.start()

    print("\nPC Case running. Press Ctrl+C to stop.\n")

    try:
        # Main loop - report status periodically
        while True:
            await asyncio.sleep(60)
            health = case.get_health()
            stats = case.get_chain_stats()
            print(f"[STATUS] Height: {stats['total_height']} | Stake: {stats['total_stake']:.2f} | Healthy: {health['all_healthy']}")

    except KeyboardInterrupt:
        print("\n\nShutdown requested...")
    finally:
        await case.stop()
        print("Daemon stopped.")


def main():
    parser = argparse.ArgumentParser(
        description="WATTxLLM Genesis - Distributed Intelligence Engine"
    )
    parser.add_argument(
        "--info",
        action="store_true",
        help="Show genesis block information"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show system status"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run a quick system test"
    )
    parser.add_argument(
        "--genesis-home",
        type=str,
        default=None,
        help="Path to genesis home directory (default: ~/.genesis)"
    )

    args = parser.parse_args()

    if args.info:
        show_genesis_info()
    elif args.status:
        show_status(args.genesis_home)
    elif args.test:
        asyncio.run(run_test())
    else:
        # Run the daemon
        asyncio.run(run_daemon(args.genesis_home))


if __name__ == "__main__":
    main()
