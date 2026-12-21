# GH0ST_B0Y Node Manager

Desktop app for the 7 genesis chains (CPU, GPU, MEMORY, STORAGE, NETWORK, INPUT, OUTPUT).

```bash
cd ~/Documents/wattx-llm
python3 -m genesis.desktop
```

Needs PySide6 or PyQt5 (`pip install PySide6`, or `sudo apt install python3-pyqt5`), plus the
genesis API's own requirements.

## What it does

| Tab | |
|---|---|
| Overview | Each chain's height, tip, blocks in 24h, merge-mining difficulty and queue, and sync state against peers |
| Share hardware | Detects your GPU/VRAM, CPU threads, RAM, free disk and Ollama. Pick which components to share with the EV-LLM network and how much of each (each backs one genesis chain), see network coverage and an earnings estimate (same model as the website's provider calculator), then start/stop the node agent |
| Peers | Peer status and each peer's chain heights; add, remove or trust peers; the sync log |
| Blocks | Browse any chain, look up a block by number or hash, and see its proof and verification |
| Merge mining | Per-chain difficulty and merge-mined counts by proof type, plus the `wattx.conf` lines that connect your WATTx stratum |
| Wallets | WTX balance from your own WATTx node's RPC, and EVM account balances. Read-only: no keys are stored |
| Settings | Node, merged-mining, P2P and wallet settings |
| Node log | Output of the node the manager started |

**Two modes.** *Run a node on this computer* starts the genesis API as a child process, with
the main API on localhost and an optional P2P-only listener. *Connect to a running node* attaches to
an existing API. For a VPS, tunnel its localhost API first: `ssh -L 8000:127.0.0.1:8000 your-vps`.

Closing the window asks whether to stop the node or leave it running.

**Sharing hardware.** Get an agent token from the website's `/contribute` page (sign in with your
wallet there: payouts go to it) and paste it into the Share hardware tab. *Start sharing* runs
`GH0ST_B0Y/webapp/public/ghostboy-agent.py --headless --no-install` with your allocation. The agent
re-reads `~/.config/gh0st-node-manager/allocation.json` on every heartbeat, so *Save* changes what
you share within a minute without a restart. Models are not downloaded unless you tick the box for
it (several GB each); otherwise the agent serves what Ollama already has and logs what it recommends.
Upload speed is entered by hand because it can't be measured reliably without a speed test.

Settings are saved to `~/.config/gh0st-node-manager/config.json` with owner-only permissions,
since the file holds RPC passwords and the stratum secret.

## Menu entry (optional)

```bash
cat > ~/.local/share/applications/gh0st-node-manager.desktop <<EOF
[Desktop Entry]
Type=Application
Name=GH0ST_B0Y Node Manager
Exec=sh -c 'cd $HOME/Documents/wattx-llm && python3 -m genesis.desktop'
Terminal=false
Categories=Network;
EOF
```
