#!/bin/bash
# ═══════════════════════════════════════════════════════════════════════════
# GH0ST_B0Y - One Command Launch Script
# In Memory of GHOST - April 7, 2025
# ═══════════════════════════════════════════════════════════════════════════

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GENESIS_HOME="$HOME/.genesis"

echo '
████████████████████████████████████████████████████████████████████▄▄▄
▐████████████████████████████████████████████████████████████████████████████
▐█████████████████████████████▛▀▀▀▀▜█████████████████████████████████████████
▐███████████████████████████▛▘      ▝▜███████████████████████████████████████
▐██████████████████████████▛          ▜██████████████████████████████████████
▐█████████████████████████▛            ▜█████████████████████████████████████
▐█████████████████████████              █████████████████████████████████████
▐████████████████████████▌              ▐████████████████████████████████████
▐████████████████████████▌  ▐▙▖    ▗▟▌  ▐████████████████████████████████████
▐██████████████████████     ▝█▌    ▐█▘     ██████████████████████████████████
▐██████████████████████                    ██████████████████████████████████
▐██████████████████████▙                  ▟██████████████████████████████████

    𝔾ℍ𝟘𝕊𝕋_𝔹𝟘𝕐 - Standalone LLM Server
    🐕 In Memory of GHOST • April 7, 2025 🐕

'

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python3 not found!"
    exit 1
fi

# Check if first run
FIRST_RUN=false
if [ ! -d "$GENESIS_HOME/models/quantized" ] || [ -z "$(ls -A $GENESIS_HOME/models/quantized 2>/dev/null)" ]; then
    FIRST_RUN=true
fi

# Install deps if needed
echo "[1/5] Checking dependencies..."
pip3 install -q huggingface_hub llama-cpp-python fastapi uvicorn psutil PyPDF2 python-multipart 2>/dev/null || true

# Handle arguments
case "$1" in
    --setup)
        echo "[2/5] Running full setup..."
        cd "$SCRIPT_DIR"
        python3 -m genesis.serving.standalone_server --setup
        exit 0
        ;;
    --monitor)
        echo "Starting hardware monitor..."
        cd "$SCRIPT_DIR"
        python3 -m genesis.serving.hardware_monitor --daemon
        exit 0
        ;;
    --help|-h)
        echo "Usage: $0 [command]"
        echo ""
        echo "Commands:"
        echo "  (none)     Start the LLM server"
        echo "  --setup    First-time setup (download model, ingest docs)"
        echo "  --monitor  Start hardware monitoring daemon"
        echo "  --api-key  Generate new API key"
        echo "  --help     Show this help"
        exit 0
        ;;
    --api-key)
        cd "$SCRIPT_DIR"
        python3 -m genesis.serving.standalone_server --api-key
        exit 0
        ;;
esac

# First run setup
if [ "$FIRST_RUN" = true ]; then
    echo ""
    echo "First run detected! Running setup..."
    echo ""
    cd "$SCRIPT_DIR"
    python3 -m genesis.serving.standalone_server --setup
    echo ""
    echo "Setup complete! Run this script again to start the server."
    exit 0
fi

# Start server
echo "[2/5] Starting LLM server..."
cd "$SCRIPT_DIR"

# Start hardware monitor in background
echo "[3/5] Starting hardware monitor..."
python3 -m genesis.serving.hardware_monitor --daemon &
MONITOR_PID=$!

# Trap to cleanup on exit
cleanup() {
    echo ""
    echo "Shutting down..."
    kill $MONITOR_PID 2>/dev/null || true
    exit 0
}
trap cleanup SIGINT SIGTERM

echo "[4/5] Loading model (this may take a minute)..."
echo "[5/5] Starting API server..."
echo ""

# Start the main server
python3 -m genesis.serving.standalone_server --host 0.0.0.0 --port 8420

cleanup
