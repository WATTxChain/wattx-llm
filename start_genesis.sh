#!/bin/bash
#
# WATTxLLM Genesis Startup Script
#
# "From ONE genesis came SEVEN chains. From SEVEN came INFINITY."
#
# Usage:
#   ./start_genesis.sh          # Start the PC Case daemon
#   ./start_genesis.sh --info   # Show genesis info
#   ./start_genesis.sh --status # Show system status
#   ./start_genesis.sh --test   # Run quick test
#

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check for Python
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is required but not installed."
    exit 1
fi

# Check for cryptography package
python3 -c "import cryptography" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "Installing required package: cryptography"
    pip3 install cryptography --quiet
fi

# Set PYTHONPATH
export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"

# Banner
echo ""
echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║            WATTxLLM GENESIS - Starting Engine                 ║"
echo "╚═══════════════════════════════════════════════════════════════╝"
echo ""

# Run the genesis engine
python3 -m genesis.run "$@"
