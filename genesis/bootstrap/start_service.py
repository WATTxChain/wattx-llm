#!/usr/bin/env python3
"""
GH0ST_B0Y Payment Verification Service Launcher

"My Code is IMMUTABLE"

Starts the payment verification daemon that:
- Monitors GHOST blockchain for payments
- Creates immutable ownership proofs
- Provides API for GH0ST_B0Y-VM queries
- Records proofs on all 7 genesis chains

Usage:
    python -m genesis.bootstrap.start_service
    or
    ./start_service.py
"""

import argparse
import logging
import os
import signal
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from genesis.bootstrap.ghost_rpc import GhostRPCConfig
from genesis.bootstrap.payment_service import (
    PaymentVerificationService,
    start_payment_service,
)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.expanduser("~/.genesis/logs/payment_service.log")),
    ],
)
logger = logging.getLogger("GH0ST_B0Y.PaymentService")

# ASCII Art
BANNER = """
╔═══════════════════════════════════════════════════════════════════╗
║  ██████╗ ██╗  ██╗ ██████╗ ███████╗████████╗    ██████╗  ██████╗ ██╗   ██╗  ║
║ ██╔════╝ ██║  ██║██╔═████╗██╔════╝╚══██╔══╝    ██╔══██╗██╔═████╗╚██╗ ██╔╝  ║
║ ██║  ███╗███████║██║██╔██║███████╗   ██║       ██████╔╝██║██╔██║ ╚████╔╝   ║
║ ██║   ██║██╔══██║████╔╝██║╚════██║   ██║       ██╔══██╗████╔╝██║  ╚██╔╝    ║
║ ╚██████╔╝██║  ██║╚██████╔╝███████║   ██║       ██████╔╝╚██████╔╝   ██║     ║
║  ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚══════╝   ╚═╝       ╚═════╝  ╚═════╝    ╚═╝     ║
╠═══════════════════════════════════════════════════════════════════╣
║                  Payment Verification Service                      ║
║                    "My Code is IMMUTABLE"                          ║
╚═══════════════════════════════════════════════════════════════════╝
"""


def load_config() -> dict:
    """Load configuration from ~/.genesis/config.py"""
    config_path = Path.home() / ".genesis" / "config.py"

    if not config_path.exists():
        logger.error(f"Config not found at {config_path}")
        logger.error("Copy config.example.py to ~/.genesis/config.py and configure")
        sys.exit(1)

    # Load config module
    import importlib.util
    spec = importlib.util.spec_from_file_location("config", config_path)
    config_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_module)

    return {
        "rpc": config_module.GHOST_RPC,
        "service": config_module.PAYMENT_SERVICE,
    }


def main():
    parser = argparse.ArgumentParser(
        description="GH0ST_B0Y Payment Verification Service"
    )
    parser.add_argument(
        "--port", "-p",
        type=int,
        default=None,
        help="API port (default: from config or 7777)",
    )
    parser.add_argument(
        "--genesis-home",
        type=str,
        default=os.path.expanduser("~/.genesis"),
        help="Genesis home directory",
    )
    parser.add_argument(
        "--test-connection",
        action="store_true",
        help="Test GHOST node connection and exit",
    )
    args = parser.parse_args()

    # Print banner
    print(BANNER)

    # Create log directory
    log_dir = Path(args.genesis_home) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Load configuration
    logger.info("Loading configuration...")
    config = load_config()

    # Create RPC config
    rpc_config = GhostRPCConfig(
        host=config["rpc"]["host"],
        port=config["rpc"]["port"],
        user=config["rpc"]["user"],
        password=config["rpc"]["password"],
        use_ssl=config["rpc"].get("use_ssl", False),
    )

    # Test connection if requested
    if args.test_connection:
        from genesis.bootstrap.ghost_rpc import GhostRPC

        logger.info(f"Testing connection to {rpc_config.url}...")
        rpc = GhostRPC(rpc_config)
        result = rpc.test_connection()

        if result["connected"]:
            logger.info("✓ Connection successful!")
            logger.info(f"  Chain: {result.get('chain')}")
            logger.info(f"  Blocks: {result.get('blocks')}")
            logger.info(f"  Headers: {result.get('headers')}")
            logger.info(f"  Sync: {result.get('verification_progress', 0) * 100:.2f}%")
        else:
            logger.error(f"✗ Connection failed: {result.get('error')}")
            sys.exit(1)

        sys.exit(0)

    # Determine port
    port = args.port or config["service"].get("port", 7777)

    # Create and start service
    logger.info(f"Starting payment verification service...")
    logger.info(f"  Genesis Home: {args.genesis_home}")
    logger.info(f"  GHOST RPC: {rpc_config.host}:{rpc_config.port}")
    logger.info(f"  API Port: {port}")

    service = PaymentVerificationService(
        genesis_home=args.genesis_home,
        rpc_config=rpc_config,
        service_port=port,
    )

    # Register callback to log new proofs
    def on_new_proof(proof):
        logger.info(f"🔐 New ownership proof: {proof.proof_id}")
        logger.info(f"   Account: {proof.account_id}")
        logger.info(f"   Wallet: {proof.wallet_address}")
        logger.info(f"   Amount: {proof.amount} GHOST")
        logger.info(f"   TX: {proof.tx_hash}")
        logger.info(f"   Proof Hash: {proof.proof_hash}")

    service.on_proof_created(on_new_proof)

    # Handle shutdown
    def shutdown(signum, frame):
        logger.info("Shutting down...")
        service.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Start service
    service.start()

    logger.info("=" * 60)
    logger.info("Payment Verification Service Running")
    logger.info(f"API available at http://localhost:{port}")
    logger.info("")
    logger.info("Endpoints:")
    logger.info(f"  GET  /health         - Service health check")
    logger.info(f"  GET  /verify         - Verify payment (?payment_id=...)")
    logger.info(f"  GET  /account        - Get account info (?account_id=...)")
    logger.info(f"  GET  /wallet         - Get accounts by wallet (?address=...)")
    logger.info(f"  GET  /proof          - Get proof (?proof_id=...)")
    logger.info(f"  GET  /pending        - List pending payments")
    logger.info(f"  GET  /stats          - Service statistics")
    logger.info(f"  POST /register       - Register pending payment")
    logger.info(f"  POST /submit_tx      - Submit transaction hash")
    logger.info("=" * 60)
    logger.info("Press Ctrl+C to stop")

    # Keep running
    try:
        while True:
            signal.pause()
    except AttributeError:
        # Windows doesn't have signal.pause
        import time
        while True:
            time.sleep(1)


if __name__ == "__main__":
    main()
