"""
GH0ST_B0Y RPC Configuration Example

Copy this file to config.py and fill in your credentials.
DO NOT commit config.py to version control.
"""

# GHOST Node RPC Configuration
GHOST_RPC = {
    "host": "127.0.0.1",
    "port": 51725,
    "user": "your_rpc_user",
    "password": "your_rpc_password",
    "use_ssl": False,
}

# Payment Service Configuration
PAYMENT_SERVICE = {
    "port": 7777,              # API port for VM queries
    "poll_interval": 30,       # Seconds between blockchain checks
    "min_confirmations": 6,    # Required confirmations
}

# Dev Fund
DEV_FUND_ADDRESS = "GKbEmkFFRq79w1tqwCKDjHhevfGeAo8mHj"
ACCOUNT_CREATION_FEE = 100.0  # GHOST
