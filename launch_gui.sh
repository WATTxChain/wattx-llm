#!/bin/bash
#
# GH0ST_B0Y Genesis GUI Launcher
# ==============================
# In Memory of GHOST - April 7, 2025
#
# Launches the complete GUI for:
# - LLM Chat Interface
# - 7-Chain Blockchain Dashboard
# - Account Management
# - Hardware Monitoring
# - Knowledge Base Browser
# - Crypto Wallet Integration
#

CYAN='\033[36m'
GREEN='\033[32m'
YELLOW='\033[33m'
PURPLE='\033[35m'
RED='\033[31m'
NC='\033[0m'
BOLD='\033[1m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Banner
echo -e "${CYAN}"
cat << 'EOF'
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
EOF
echo -e "${NC}"
echo -e "    ${BOLD}${CYAN}𝔾ℍ𝟘𝕊𝕋_𝔹𝟘𝕐${NC} - Genesis GUI"
echo -e "    ${PURPLE}🐕 In Memory of GHOST • April 7, 2025 🐕${NC}"
echo ""

# Configuration
GUI_PORT=${GUI_PORT:-8421}
LLM_PORT=${LLM_PORT:-8420}
GHOST_BOY_API="http://localhost:${LLM_PORT}"

# Check if LLM server is running
echo -e "[1/4] ${YELLOW}Checking LLM server...${NC}"
if curl -s "http://localhost:${LLM_PORT}/status" > /dev/null 2>&1; then
    echo -e "      ${GREEN}LLM server running on port ${LLM_PORT}${NC}"
else
    echo -e "      ${YELLOW}LLM server not detected on port ${LLM_PORT}${NC}"
    echo -e "      ${YELLOW}Starting LLM server...${NC}"

    # Start LLM server in background
    if [ -f "./launch_ghost_boy.sh" ]; then
        ./launch_ghost_boy.sh &
        LLM_PID=$!
        echo -e "      ${GREEN}LLM server starting (PID: $LLM_PID)${NC}"
        sleep 5
    else
        echo -e "      ${RED}Warning: launch_ghost_boy.sh not found${NC}"
        echo -e "      ${YELLOW}GUI will start but chat may not work${NC}"
    fi
fi

# Check dependencies
echo -e "[2/4] ${YELLOW}Checking dependencies...${NC}"
DEPS_OK=true

python3 -c "import fastapi" 2>/dev/null || {
    echo -e "      ${YELLOW}Installing fastapi...${NC}"
    pip install fastapi uvicorn httpx --quiet
}

python3 -c "import psutil" 2>/dev/null || {
    echo -e "      ${YELLOW}Installing psutil...${NC}"
    pip install psutil --quiet
}

python3 -c "import websockets" 2>/dev/null || {
    echo -e "      ${YELLOW}Installing websockets...${NC}"
    pip install websockets --quiet
}

echo -e "      ${GREEN}Dependencies OK${NC}"

# Set environment
echo -e "[3/4] ${YELLOW}Configuring environment...${NC}"
export PYTHONPATH="${SCRIPT_DIR}:${PYTHONPATH}"
export GHOST_BOY_API="${GHOST_BOY_API}"
export GUI_PORT="${GUI_PORT}"
echo -e "      ${GREEN}GUI_PORT=${GUI_PORT}${NC}"
echo -e "      ${GREEN}GHOST_BOY_API=${GHOST_BOY_API}${NC}"

# Launch GUI
echo -e "[4/4] ${YELLOW}Starting GUI server...${NC}"
echo ""
echo -e "    ${BOLD}${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "    ${BOLD}${CYAN}GUI Ready:${NC}  http://localhost:${GUI_PORT}"
echo -e "    ${BOLD}${CYAN}LLM API:${NC}   ${GHOST_BOY_API}"
echo -e "    ${BOLD}${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo -e "    ${YELLOW}Open your browser to:${NC} ${BOLD}http://localhost:${GUI_PORT}${NC}"
echo ""
echo -e "    Press ${BOLD}Ctrl+C${NC} to stop"
echo ""

# Run the GUI server
python3 -m genesis.gui.app --host 0.0.0.0 --port ${GUI_PORT}
