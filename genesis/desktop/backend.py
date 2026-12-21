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
    # sharing hardware with the EV-LLM network (the node agent)
    oracle_api: str = "https://llm-api.wattxchange.app"
    oracle_site: str = "https://llm-api.wattxchange.app"   # the oracle serves /contribute too
    agent_token: str = ""
    agent_path: str = str(REPO_DIR / "GH0ST_B0Y" / "webapp" / "public" / "ghostboy-agent.py")
    ollama_url: str = "http://127.0.0.1:11434"
    share: Dict[str, int] = field(default_factory=dict)      # {vram, cpu, ram, storage, bandwidth}
    share_hours: int = 24
    upload_mbps: int = 0                                      # user-entered; can't be detected reliably
    kwh_price: float = 0.15
    auto_pull: bool = False      # let the agent download the models the oracle recommends (several GB each)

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


ALLOCATION_PATH = CONFIG_DIR / "allocation.json"


def write_allocation_file(cfg: "Config") -> Path:
    """What the agent sends with each heartbeat (it re-reads this file every minute)."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = ALLOCATION_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps({"allocation": {c["id"]: int(cfg.share.get(c["id"], 0)) for c in COMPONENTS},
                               "hoursPerDay": cfg.share_hours}))
    os.replace(tmp, ALLOCATION_PATH)
    return ALLOCATION_PATH


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


class ManagedProcess:
    """A child process whose output is collected line by line."""

    def __init__(self, name: str, on_line: Optional[Callable[[str], None]] = None):
        self.name = name
        self.proc: Optional[subprocess.Popen] = None
        self.lines: "collections.deque[str]" = collections.deque(maxlen=5000)
        self.on_line = on_line
        self.started_at: Optional[float] = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def launch(self, argv: List[str], cwd: str, env: Dict[str, str]) -> None:
        if self.running:
            return
        self.proc = subprocess.Popen(
            argv, cwd=cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, bufsize=1,
            start_new_session=True,                   # Ctrl+C in the manager's terminal doesn't kill it
        )
        self.started_at = time.time()
        self._emit(f"── {self.name} started (pid {self.proc.pid}) ──")
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()

    @property
    def exit_code(self) -> Optional[int]:
        return None if self.proc is None else self.proc.poll()

    def _pump(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self._emit(line.rstrip("\n"))
        self._emit(f"── {self.name} exited (code {proc.wait()}) ──")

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


class NodeProcess(ManagedProcess):
    """The genesis API (7 chains + P2P + merged mining) as a child process."""

    def __init__(self, on_line: Optional[Callable[[str], None]] = None):
        super().__init__("node", on_line)

    def start(self, cfg: Config) -> None:
        if self.running:
            return
        if port_open(cfg.api_port):
            raise RuntimeError(f"Port {cfg.api_port} is already in use. Another node may be running: "
                               f"switch to 'Connect to a running node' or pick another port.")
        Path(os.path.expanduser(cfg.data_dir)).mkdir(parents=True, exist_ok=True)
        self.launch([cfg.python, "-m", "genesis.api.unified_api"], cfg.repo_dir, cfg.node_env())


class AgentProcess(ManagedProcess):
    """The EV-LLM node agent: serves inference jobs on the hardware you chose to share."""

    def __init__(self, on_line: Optional[Callable[[str], None]] = None):
        super().__init__("sharing agent", on_line)

    def start(self, cfg: Config) -> None:
        if self.running:
            return
        if not cfg.agent_token:
            raise RuntimeError("Paste your agent token first (Get agent token opens the page that issues it).")
        if not Path(cfg.agent_path).is_file():
            raise RuntimeError(f"Agent not found at {cfg.agent_path}")
        alloc = write_allocation_file(cfg)
        env = dict(os.environ, PYTHONUNBUFFERED="1", GHOSTBOY_TOKEN=cfg.agent_token)   # token via env, not argv (ps)
        self.launch([cfg.python, cfg.agent_path, "--headless", "--no-install", "--api", cfg.oracle_api,
                     "--ollama-url", cfg.ollama_url, "--allocation-file", str(alloc)]
                    + ([] if cfg.auto_pull else ["--no-pull"]),
                    str(Path(cfg.agent_path).parent), env)


# ── hardware detection + the provider market model (mirrors webapp/src/lib/hardware-pricing.ts) ──

COMPONENTS = [
    {"id": "vram", "label": "GPU VRAM", "chain": "GPU", "unit": "GB", "weight": 0.50, "watts": 10,
     "desc": "Runs model inference. VRAM decides which models you can serve."},
    {"id": "cpu", "label": "CPU threads", "chain": "CPU", "unit": "threads", "weight": 0.18, "watts": 8,
     "desc": "Tokenization, pre/post-processing and CPU-only inference."},
    {"id": "ram", "label": "System RAM", "chain": "MEMORY", "unit": "GB", "weight": 0.14, "watts": 0.4,
     "desc": "Model caching and long context windows."},
    {"id": "storage", "label": "Storage", "chain": "STORAGE", "unit": "GB", "weight": 0.08, "watts": 0.005,
     "desc": "Hosts model weights and datasets."},
    {"id": "bandwidth", "label": "Upload", "chain": "NETWORK", "unit": "Mbps", "weight": 0.10, "watts": 0.05,
     "desc": "Streams results to users and relays mesh traffic."},
]


def _run(cmd: List[str]) -> Optional[str]:
    try:
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=5)
    except Exception:
        return None


def detect_hardware(storage_path: str) -> Dict[str, Any]:
    gpus: List[Dict[str, Any]] = []
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    for line in (out or "").strip().splitlines():
        try:
            name, mib = [x.strip() for x in line.rsplit(",", 1)]
            gpus.append({"name": name, "vram_gb": round(int(float(mib)) / 1024)})
        except ValueError:
            pass
    if not gpus:                                    # AMD (amdgpu exposes VRAM size in sysfs)
        for dev in sorted(Path("/sys/class/drm").glob("card[0-9]*/device")):
            f = dev / "mem_info_vram_total"
            try:
                gb = round(int(f.read_text()) / 2**30)
            except (OSError, ValueError):
                continue
            if gb > 0:
                gpus.append({"name": f"AMD GPU ({dev.parent.name})", "vram_gb": gb})
    cpu_model = "Unknown CPU"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    ram_gb = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                ram_gb = round(int(line.split()[1]) / 2**20)
                break
    except OSError:
        pass
    path = Path(os.path.expanduser(storage_path))
    while not path.exists() and path != path.parent:
        path = path.parent
    du = shutil_disk_usage(str(path))
    ollama_bin = shutil_which("ollama")
    return {
        "gpus": gpus, "vram_gb": sum(g["vram_gb"] for g in gpus),
        "cpu_model": cpu_model, "cpu_threads": os.cpu_count() or 1, "ram_gb": ram_gb,
        "storage_path": str(path), "storage_free_gb": du[1], "storage_total_gb": du[0],
        "ollama_installed": bool(ollama_bin),
    }


def shutil_disk_usage(p: str):
    import shutil
    try:
        u = shutil.disk_usage(p)
        return round(u.total / 2**30), round(u.free / 2**30)
    except OSError:
        return None, None


def shutil_which(name: str) -> Optional[str]:
    import shutil
    return shutil.which(name)


def ollama_running(url: str) -> bool:
    try:
        http_json(url.rstrip("/") + "/api/tags", timeout=2)
        return True
    except Exception:
        return False


def component_max(hw: Dict[str, Any], cfg: "Config") -> Dict[str, int]:
    return {"vram": hw.get("vram_gb") or 0, "cpu": hw.get("cpu_threads") or 1, "ram": hw.get("ram_gb") or 0,
            "storage": hw.get("storage_free_gb") or 0, "bandwidth": cfg.upload_mbps or 0}


def suggested_share(hw: Dict[str, Any], cfg: "Config") -> Dict[str, int]:
    """A starting point that leaves this computer usable: keep 2 threads, 4 GB RAM, the disk ≥10% free."""
    m = component_max(hw, cfg)
    headroom = max(0, (hw.get("storage_free_gb") or 0) - 0.10 * (hw.get("storage_total_gb") or 0))
    return {"vram": m["vram"], "cpu": max(0, m["cpu"] - 2), "ram": max(0, m["ram"] - 4),
            "storage": int(min(200, headroom // 2)), "bandwidth": m["bandwidth"] // 2}


def fetch_market(oracle_api: str) -> Dict[str, Any]:
    return http_json(oracle_api.rstrip("/") + "/api/market", timeout=8)


def estimate_earnings(allocation: Dict[str, int], hours: float, market: Dict[str, Any], kwh_price: float = 0.0) -> Dict[str, Any]:
    """Same model as the website's provider calculator (estimateEarnings in hardware-pricing.ts)."""
    hours = min(24.0, max(0.0, hours))
    uptime = hours / 24
    comps = {c["id"]: c for c in market.get("components", [])}
    raw = {c["id"]: c["weight"] * float(comps.get(c["id"], {}).get("scarcity", 1)) for c in COMPONENTS}
    total = sum(raw.values()) or 1
    pool = float(market.get("poolUsdPerDay") or 0)
    out, watts, gross = [], 0.0, 0.0
    for c in COMPONENTS:
        mine = float(allocation.get(c["id"], 0))
        online = float(comps.get(c["id"], {}).get("online", 0))
        eff = mine * uptime
        share = eff / (online + eff) if eff > 0 else 0.0
        usd = pool * raw[c["id"]] / total * share
        gross += usd
        watts += mine * c["watts"]
        out.append({"id": c["id"], "share_pct": share * 100, "usd_per_day": usd})
    busy = [min(1.0, 1 / c["coverage"]) if c.get("coverage", 0) > 0 else 1.0 for c in comps.values()] or [1.0]
    busy_frac = max(0.15, sum(busy) / len(busy))
    power = (watts * hours * busy_frac / 1000) * kwh_price if kwh_price > 0 else 0.0
    net = gross - power
    return {"components": out, "gross_per_day": gross, "power_per_day": power, "net_per_day": net, "net_per_month": net * 30}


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
