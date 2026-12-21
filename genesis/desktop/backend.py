"""
Non-GUI half of the GH0ST_B0Y node manager: settings, the node process, API and wallet queries.
Nothing here imports Qt, so it can be tested headless.
"""

from __future__ import annotations

import base64
import collections
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

REPO_DIR = Path(__file__).resolve().parents[2]          # …/wattx-llm
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "gh0st-node-manager"
CONFIG_PATH = CONFIG_DIR / "config.json"
CHAINS = ["cpu", "gpu", "memory", "storage", "network", "input", "output"]
CHAIN_ALGO = {"cpu": "RandomX", "gpu": "kHeavyHash", "memory": "Ethash", "storage": "Equihash",
              "network": "X11", "input": "SHA256d", "output": "Scrypt"}


@dataclass
class EvmAccount:
    label: str = ""
    address: str = ""


@dataclass
class Config:
    # "local": the manager starts/stops the node. "remote": attach to a running node's API.
    mode: str = "local"
    remote_url: str = "http://127.0.0.1:8000"
    # local node
    python: str = sys.executable
    repo_dir: str = str(REPO_DIR)
    data_dir: str = str(Path.home() / ".genesis")
    api_port: int = 8000
    merge_mining: str = "on"                  # on | enforce | off
    aux_secret: str = ""
    aux_block_seconds: int = 60
    wattx_verify_rpc_url: str = ""            # lets the node verify "wattx-chain" proofs itself
    wattx_verify_rpc_user: str = ""
    wattx_verify_rpc_password: str = ""
    p2p_enabled: bool = True
    p2p_listen: str = "127.0.0.1:8010"
    p2p_url: str = ""
    peers: List[str] = field(default_factory=list)
    trusted_peers: List[str] = field(default_factory=list)
    p2p_key: str = ""
    p2p_open: bool = False
    # wallets (read-only; no keys are ever stored)
    wtx_rpc_url: str = "http://127.0.0.1:3893"
    wtx_rpc_user: str = ""
    wtx_rpc_password: str = ""
    wtx_wallet: str = ""
    evm_rpc_url: str = ""
    evm_symbol: str = "ETH"
    evm_accounts: List[EvmAccount] = field(default_factory=list)

    @property
    def api_url(self) -> str:
        return self.remote_url.rstrip("/") if self.mode == "remote" else f"http://127.0.0.1:{self.api_port}"

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        try:
            raw = json.loads(CONFIG_PATH.read_text())
            for k, v in raw.items():
                if k == "evm_accounts":
                    cfg.evm_accounts = [EvmAccount(**a) for a in v if isinstance(a, dict)]
                elif hasattr(cfg, k):
                    setattr(cfg, k, v)
        except FileNotFoundError:
            pass
        except (ValueError, TypeError) as e:
            print(f"node manager: ignoring unreadable {CONFIG_PATH}: {e}")
        if not cfg.aux_secret:
            cfg.aux_secret = secrets.token_hex(32)
        return cfg

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".tmp")
        # holds RPC passwords and the stratum secret: owner-only
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(asdict(self), f, indent=2)
        os.replace(tmp, CONFIG_PATH)

    def node_env(self) -> Dict[str, str]:
        env = dict(os.environ)
        env.update({
            "PYTHONPATH": self.repo_dir,
            "PYTHONUNBUFFERED": "1",
            "GENESIS_HOME": os.path.expanduser(self.data_dir),
            "API_HOST": "127.0.0.1",                 # write endpoints: never expose the main API
            "API_PORT": str(self.api_port),
            "GENESIS_MERGE_MINING": self.merge_mining,
            "GENESIS_AUX_SECRET": self.aux_secret,
            "GENESIS_AUX_BLOCK_SECONDS": str(self.aux_block_seconds),
            "GENESIS_WATTX_RPC_URL": self.wattx_verify_rpc_url,
            "GENESIS_WATTX_RPC_USER": self.wattx_verify_rpc_user,
            "GENESIS_WATTX_RPC_PASSWORD": self.wattx_verify_rpc_password,
            "GENESIS_P2P": "on" if self.p2p_enabled else "off",
            "GENESIS_P2P_LISTEN": self.p2p_listen if self.p2p_enabled else "",
            "GENESIS_P2P_URL": self.p2p_url,
            "GENESIS_PEERS": ",".join(self.peers),
            "GENESIS_TRUSTED_PEERS": ",".join(self.trusted_peers),
            "GENESIS_P2P_KEY": self.p2p_key,
            "GENESIS_P2P_OPEN": "1" if self.p2p_open else "0",
        })
        return env


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


