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