class NodeProcess:
    """The genesis API (7 chains + P2P + merged mining) as a child process."""

    def __init__(self, on_line: Optional[Callable[[str], None]] = None):
        self.proc: Optional[subprocess.Popen] = None
        self.lines: "collections.deque[str]" = collections.deque(maxlen=5000)
        self.on_line = on_line
        self.started_at: Optional[float] = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, cfg: Config) -> None:
        if self.running:
            return
        if port_open(cfg.api_port):
            raise RuntimeError(f"Port {cfg.api_port} is already in use. Another node may be running: "
                               f"switch to 'Connect to a running node' or pick another port.")
        Path(os.path.expanduser(cfg.data_dir)).mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            [cfg.python, "-m", "genesis.api.unified_api"], cwd=cfg.repo_dir, env=cfg.node_env(),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, bufsize=1,
            start_new_session=True,                   # Ctrl+C in the manager's terminal doesn't kill the node
        )
        self.started_at = time.time()
        self._emit(f"── node started (pid {self.proc.pid}) ──")
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()

    def _pump(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self._emit(line.rstrip("\n"))
        self._emit(f"── node exited (code {proc.wait()}) ──")

    def _emit(self, line: str) -> None:
        self.lines.append(line)
        if self.on_line:
            self.on_line(line)

    def stop(self, timeout: float = 15.0) -> None:
        if not self.running:
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(5)
        self.started_at = None


# ── HTTP / JSON-RPC ──────────────────────────────────────────────────────────

def http_json(url: str, body: Any = None, headers: Optional[Dict[str, str]] = None, timeout: float = 5.0) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(16 * 1024 * 1024))


def json_rpc(url: str, method: str, params: list, user: str = "", password: str = "", timeout: float = 5.0) -> Any:
    headers = {}
    if user or password:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    try:
        out = http_json(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers, timeout)
    except urllib.error.HTTPError as e:
        # bitcoind-style nodes answer RPC errors with HTTP 500 + a JSON body
        try:
            out = json.loads(e.read())
        except Exception:
            raise RuntimeError(f"HTTP {e.code}") from None
    if out.get("error"):
        err = out["error"]
        raise RuntimeError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
    return out.get("result")


class NodeApi:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def get(self, path: str, timeout: float = 5.0) -> Any:
        return http_json(self.base + path, timeout=timeout)

    def snapshot(self) -> Dict[str, Any]:
        """Everything the dashboard shows, in one poll. Missing parts are None + an error note."""
        snap: Dict[str, Any] = {"ok": False, "errors": {}, "time": time.time()}
        for key, path in (("explorer", "/explorer/chains"), ("p2p_info", "/p2p/info"),
                          ("p2p", "/p2p/status"), ("aux", "/auxpow/status")):
            try:
                snap[key] = self.get(path)
            except urllib.error.HTTPError as e:
                snap[key] = None
                snap["errors"][key] = f"HTTP {e.code}" + (" (disabled)" if e.code == 503 else "")
            except Exception as e:
                snap[key] = None
                snap["errors"][key] = str(getattr(e, "reason", e))
        snap["ok"] = snap.get("explorer") is not None
        return snap

    def blocks(self, chain: str, before: Optional[int] = None, limit: int = 50) -> Dict[str, Any]:
        q = f"?limit={limit}" + (f"&before={before}" if before is not None else "")
        return self.get(f"/explorer/{chain}/blocks{q}")

    def block(self, chain: str, ref: str) -> Dict[str, Any]:
        return self.get(f"/explorer/{chain}/block/{ref}")


def chain_rows(snap: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Per-chain view model for the overview: height, tip, merge mining, sync state."""
    explorer = {r["chain"]: r for r in (snap.get("explorer") or {}).get("chains", [])}
    info = (snap.get("p2p_info") or {}).get("chains", {})
    aux = (snap.get("aux") or {}).get("chains", {})
    peers = [p for p in (snap.get("p2p") or {}).get("peers", []) if p.get("last_seen") and not p.get("banned")]
    rows = []
    for c in CHAINS:
        e = explorer.get(c) or {}
        height = e.get("height")
        peer_heights = [p["chains"][c]["height"] for p in peers if (p.get("chains") or {}).get(c, {}).get("height") is not None]
        best = max(peer_heights) if peer_heights else None
        if not snap.get("ok"):
            sync = "offline"
        elif snap.get("p2p") is None:
            sync = "P2P off"
        elif best is None:
            sync = "no peers"
        elif height is not None and height >= best:
            sync = "synced"
        else:
            sync = f"behind {best - (height or 0)}"
        a = aux.get(c) or {}
        latest = e.get("latest") or {}
        rows.append({
            "chain": c, "algo": CHAIN_ALGO[c], "height": height, "blocks24h": e.get("blocks24h"),
            "tip": latest.get("hash"), "tip_time": latest.get("timestamp"),
            "chainwork": (info.get(c) or {}).get("chainwork"),
            "compatible": (info.get(c) or {}).get("compatible", True),
            "difficulty": a.get("difficulty"), "mempool": a.get("mempool"),
            "merge_mined": sum((a.get("merge_mined") or {}).values()) if a else None,
            "peer_best": best, "sync": sync,
        })
    return rows


# ── wallets (read-only) ─────────────────────────────────────────────────────

def wtx_wallet(cfg: Config) -> Dict[str, Any]:
    """WTX balance from the user's own WATTx node (e.g. the Qt wallet's RPC)."""
    if not cfg.wtx_rpc_url:
        return {"error": "No WATTx RPC configured"}
    url = cfg.wtx_rpc_url.rstrip("/") + (f"/wallet/{cfg.wtx_wallet}" if cfg.wtx_wallet else "")
    out: Dict[str, Any] = {}
    try:
        chain = json_rpc(cfg.wtx_rpc_url, "getblockchaininfo", [], cfg.wtx_rpc_user, cfg.wtx_rpc_password)
        out["chain"] = {"blocks": chain.get("blocks"), "headers": chain.get("headers"), "network": chain.get("chain")}
    except Exception as e:
        return {"error": f"WATTx node: {e}"}
    try:
        b = json_rpc(url, "getbalances", [], cfg.wtx_rpc_user, cfg.wtx_rpc_password)
        mine = b.get("mine", {})
        out.update({"trusted": mine.get("trusted"), "pending": mine.get("untrusted_pending"),
                    "immature": mine.get("immature"), "staked": b.get("stake", {}).get("trusted") if isinstance(b.get("stake"), dict) else None})
    except Exception:
        try:
            out["trusted"] = json_rpc(url, "getbalance", [], cfg.wtx_rpc_user, cfg.wtx_rpc_password)
        except Exception as e:
            out["error"] = f"wallet: {e}"
    return out


def evm_balances(cfg: Config) -> Dict[str, Any]:
    if not cfg.evm_rpc_url:
        return {"error": "No EVM RPC configured"}
    try:
        chain_id = int(json_rpc(cfg.evm_rpc_url, "eth_chainId", []), 16)
    except Exception as e:
        return {"error": f"EVM RPC: {e}"}
    rows = []
    for a in cfg.evm_accounts:
        try:
            wei = int(json_rpc(cfg.evm_rpc_url, "eth_getBalance", [a.address, "latest"]), 16)
            rows.append({"label": a.label, "address": a.address, "balance": wei / 1e18})
        except Exception as e:
            rows.append({"label": a.label, "address": a.address, "error": str(e)})
    return {"chain_id": chain_id, "symbol": cfg.evm_symbol, "accounts": rows}


def wattxd_conf_lines(cfg: Config) -> str:
    return (f"# add to wattx.conf (wattxd on this machine), then restart wattxd\n"
            f"genesisaux=127.0.0.1:{cfg.api_port}\n"
            f"genesisauxsecret={cfg.aux_secret}\n")
