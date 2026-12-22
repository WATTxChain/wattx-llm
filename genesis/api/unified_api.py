#!/usr/bin/env python3
"""
ViRtUaL_B0Y Unified API
═══════════════════════════════════════════════════════════════════════════════

Complete REST API for the 7-chain X25X Genesis system with IPFS and Ollama.

Endpoints:
  /                     - System status
  /chains               - All chain statistics
  /chains/{chain}       - Specific chain info
  /chains/{chain}/mine  - Mine a block
  /ipfs/add             - Add to IPFS + record on chain
  /ipfs/cat/{cid}       - Get from IPFS + record on chain
  /ipfs/peers           - IPFS peer info
  /llm/generate         - Generate with Ollama + GPU chain proof
  /llm/models           - Available models
  /work/submit          - Submit work to EV-LLM Oracle
  /work/status/{id}     - Check work status
  /verify/{cid}         - Verify CID on-chain

Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9
In Memory of GHOST - April 7, 2025
"""

import asyncio
import hashlib
import json
import os
import subprocess
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, asdict

# FastAPI
try:
    from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse, StreamingResponse, FileResponse, HTMLResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

# Genesis imports
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from genesis.chains.multi_chain import (
    MultiChainManager,
    ChainType,
    BlockData,
    GENESIS_HASH,
    ORIGINAL_GENESIS,
)
from genesis.chains.x25x_proof import (
    X25XProofEngine,
    X25X_VERSION,
    CHAIN_PROFILES,
)
from genesis.chains.ipfs_bridge import IPFSBridge, IPFSResult
from genesis.chains import oracle_sig

# NFT Trait integration
try:
    from genesis.chains.nft_traits import (
        NFTTraitReader,
        MiningGameIntegration,
        NFTTraits,
        MinerProfile,
        Chain as NFTChain,
        CONTRACTS as NFT_CONTRACTS,
    )
    NFT_AVAILABLE = True
except ImportError:
    NFT_AVAILABLE = False

# nuChain zkRollup integration
try:
    from genesis.chains.nuchain_rollup import (
        NuChainRollup,
        L2Transaction,
        TxType,
        BatchStatus,
    )
    from genesis.chains.cysic_prover import (
        CysicProver,
        CysicMiner,
        CircuitType,
        ProofSystem,
    )
    NUCHAIN_AVAILABLE = True
except ImportError:
    NUCHAIN_AVAILABLE = False

# Ollama integration
try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

GENESIS_HOME = os.environ.get('GENESIS_HOME', os.path.expanduser('~/.genesis'))
OLLAMA_HOST = os.environ.get('OLLAMA_HOST', 'http://localhost:11434')
API_HOST = os.environ.get('API_HOST', '0.0.0.0')
API_PORT = int(os.environ.get('API_PORT', '8000'))
ASSETS_DIR = str(Path(__file__).parent.parent / "assets")
API_DIR = str(Path(__file__).parent)


# ═══════════════════════════════════════════════════════════════════════════════
# PYDANTIC MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class MineRequest(BaseModel):
    action: str = "api_mine"
    payload: Dict[str, Any] = {}
    # ≥1: peers reject zero-difficulty blocks (genesis/network/chain_sync.py); ≤4 keeps a request bounded
    difficulty: int = Field(1, ge=1, le=4)

class IPFSAddRequest(BaseModel):
    content: str
    pin: bool = True
    chain: str = "storage"

class LLMGenerateRequest(BaseModel):
    prompt: str
    model: str = "llama3.2"
    stream: bool = False
    mine_proof: bool = True

class WorkSubmitRequest(BaseModel):
    work_type: str
    input_data: Dict[str, Any]
    user_address: str = "0xAPI"

class VerifyRequest(BaseModel):
    cid: str


# ═══════════════════════════════════════════════════════════════════════════════
# RESOURCE SHARING MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class ResourceConfig(BaseModel):
    """Configuration for shared resources"""
    gpu_enabled: bool = False
    gpu_percent: int = 50
    gpu_mode: str = "idle"  # idle, low, medium, high
    cpu_enabled: bool = False
    cpu_percent: int = 30
    cpu_mode: str = "idle"
    ram_enabled: bool = False
    ram_percent: int = 25
    ram_mode: str = "idle"
    storage_enabled: bool = False
    storage_percent: int = 10
    storage_mode: str = "idle"
    network_enabled: bool = False
    network_percent: int = 50
    network_mode: str = "idle"
    max_temp: int = 80
    power_limit: int = 100
    schedule_enabled: bool = False
    schedule_start: str = "22:00"
    schedule_end: str = "06:00"
    auto_pause_on_activity: bool = True


class NodeRegistration(BaseModel):
    """Registration for a remote node"""
    node_name: str
    node_type: str = "worker"  # worker, miner, full
    hardware_specs: Dict[str, Any] = {}
    public_key: Optional[str] = None


class ResourceContribution(BaseModel):
    """Record of a resource contribution"""
    node_id: str
    resource_type: str  # gpu, cpu, memory, storage, network
    amount: float
    duration_seconds: int
    proof_hash: Optional[str] = None


# In-memory storage for resource sharing state
resource_nodes: Dict[str, Dict[str, Any]] = {}
resource_configs: Dict[str, ResourceConfig] = {}
resource_active: Dict[str, bool] = {}

# Resource-sharing state used to live only in memory, so a restart forgot every node,
# its settings and whether it was sharing. Persist it next to the chains.
RESOURCE_STATE_FILE = os.path.join(GENESIS_HOME, "resource_state.json")


def _save_resource_state() -> None:
    try:
        os.makedirs(GENESIS_HOME, exist_ok=True)
        state = {
            "nodes": resource_nodes,
            "configs": {k: v.dict() for k, v in resource_configs.items()},
            "active": resource_active,
        }
        tmp = RESOURCE_STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f, default=str)
        os.replace(tmp, RESOURCE_STATE_FILE)  # atomic: never a half-written file
    except Exception as e:  # persistence must never break an API call
        print(f"[resource] save failed: {e}")


def _load_resource_state() -> None:
    try:
        with open(RESOURCE_STATE_FILE) as f:
            state = json.load(f)
    except FileNotFoundError:
        return
    except Exception as e:
        print(f"[resource] could not read {RESOURCE_STATE_FILE}: {e}")
        return
    resource_nodes.update(state.get("nodes", {}))
    for k, v in state.get("configs", {}).items():
        try:
            resource_configs[k] = ResourceConfig(**v)
        except Exception as e:
            print(f"[resource] bad saved config for {k}: {e}")
    resource_active.update({k: bool(v) for k, v in state.get("active", {}).items()})
    print(f"[resource] restored {len(resource_nodes)} nodes, {sum(resource_active.values())} sharing")


_load_resource_state()


# ═══════════════════════════════════════════════════════════════════════════════
# API APPLICATION
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(
    title="ViRtUaL_B0Y Genesis API",
    description="Unified API for 7-chain X25X Genesis system with IPFS and Ollama",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for 3D models
try:
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")
except Exception:
    pass  # Assets dir may not exist

# Global instances
chain_manager: Optional[MultiChainManager] = None
ipfs_bridge: Optional[IPFSBridge] = None


# ── Merged mining with WATTx ─────────────────────────────────────────────────
from genesis.chains.auxpow import ProofError, from_env as auxpow_from_env  # noqa: E402

aux_manager = None


def _require_aux():
    if aux_manager is None or aux_manager.mode == "off":
        raise HTTPException(status_code=503, detail="Merged mining is disabled (GENESIS_MERGE_MINING=off)")
    return aux_manager


@app.get("/auxpow/work")
async def auxpow_work():
    """Templates for all 7 chains + the commitment the WATTx coinbase must carry (b"GNSS" + root)."""
    return _require_aux().get_work()


@app.post("/auxpow/submit")
async def auxpow_submit(request: Request):
    """
    Submit merged-mining proofs. Body: one proof or {"proofs": [...]}.
    Without X-Aux-Secret, only independently verifiable proofs are accepted
    (native sha256d/scrypt PoW, or a WATTx block confirmed by our node).
    """
    mgr = _require_aux()
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid JSON")
    proofs = body.get("proofs") if isinstance(body, dict) and "proofs" in body else [body]
    if not isinstance(proofs, list) or not proofs or len(proofs) > 7:
        raise HTTPException(status_code=400, detail="1-7 proofs per request")
    attested = mgr.check_secret(request.headers.get("x-aux-secret"))
    results = []
    for p in proofs:
        try:
            results.append(mgr.submit(p, attested_ok=attested))
        except (ProofError, ValueError) as e:
            results.append({"accepted": False, "chain": (p or {}).get("chain"), "reason": str(e)})
    return {"results": results}


@app.get("/auxpow/status")
async def auxpow_status():
    return _require_aux().status()


def _aux_info(chain: str):
    if aux_manager is None or aux_manager.mode == "off":
        return None
    from genesis.chains.auxpow import CHAIN_ALGO
    t = aux_manager.target(chain)
    return {"mode": aux_manager.mode, "algo": CHAIN_ALGO[chain], "target": format(t, "064x"),
            "difficulty": aux_manager.difficulty(t), "mempool": aux_manager.mempool_size(chain)}


# ── Block explorer (read-only) ───────────────────────────────────────────────
from genesis.api.explorer import create_explorer_router  # noqa: E402


def _verify_for_explorer(chain: str, index: int):
    if index == 0:
        return {"valid": True, "message": "Shared genesis block (not mined)"}
    if index == 1:
        return {"valid": True, "message": "Chain fork block (not mined)"}
    ch = chain_manager.get_chain(ChainType(chain))
    block = ch.get_block(index)
    if block is None:
        return None
    try:
        ok, msg = ch.verify_block(block)
    except Exception as e:  # verifier errors shouldn't break the explorer
        ok, msg = False, f"verification error: {e}"
    prev = ch.get_block(index - 1)
    linked = prev is not None and prev.hash == block.previous_hash
    return {"valid": bool(ok and linked), "message": msg if linked else f"{msg}; previous_hash does not link"}


app.include_router(create_explorer_router(lambda: chain_manager, _verify_for_explorer, _aux_info))


# ── Peer-to-peer chain sync (genesis/network/chain_sync.py) ──────────────────
from genesis.network.chain_sync import create_p2p_router, from_env as p2p_from_env  # noqa: E402

p2p_sync = None
app.include_router(create_p2p_router(lambda: p2p_sync))


@app.on_event("startup")
async def startup():
    global chain_manager, ipfs_bridge, aux_manager, p2p_sync
    print(f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                    ViRtUaL_B0Y Genesis API                                ║
║                                                                           ║
║  X25X Version: {X25X_VERSION}                                                      ║
║  Genesis: {GENESIS_HASH[:32]}...                  ║
║                                                                           ║
║  In Memory of GHOST - April 7, 2025                                       ║
╚═══════════════════════════════════════════════════════════════════════════╝
    """)
    chain_manager = MultiChainManager(genesis_home=GENESIS_HOME)

    # Merged mining with WATTx (genesis/chains/auxpow.py)
    aux_manager = auxpow_from_env(chain_manager, GENESIS_HOME)
    if aux_manager.mode != "off":
        for ct in ChainType:
            ch = chain_manager.get_chain(ct)
            ch.aux_verifier = aux_manager.verify_stored
            ch.aux_enqueue = aux_manager.enqueue
            ch.merge_mining_enforced = aux_manager.mode == "enforce"
    print(f"Merged mining: {aux_manager.mode} (WATTx RPC: {'yes' if aux_manager.rpc else 'no'})")

    p2p_sync = p2p_from_env(chain_manager, aux_manager if aux_manager.mode != "off" else None, GENESIS_HOME)
    if p2p_sync:
        p2p_sync.start()
        if os.environ.get("GENESIS_P2P_LISTEN"):
            from genesis.network.chain_sync import serve_p2p_only
            serve_p2p_only(p2p_sync, os.environ["GENESIS_P2P_LISTEN"])

    ipfs_bridge = IPFSBridge(genesis_home=GENESIS_HOME, auto_mine=True, difficulty=1)
    print(f"IPFS Available: {ipfs_bridge.ipfs_available}")
    print(f"API running on http://{API_HOST}:{API_PORT}")


# ═══════════════════════════════════════════════════════════════════════════════
# SYSTEM ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/")
async def root():
    """System status and info"""
    stats = chain_manager.get_stats()
    return {
        "system": "ViRtUaL_B0Y Genesis",
        "version": X25X_VERSION,
        "genesis_hash": GENESIS_HASH,
        "genesis_verified": stats["genesis_verified"],
        "total_chains": stats["total_chains"],
        "total_blocks": stats["total_height"],
        "total_stake": stats["total_stake"],
        "ipfs_available": ipfs_bridge.ipfs_available if ipfs_bridge else False,
        "ollama_host": OLLAMA_HOST,
        "memorial": "In Memory of GHOST - April 7, 2025",
        "endpoints": {
            "chains": "/chains",
            "ipfs": "/ipfs",
            "llm": "/llm",
            "work": "/work",
            "docs": "/docs",
            "mining_room": "/mining-room",
            "dashboard": "/dashboard",
        }
    }


@app.get("/mining-room", response_class=HTMLResponse)
async def mining_room():
    """3D Mining Room visualization (simple/lightweight version)"""
    html_path = Path(API_DIR) / "mining_room_simple.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Mining room not found")


@app.get("/mining-room-full", response_class=HTMLResponse)
async def mining_room_full():
    """3D Mining Room visualization (full version)"""
    html_path = Path(API_DIR) / "mining_room_3d.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Mining room not found")


@app.get("/model-viewer", response_class=HTMLResponse)
async def model_viewer():
    """3D Model viewer for component identification"""
    html_path = Path(API_DIR) / "model_viewer.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Model viewer not found")


@app.get("/model-splitter", response_class=HTMLResponse)
async def model_splitter():
    """3D Model splitter - move parts and export individually"""
    html_path = Path(API_DIR) / "model_splitter.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Model splitter not found")


@app.get("/simple-splitter", response_class=HTMLResponse)
async def simple_splitter():
    """Simple one-click model splitter"""
    html_path = Path(API_DIR) / "simple_splitter.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Simple splitter not found")


@app.get("/nft-prep", response_class=HTMLResponse)
async def nft_prep():
    """NFT Component preparation - name and number parts for minting"""
    html_path = Path(API_DIR) / "nft_prep.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="NFT prep not found")


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    """Web Dashboard"""
    html_path = Path(API_DIR) / "dashboard.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Dashboard not found")


@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.get("/resource-sharing", response_class=HTMLResponse)
async def resource_sharing_page():
    """Resource Sharing configuration page"""
    html_path = Path(API_DIR) / "resource_sharing.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text())
    raise HTTPException(status_code=404, detail="Resource sharing page not found")


# ═══════════════════════════════════════════════════════════════════════════════
# RESOURCE SHARING ENDPOINTS - Connected to 7-Chain System
# ═══════════════════════════════════════════════════════════════════════════════

# Map resource types to chains
RESOURCE_CHAIN_MAP = {
    "gpu": ChainType.GPU,
    "cpu": ChainType.CPU,
    "ram": ChainType.MEMORY,
    "memory": ChainType.MEMORY,
    "storage": ChainType.STORAGE,
    "network": ChainType.NETWORK,
    "input": ChainType.INPUT,
    "output": ChainType.OUTPUT,
}


@app.post("/api/resource/register")
async def register_node(registration: NodeRegistration):
    """Register a new resource sharing node"""
    # Generate node ID
    node_id = hashlib.sha256(
        f"{registration.node_name}{time.time()}{json.dumps(registration.hardware_specs)}".encode()
    ).hexdigest()[:16]

    node_info = {
        "node_id": node_id,
        "node_name": registration.node_name,
        "node_type": registration.node_type,
        "hardware_specs": registration.hardware_specs,
        "public_key": registration.public_key,
        "registered_at": datetime.utcnow().isoformat(),
        "status": "registered",
        "total_contributions": {},
        "earned_rewards": 0,
    }

    resource_nodes[node_id] = node_info
    _save_resource_state()

    # Record registration on network chain
    network_chain = chain_manager.get_chain(ChainType.NETWORK)
    data = BlockData(
        action="node_register",
        payload={
            "node_id": node_id,
            "node_name": registration.node_name,
            "node_type": registration.node_type,
            "hardware_summary": {
                "gpu": registration.hardware_specs.get("gpu", "unknown"),
                "cpu": registration.hardware_specs.get("cpu", "unknown"),
                "ram_gb": registration.hardware_specs.get("ram_gb", 0),
            },
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )
    block = network_chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "node_id": node_id,
        "node_name": registration.node_name,
        "chain": "network",
        "block_index": block.index,
        "block_hash": block.hash,
        "x25x_proof": block.data.x25x_proof,
    }


@app.get("/api/resource/nodes")
async def list_nodes():
    """List all registered resource sharing nodes"""
    return {
        "total_nodes": len(resource_nodes),
        "active_nodes": sum(1 for n in resource_nodes.values() if resource_active.get(n["node_id"], False)),
        "nodes": list(resource_nodes.values()),
    }


@app.get("/api/resource/node/{node_id}")
async def get_node(node_id: str):
    """Get details for a specific node"""
    if node_id not in resource_nodes:
        raise HTTPException(status_code=404, detail=f"Node {node_id} not found")

    node = resource_nodes[node_id]
    node["is_active"] = resource_active.get(node_id, False)
    node["config"] = resource_configs.get(node_id, ResourceConfig()).dict() if node_id in resource_configs else None

    return node


@app.post("/api/resource/config/{node_id}")
async def save_config(node_id: str, config: ResourceConfig):
    """Save resource sharing configuration for a node"""
    if node_id not in resource_nodes:
        # Auto-register local node
        resource_nodes[node_id] = {
            "node_id": node_id,
            "node_name": "local",
            "node_type": "worker",
            "registered_at": datetime.utcnow().isoformat(),
            "status": "registered",
            "total_contributions": {},
            "earned_rewards": 0,
        }

    resource_configs[node_id] = config
    _save_resource_state()

    # Record config update on memory chain (config storage)
    memory_chain = chain_manager.get_chain(ChainType.MEMORY)
    data = BlockData(
        action="resource_config_update",
        payload={
            "node_id": node_id,
            "enabled_resources": {
                "gpu": config.gpu_enabled,
                "cpu": config.cpu_enabled,
                "ram": config.ram_enabled,
                "storage": config.storage_enabled,
                "network": config.network_enabled,
            },
            "percentages": {
                "gpu": config.gpu_percent,
                "cpu": config.cpu_percent,
                "ram": config.ram_percent,
                "storage": config.storage_percent,
                "network": config.network_percent,
            },
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )
    block = memory_chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "node_id": node_id,
        "config": config.dict(),
        "chain": "memory",
        "block_index": block.index,
        "x25x_proof": block.data.x25x_proof,
    }


@app.get("/api/resource/config/{node_id}")
async def get_config(node_id: str):
    """Get resource sharing configuration for a node"""
    config = resource_configs.get(node_id, ResourceConfig())
    return {
        "node_id": node_id,
        "config": config.dict(),
        "is_active": resource_active.get(node_id, False),
    }


@app.post("/api/resource/start/{node_id}")
async def start_sharing(node_id: str):
    """Start resource sharing for a node"""
    if node_id not in resource_configs:
        raise HTTPException(status_code=400, detail="Node configuration not found. Save config first.")

    config = resource_configs[node_id]
    resource_active[node_id] = True

    # Update node status
    if node_id in resource_nodes:
        resource_nodes[node_id]["status"] = "active"
        resource_nodes[node_id]["started_at"] = datetime.utcnow().isoformat()
    _save_resource_state()

    # Record start event on each enabled chain
    chains_activated = []

    if config.gpu_enabled:
        chain = chain_manager.get_chain(ChainType.GPU)
        data = BlockData(
            action="resource_share_start",
            payload={"node_id": node_id, "resource": "gpu", "percent": config.gpu_percent, "mode": config.gpu_mode},
            encrypted=False,
        )
        block = chain.mine_block(data, difficulty=1, use_x25x=True)
        chains_activated.append({"chain": "gpu", "block": block.index})

    if config.cpu_enabled:
        chain = chain_manager.get_chain(ChainType.CPU)
        data = BlockData(
            action="resource_share_start",
            payload={"node_id": node_id, "resource": "cpu", "percent": config.cpu_percent, "mode": config.cpu_mode},
            encrypted=False,
        )
        block = chain.mine_block(data, difficulty=1, use_x25x=True)
        chains_activated.append({"chain": "cpu", "block": block.index})

    if config.ram_enabled:
        chain = chain_manager.get_chain(ChainType.MEMORY)
        data = BlockData(
            action="resource_share_start",
            payload={"node_id": node_id, "resource": "memory", "percent": config.ram_percent, "mode": config.ram_mode},
            encrypted=False,
        )
        block = chain.mine_block(data, difficulty=1, use_x25x=True)
        chains_activated.append({"chain": "memory", "block": block.index})

    if config.storage_enabled:
        chain = chain_manager.get_chain(ChainType.STORAGE)
        data = BlockData(
            action="resource_share_start",
            payload={"node_id": node_id, "resource": "storage", "percent": config.storage_percent, "mode": config.storage_mode},
            encrypted=False,
        )
        block = chain.mine_block(data, difficulty=1, use_x25x=True)
        chains_activated.append({"chain": "storage", "block": block.index})

    if config.network_enabled:
        chain = chain_manager.get_chain(ChainType.NETWORK)
        data = BlockData(
            action="resource_share_start",
            payload={"node_id": node_id, "resource": "network", "percent": config.network_percent, "mode": config.network_mode},
            encrypted=False,
        )
        block = chain.mine_block(data, difficulty=1, use_x25x=True)
        chains_activated.append({"chain": "network", "block": block.index})

    return {
        "success": True,
        "node_id": node_id,
        "status": "active",
        "chains_activated": chains_activated,
        "started_at": resource_nodes.get(node_id, {}).get("started_at"),
    }


@app.post("/api/resource/stop/{node_id}")
async def stop_sharing(node_id: str):
    """Stop resource sharing for a node"""
    if node_id not in resource_active or not resource_active[node_id]:
        raise HTTPException(status_code=400, detail="Node is not currently sharing")

    resource_active[node_id] = False

    if node_id in resource_nodes:
        resource_nodes[node_id]["status"] = "stopped"
        resource_nodes[node_id]["stopped_at"] = datetime.utcnow().isoformat()
    _save_resource_state()

    # Record stop on network chain
    network_chain = chain_manager.get_chain(ChainType.NETWORK)
    data = BlockData(
        action="resource_share_stop",
        payload={
            "node_id": node_id,
            "stopped_at": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )
    block = network_chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "node_id": node_id,
        "status": "stopped",
        "chain": "network",
        "block_index": block.index,
    }


@app.get("/api/resource/status/{node_id}")
async def get_sharing_status(node_id: str):
    """Get current resource sharing status for a node"""
    node = resource_nodes.get(node_id)
    config = resource_configs.get(node_id)
    is_active = resource_active.get(node_id, False)

    if not node:
        return {
            "node_id": node_id,
            "registered": False,
            "is_active": False,
        }

    return {
        "node_id": node_id,
        "registered": True,
        "node_name": node.get("node_name"),
        "is_active": is_active,
        "status": node.get("status"),
        "started_at": node.get("started_at"),
        "stopped_at": node.get("stopped_at"),
        "config": config.dict() if config else None,
        "total_contributions": node.get("total_contributions", {}),
        "earned_rewards": node.get("earned_rewards", 0),
    }


@app.post("/api/resource/contribute")
async def record_contribution(contribution: ResourceContribution):
    """Record a resource contribution and mine proof to appropriate chain"""
    chain_type = RESOURCE_CHAIN_MAP.get(contribution.resource_type.lower())
    if not chain_type:
        raise HTTPException(status_code=400, detail=f"Unknown resource type: {contribution.resource_type}")

    # Verify node exists
    if contribution.node_id not in resource_nodes:
        raise HTTPException(status_code=404, detail=f"Node {contribution.node_id} not found")

    chain = chain_manager.get_chain(chain_type)

    # Calculate reward based on contribution
    base_reward = contribution.amount * contribution.duration_seconds / 3600  # per hour

    # Apply chain-specific multipliers
    chain_multipliers = {
        "gpu": 2.0,      # GPU work is valuable
        "cpu": 1.0,      # Base rate
        "memory": 0.8,   # Memory is cheap
        "storage": 0.5,  # Storage is very cheap
        "network": 1.5,  # Network helps the whole system
    }

    reward = base_reward * chain_multipliers.get(contribution.resource_type.lower(), 1.0)

    # Update node's contribution tracking
    node = resource_nodes[contribution.node_id]
    if contribution.resource_type not in node["total_contributions"]:
        node["total_contributions"][contribution.resource_type] = 0
    node["total_contributions"][contribution.resource_type] += contribution.amount
    node["earned_rewards"] = node.get("earned_rewards", 0) + reward
    _save_resource_state()

    # Mine contribution proof to appropriate chain
    data = BlockData(
        action="resource_contribution",
        payload={
            "node_id": contribution.node_id,
            "resource_type": contribution.resource_type,
            "amount": contribution.amount,
            "duration_seconds": contribution.duration_seconds,
            "reward": reward,
            "proof_hash": contribution.proof_hash,
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )

    block = chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "node_id": contribution.node_id,
        "resource_type": contribution.resource_type,
        "chain": chain_type.value,
        "reward": reward,
        "total_earned": node["earned_rewards"],
        "block_index": block.index,
        "block_hash": block.hash,
        "x25x_proof": block.data.x25x_proof,
    }


@app.get("/api/resource/stats")
async def get_resource_stats():
    """Get overall resource sharing statistics"""
    total_contributions = {}
    total_rewards = 0

    for node in resource_nodes.values():
        for resource_type, amount in node.get("total_contributions", {}).items():
            if resource_type not in total_contributions:
                total_contributions[resource_type] = 0
            total_contributions[resource_type] += amount
        total_rewards += node.get("earned_rewards", 0)

    # Get chain stats
    chain_stats = {}
    for resource_type, chain_type in RESOURCE_CHAIN_MAP.items():
        try:
            chain = chain_manager.get_chain(chain_type)
            chain_stats[resource_type] = {
                "chain": chain_type.value,
                "height": chain.get_height(),
                "total_stake": chain.get_total_stake(),
            }
        except Exception:
            pass

    return {
        "total_nodes": len(resource_nodes),
        "active_nodes": sum(1 for n in resource_active.values() if n),
        "total_contributions": total_contributions,
        "total_rewards_distributed": total_rewards,
        "chain_stats": chain_stats,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NFT STAKING - Pair NFTs with Hash Power as Stake Weight
# ═══════════════════════════════════════════════════════════════════════════════

# In-memory NFT staking state
nft_stakes: Dict[str, Dict[str, Any]] = {}  # wallet -> {nfts: [...], total_stake: ..., chains: [...]}


class NFTStakeRequest(BaseModel):
    """Request to stake an NFT for hash power equivalent"""
    wallet: str
    token_id: int
    chains: List[str] = ["gpu", "cpu"]  # Which chains to stake on
    lock_duration_days: int = 0  # Optional lock for bonus


class NFTUnstakeRequest(BaseModel):
    """Request to unstake an NFT"""
    wallet: str
    token_id: int


@app.post("/api/nft-stake/pair")
async def stake_nft_for_hashpower(request: NFTStakeRequest):
    """
    Pair an NFT with equivalent hash power as stake weight on PoS chains.
    NFT traits (hashrate, efficiency) determine stake weight.
    Works with WATTx (Storage chain) and bitnet (Network chain).
    """
    # Get NFT traits to determine hash power
    nft_hashrate = 100  # Default base hashrate
    nft_efficiency = 1.0
    nft_name = f"Token #{request.token_id}"

    if NFT_AVAILABLE:
        try:
            reader = NFTTraitReader(NFTChain.POLYGON)
            specs = reader.get_specs(request.token_id)
            if specs:
                traits = reader.decode_specs_offline(request.token_id, specs)
                nft_hashrate = traits.hashrate
                nft_efficiency = traits.efficiency / 100.0
                nft_name = traits.name or nft_name
        except Exception as e:
            print(f"Could not fetch NFT traits: {e}")

    # Calculate stake weight from hash power
    # Hash power directly translates to stake weight
    # Efficiency provides a multiplier bonus
    base_stake = nft_hashrate * 1000  # 1 hashrate = 1000 stake units
    efficiency_bonus = 1 + (nft_efficiency - 1) * 0.5  # Efficiency gives up to 50% bonus
    lock_bonus = 1 + (request.lock_duration_days / 365) * 0.25  # Up to 25% bonus for 1 year lock

    total_stake_weight = int(base_stake * efficiency_bonus * lock_bonus)

    # Initialize wallet if needed
    if request.wallet not in nft_stakes:
        nft_stakes[request.wallet] = {
            "nfts": [],
            "total_stake": 0,
            "chain_stakes": {},
            "total_earned": 0,
        }

    # Check if already staked
    existing = next((n for n in nft_stakes[request.wallet]["nfts"] if n["token_id"] == request.token_id), None)
    if existing:
        raise HTTPException(status_code=400, detail=f"Token #{request.token_id} is already staked")

    # Record the stake
    stake_record = {
        "token_id": request.token_id,
        "name": nft_name,
        "hashrate": nft_hashrate,
        "efficiency": nft_efficiency,
        "stake_weight": total_stake_weight,
        "chains": request.chains,
        "lock_until": datetime.utcnow().isoformat() if request.lock_duration_days == 0 else
                      (datetime.utcnow().replace(day=datetime.utcnow().day + request.lock_duration_days)).isoformat(),
        "staked_at": datetime.utcnow().isoformat(),
    }

    nft_stakes[request.wallet]["nfts"].append(stake_record)
    nft_stakes[request.wallet]["total_stake"] += total_stake_weight

    # Update per-chain stakes
    for chain_name in request.chains:
        if chain_name not in nft_stakes[request.wallet]["chain_stakes"]:
            nft_stakes[request.wallet]["chain_stakes"][chain_name] = 0
        nft_stakes[request.wallet]["chain_stakes"][chain_name] += total_stake_weight

    # Record stake on each selected chain
    chain_blocks = []
    chain_map = {
        "gpu": ChainType.GPU,
        "cpu": ChainType.CPU,
        "memory": ChainType.MEMORY,
        "storage": ChainType.STORAGE,  # WATTx
        "network": ChainType.NETWORK,  # bitnet
    }

    for chain_name in request.chains:
        chain_type = chain_map.get(chain_name.lower())
        if chain_type:
            chain = chain_manager.get_chain(chain_type)
            data = BlockData(
                action="nft_stake",
                payload={
                    "wallet": request.wallet,
                    "token_id": request.token_id,
                    "nft_name": nft_name,
                    "hashrate": nft_hashrate,
                    "efficiency": nft_efficiency,
                    "stake_weight": total_stake_weight,
                    "lock_duration_days": request.lock_duration_days,
                    "timestamp": datetime.utcnow().isoformat(),
                },
                encrypted=False,
            )
            block = chain.mine_block(data, difficulty=1, use_x25x=True)
            chain_blocks.append({
                "chain": chain_name,
                "block_index": block.index,
                "block_hash": block.hash,
            })

    return {
        "success": True,
        "wallet": request.wallet,
        "token_id": request.token_id,
        "nft_name": nft_name,
        "hashrate": nft_hashrate,
        "efficiency": nft_efficiency,
        "stake_weight": total_stake_weight,
        "chains": request.chains,
        "bonuses": {
            "efficiency_bonus": f"{(efficiency_bonus - 1) * 100:.1f}%",
            "lock_bonus": f"{(lock_bonus - 1) * 100:.1f}%",
        },
        "chain_blocks": chain_blocks,
    }


@app.post("/api/nft-stake/unpair")
async def unstake_nft(request: NFTUnstakeRequest):
    """Remove an NFT from staking"""
    if request.wallet not in nft_stakes:
        raise HTTPException(status_code=404, detail="Wallet has no staked NFTs")

    wallet_stakes = nft_stakes[request.wallet]
    stake_record = next((n for n in wallet_stakes["nfts"] if n["token_id"] == request.token_id), None)

    if not stake_record:
        raise HTTPException(status_code=404, detail=f"Token #{request.token_id} is not staked")

    # Check lock period
    lock_until = datetime.fromisoformat(stake_record["lock_until"])
    if lock_until > datetime.utcnow():
        raise HTTPException(
            status_code=400,
            detail=f"Token is locked until {stake_record['lock_until']}"
        )

    # Remove stake
    wallet_stakes["nfts"].remove(stake_record)
    wallet_stakes["total_stake"] -= stake_record["stake_weight"]

    # Update per-chain stakes
    for chain_name in stake_record["chains"]:
        if chain_name in wallet_stakes["chain_stakes"]:
            wallet_stakes["chain_stakes"][chain_name] -= stake_record["stake_weight"]

    # Record unstake on network chain
    network_chain = chain_manager.get_chain(ChainType.NETWORK)
    data = BlockData(
        action="nft_unstake",
        payload={
            "wallet": request.wallet,
            "token_id": request.token_id,
            "stake_weight_removed": stake_record["stake_weight"],
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )
    block = network_chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "wallet": request.wallet,
        "token_id": request.token_id,
        "stake_weight_removed": stake_record["stake_weight"],
        "remaining_stake": wallet_stakes["total_stake"],
        "block_index": block.index,
    }


@app.get("/api/nft-stake/wallet/{wallet}")
async def get_wallet_stakes(wallet: str):
    """Get all NFT stakes for a wallet"""
    if wallet not in nft_stakes:
        return {
            "wallet": wallet,
            "total_stake": 0,
            "nfts": [],
            "chain_stakes": {},
            "total_earned": 0,
        }

    wallet_data = nft_stakes[wallet]

    return {
        "wallet": wallet,
        "total_stake": wallet_data["total_stake"],
        "nfts": wallet_data["nfts"],
        "chain_stakes": wallet_data["chain_stakes"],
        "total_earned": wallet_data["total_earned"],
    }


@app.get("/api/nft-stake/stats")
async def get_nft_stake_stats():
    """Get overall NFT staking statistics"""
    total_staked_nfts = 0
    total_stake_weight = 0
    total_stakers = len(nft_stakes)
    chain_totals = {}

    for wallet_data in nft_stakes.values():
        total_staked_nfts += len(wallet_data["nfts"])
        total_stake_weight += wallet_data["total_stake"]

        for chain, stake in wallet_data.get("chain_stakes", {}).items():
            if chain not in chain_totals:
                chain_totals[chain] = 0
            chain_totals[chain] += stake

    return {
        "total_stakers": total_stakers,
        "total_staked_nfts": total_staked_nfts,
        "total_stake_weight": total_stake_weight,
        "chain_totals": chain_totals,
        "supported_chains": ["gpu", "cpu", "memory", "storage", "network"],
    }


@app.post("/api/nft-stake/claim-rewards/{wallet}")
async def claim_staking_rewards(wallet: str):
    """Claim accumulated staking rewards for a wallet"""
    if wallet not in nft_stakes:
        raise HTTPException(status_code=404, detail="Wallet has no staked NFTs")

    wallet_data = nft_stakes[wallet]

    # Calculate rewards based on stake weight and time staked
    total_rewards = 0
    for nft in wallet_data["nfts"]:
        staked_at = datetime.fromisoformat(nft["staked_at"])
        hours_staked = (datetime.utcnow() - staked_at).total_seconds() / 3600
        # Base rate: 1 WATT per 10000 stake weight per hour
        reward = (nft["stake_weight"] / 10000) * hours_staked * 0.1
        total_rewards += reward

    # Subtract already claimed
    claimable = total_rewards - wallet_data.get("total_earned", 0)

    if claimable <= 0:
        return {
            "wallet": wallet,
            "claimable": 0,
            "message": "No rewards to claim yet",
        }

    # Update claimed amount
    wallet_data["total_earned"] = total_rewards

    # Record claim on storage chain (WATTx)
    storage_chain = chain_manager.get_chain(ChainType.STORAGE)
    data = BlockData(
        action="stake_reward_claim",
        payload={
            "wallet": wallet,
            "amount": claimable,
            "total_stake": wallet_data["total_stake"],
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )
    block = storage_chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "wallet": wallet,
        "claimed_amount": claimable,
        "total_earned": total_rewards,
        "chain": "storage",
        "block_index": block.index,
        "block_hash": block.hash,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# CHAIN ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/chains")
async def get_chains():
    """Get all chain statistics"""
    stats = chain_manager.get_stats()

    # Add X25X profile info
    for chain_name in stats["chains"]:
        profile = CHAIN_PROFILES.get(chain_name, {})
        if profile:
            stats["chains"][chain_name]["x25x"] = {
                "name": profile.name,
                "mode": profile.chain_mode,
                "algorithms": [a.value for a in profile.primary_algorithms],
            }

    return stats


@app.get("/chains/{chain_type}")
async def get_chain(chain_type: str):
    """Get specific chain info"""
    try:
        ct = ChainType(chain_type.lower())
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Unknown chain: {chain_type}")

    chain = chain_manager.get_chain(ct)
    profile = CHAIN_PROFILES.get(chain_type.lower())

    # Get recent blocks
    recent_blocks = []
    for block in chain.get_recent_blocks(10):
        recent_blocks.append({
            "index": block.index,
            "hash": block.hash,
            "action": block.data.action if block.data else None,
            "timestamp": block.timestamp,
            "stake_value": block.stake_value,
            "has_x25x_proof": bool(block.data.x25x_proof) if block.data else False,
        })

    return {
        "chain_type": chain_type,
        "height": chain.get_height(),
        "total_stake": chain.get_total_stake(),
        "genesis_hash": GENESIS_HASH,
        "fork_hash": chain.get_fork_block().hash if chain.get_fork_block() else None,
        "x25x": {
            "name": profile.name if profile else None,
            "mode": profile.chain_mode if profile else None,
            "algorithms": [a.value for a in profile.primary_algorithms] if profile else [],
        },
        "recent_blocks": recent_blocks,
    }


@app.post("/chains/{chain_type}/mine")
async def mine_block(chain_type: str, request: MineRequest):
    """Mine a new block on specified chain"""
    try:
        ct = ChainType(chain_type.lower())
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Unknown chain: {chain_type}")

    chain = chain_manager.get_chain(ct)

    # Oracle-type records must carry the oracle's signature (genesis/chains/oracle_sig.py),
    # so nothing else that can reach this API can write records that look like the oracle's.
    if oracle_sig.enabled() and oracle_sig.is_oracle_record(request.action, request.payload):
        ok, why = oracle_sig.verify(ct.value, request.action, dict(request.payload), check_age=True)
        if not ok:
            raise HTTPException(status_code=403, detail=f"oracle record rejected: {why}")

    data = BlockData(
        action=request.action,
        payload={
            **request.payload,
            "api_timestamp": datetime.utcnow().isoformat(),
            "x25x_version": X25X_VERSION,
        },
        encrypted=False,
    )

    start = time.time()
    block = chain.mine_block(data, difficulty=request.difficulty, use_x25x=True)
    elapsed = time.time() - start

    return {
        "success": True,
        "chain": chain_type,
        "block": {
            "index": block.index,
            "hash": block.hash,
            "previous_hash": block.previous_hash,
            "nonce": block.nonce,
            "timestamp": block.timestamp,
            "stake_value": block.stake_value,
        },
        "x25x_proof": block.data.x25x_proof,
        "mining_time": elapsed,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# IPFS ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/ipfs/add")
async def ipfs_add(request: IPFSAddRequest):
    """Add content to IPFS and record on chain"""
    if not ipfs_bridge.ipfs_available:
        raise HTTPException(status_code=503, detail="IPFS not available")

    result = ipfs_bridge.add(request.content)

    return {
        "success": result.success,
        "cid": result.cid,
        "size": result.size,
        "chain": result.chain_type,
        "block_index": result.block_index,
        "block_hash": result.block_hash,
        "x25x_proof": result.x25x_proof,
        "time": result.total_time,
        "error": result.error,
    }


@app.get("/ipfs/cat/{cid}")
async def ipfs_cat(cid: str):
    """Get content from IPFS and record access on chain"""
    if not ipfs_bridge.ipfs_available:
        raise HTTPException(status_code=503, detail="IPFS not available")

    result = ipfs_bridge.cat(cid)

    if not result.success:
        raise HTTPException(status_code=404, detail=result.error)

    return {
        "success": True,
        "cid": cid,
        "data": result.data.decode('utf-8', errors='replace') if result.data else None,
        "size": result.size,
        "chain": result.chain_type,
        "block_index": result.block_index,
        "x25x_proof": result.x25x_proof,
    }


@app.get("/ipfs/peers")
async def ipfs_peers():
    """Get IPFS peer information"""
    if not ipfs_bridge.ipfs_available:
        raise HTTPException(status_code=503, detail="IPFS not available")

    result = ipfs_bridge.peers()

    return {
        "success": result.success,
        "peer_count": result.size,
        "chain": result.chain_type,
        "block_index": result.block_index,
    }


@app.get("/ipfs/verify/{cid}")
async def ipfs_verify(cid: str):
    """Verify a CID exists on-chain"""
    verification = ipfs_bridge.verify_cid(cid)
    return verification


# ═══════════════════════════════════════════════════════════════════════════════
# LLM / OLLAMA ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/llm/models")
async def llm_models():
    """Get available Ollama models"""
    if not HTTPX_AVAILABLE:
        raise HTTPException(status_code=503, detail="httpx not installed")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{OLLAMA_HOST}/api/tags", timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(status_code=response.status_code, detail="Ollama error")
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="Ollama not available")


@app.post("/llm/generate")
async def llm_generate(request: LLMGenerateRequest):
    """Generate text with Ollama and mine proof to GPU chain"""
    if not HTTPX_AVAILABLE:
        raise HTTPException(status_code=503, detail="httpx not installed")

    start_time = time.time()

    # Call Ollama
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OLLAMA_HOST}/api/generate",
                json={
                    "model": request.model,
                    "prompt": request.prompt,
                    "stream": False,
                },
                timeout=120,
            )

            if response.status_code != 200:
                raise HTTPException(status_code=response.status_code, detail="Ollama error")

            ollama_result = response.json()
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="Ollama not available")

    inference_time = time.time() - start_time

    # Mine proof to GPU chain
    block_info = None
    if request.mine_proof:
        gpu_chain = chain_manager.get_chain(ChainType.GPU)

        data = BlockData(
            action="llm_inference",
            payload={
                "model": request.model,
                "prompt_hash": hashlib.sha256(request.prompt.encode()).hexdigest(),
                "response_hash": hashlib.sha256(ollama_result.get("response", "").encode()).hexdigest(),
                "inference_time": inference_time,
                "eval_count": ollama_result.get("eval_count", 0),
                "timestamp": datetime.utcnow().isoformat(),
            },
            encrypted=False,
        )

        block = gpu_chain.mine_block(data, difficulty=1, use_x25x=True)

        block_info = {
            "chain": "gpu",
            "block_index": block.index,
            "block_hash": block.hash,
            "x25x_proof": block.data.x25x_proof,
        }

    return {
        "success": True,
        "model": request.model,
        "response": ollama_result.get("response", ""),
        "inference_time": inference_time,
        "eval_count": ollama_result.get("eval_count", 0),
        "block": block_info,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# WORK / EV-LLM ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/work/submit")
async def work_submit(request: WorkSubmitRequest):
    """Submit work to appropriate chain based on work type"""

    # Map work types to chains
    work_chain_map = {
        "inference": ChainType.GPU,
        "training": ChainType.GPU,
        "embedding": ChainType.GPU,
        "hash": ChainType.CPU,
        "verify": ChainType.CPU,
        "cache": ChainType.MEMORY,
        "store": ChainType.STORAGE,
        "retrieve": ChainType.MEMORY,
        "transfer": ChainType.NETWORK,
        "ingest": ChainType.INPUT,
        "export": ChainType.OUTPUT,
    }

    chain_type = work_chain_map.get(request.work_type.lower(), ChainType.CPU)
    chain = chain_manager.get_chain(chain_type)

    # Create work record
    work_id = hashlib.sha256(
        f"{request.user_address}{time.time()}{json.dumps(request.input_data)}".encode()
    ).hexdigest()[:16]

    data = BlockData(
        action=f"work_{request.work_type}",
        payload={
            "work_id": work_id,
            "work_type": request.work_type,
            "user_address": request.user_address,
            "input_hash": hashlib.sha256(json.dumps(request.input_data).encode()).hexdigest(),
            "status": "submitted",
            "timestamp": datetime.utcnow().isoformat(),
        },
        encrypted=False,
    )

    block = chain.mine_block(data, difficulty=1, use_x25x=True)

    return {
        "success": True,
        "work_id": work_id,
        "work_type": request.work_type,
        "chain": chain_type.value,
        "block_index": block.index,
        "block_hash": block.hash,
        "x25x_proof": block.data.x25x_proof,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NFT TRAIT ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/nft/contracts")
async def nft_contracts():
    """Get Mining Game contract addresses for both chains"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    return {
        "polygon": {
            "nft": "0x970a8b10147e3459d3cbf56329b76ac18d329728",
            "watt": "0xE960d5076cd3169C343Ee287A2c3380A222e5839",
            "staking": "0xcbfcA68D10B2ec60a0FB2Bc58F7F0Bfd32CD5275",
            "chain_id": 137,
        },
        "altcoinchain": {
            "nft": "0xf9670e5D46834561813CA79854B3d7147BBbFfb2",
            "watt": "0x6645143e49B3a15d8F205658903a55E520444698",
            "staking": "0xe463045318393095F11ed39f1a98332aBCc1A7b1",
            "chain_id": 2330,
        },
    }


@app.get("/nft/decode/{token_id}")
async def nft_decode(token_id: int, specs: Optional[int] = None):
    """Decode NFT specs into traits"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    reader = NFTTraitReader(NFTChain.POLYGON)

    # Use provided specs or fetch from contract
    if specs is None:
        specs = reader.get_specs(token_id)

    if specs is None:
        raise HTTPException(status_code=404, detail=f"Token {token_id} not found")

    traits = reader.decode_specs_offline(token_id, specs)

    return {
        "token_id": token_id,
        "specs": specs,
        "traits": traits.to_dict(),
    }


@app.get("/nft/profile/{wallet}")
async def nft_profile(wallet: str, chain: str = "polygon"):
    """Get mining profile for a wallet based on owned NFTs"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    try:
        nft_chain = NFTChain.POLYGON if chain.lower() == "polygon" else NFTChain.ALTCOINCHAIN
        reader = NFTTraitReader(nft_chain)
        profile = reader.get_miner_profile(wallet, max_token_id=50)

        return {
            "wallet": wallet,
            "chain": chain,
            "profile": profile.to_dict(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/nft/profile/{wallet}/combined")
async def nft_profile_combined(wallet: str):
    """Get combined mining profile from both Polygon and Altcoinchain"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    try:
        integration = MiningGameIntegration()
        profile = integration.get_combined_profile(wallet)

        return {
            "wallet": wallet,
            "chains": ["polygon", "altcoinchain"],
            "profile": profile.to_dict(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/nft/mining-params/{wallet}")
async def nft_mining_params(wallet: str, base_difficulty: int = 2):
    """Get X25X mining parameters adjusted for NFT traits"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    try:
        integration = MiningGameIntegration()
        params = integration.apply_to_x25x_mining(wallet, base_difficulty)

        return params
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class NFTMineRequest(BaseModel):
    wallet: str
    action: str = "nft_mine"
    payload: Optional[Dict[str, Any]] = None


@app.post("/nft/mine/{chain_type}")
async def nft_mine(chain_type: str, request: NFTMineRequest):
    """Mine a block with NFT trait modifiers applied"""
    if not NFT_AVAILABLE:
        raise HTTPException(status_code=503, detail="NFT module not available")

    try:
        # Get chain
        chain_enum = ChainType(chain_type.lower())
        chain = chain_manager.get_chain(chain_enum)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid chain: {chain_type}")

    # Get NFT mining params
    integration = MiningGameIntegration()
    params = integration.apply_to_x25x_mining(request.wallet, base_difficulty=2)

    # Apply chain-specific bonus
    chain_bonus = params["chain_bonuses"].get(chain_type.lower(), 1.0)
    adjusted_difficulty = max(1, int(params["x25x_parameters"]["adjusted_difficulty"] / chain_bonus))

    # Mine with adjusted difficulty
    data = BlockData(
        action=request.action,
        payload={
            "wallet": request.wallet,
            "nft_modifiers": params["x25x_parameters"],
            "chain_bonus": chain_bonus,
            **(request.payload or {}),
        },
        encrypted=False,
    )

    start_time = time.time()
    block = chain.mine_block(data, difficulty=adjusted_difficulty, use_x25x=True)
    mine_time = time.time() - start_time

    return {
        "success": True,
        "wallet": request.wallet,
        "chain": chain_type,
        "block_index": block.index,
        "block_hash": block.hash,
        "adjusted_difficulty": adjusted_difficulty,
        "chain_bonus": chain_bonus,
        "nft_modifiers": params["x25x_parameters"],
        "x25x_proof": block.data.x25x_proof,
        "mine_time": mine_time,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NUCHAIN ZKROLLUP ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

# Initialize nuChain rollup
nuchain_rollup = None
cysic_prover = None
cysic_miner = None

if NUCHAIN_AVAILABLE:
    nuchain_rollup = NuChainRollup()
    nuchain_rollup.set_chain_manager(chain_manager)
    cysic_prover = CysicProver()
    cysic_miner = CysicMiner(cysic_prover)


@app.get("/nuchain/status")
async def nuchain_status():
    """Get nuChain zkRollup status"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    return nuchain_rollup.get_status()


@app.get("/nuchain/account/{address}")
async def nuchain_account(address: str):
    """Get L2 account state"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    account = nuchain_rollup.get_account(address)
    return {
        "address": account.address,
        "balance": account.balance,
        "nonce": account.nonce,
        "staked_nfts": account.staked_nfts,
        "watt_earned": account.watt_earned,
        "mining_power": account.mining_power,
    }


class L2TransferRequest(BaseModel):
    from_addr: str
    to_addr: str
    value: int
    nonce: int
    gas_limit: int = 21000
    gas_price: int = 1000000000


@app.post("/nuchain/transfer")
async def nuchain_transfer(request: L2TransferRequest):
    """Submit L2 transfer transaction"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    tx = L2Transaction(
        tx_hash="",
        tx_type=TxType.TRANSFER,
        from_addr=request.from_addr,
        to_addr=request.to_addr,
        value=request.value,
        data=b"",
        nonce=request.nonce,
        gas_limit=request.gas_limit,
        gas_price=request.gas_price,
        signature=b"",
    )

    try:
        tx_hash = nuchain_rollup.submit_transaction(tx)
        return {
            "success": True,
            "tx_hash": tx_hash,
            "mempool_size": len(nuchain_rollup.mempool),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class L2DepositRequest(BaseModel):
    from_l1: str
    to_l2: str
    amount: int
    l1_tx_hash: str


@app.post("/nuchain/deposit")
async def nuchain_deposit(request: L2DepositRequest):
    """Process deposit from L1 to L2"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    try:
        tx_hash = nuchain_rollup.process_deposit(
            from_l1=request.from_l1,
            to_l2=request.to_l2,
            amount=request.amount,
            l1_tx_hash=request.l1_tx_hash,
        )
        account = nuchain_rollup.get_account(request.to_l2)
        return {
            "success": True,
            "l2_tx_hash": tx_hash,
            "new_balance": account.balance,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class L2WithdrawRequest(BaseModel):
    from_addr: str
    amount: int
    nonce: int


@app.post("/nuchain/withdraw")
async def nuchain_withdraw(request: L2WithdrawRequest):
    """Initiate withdrawal from L2 to L1"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    tx = L2Transaction(
        tx_hash="",
        tx_type=TxType.WITHDRAW,
        from_addr=request.from_addr,
        to_addr="0x" + "0" * 40,
        value=request.amount,
        data=b"",
        nonce=request.nonce,
        gas_limit=21000,
        gas_price=0,
        signature=b"",
    )

    try:
        tx_hash = nuchain_rollup.submit_transaction(tx)
        return {
            "success": True,
            "tx_hash": tx_hash,
            "pending_withdrawals": len(nuchain_rollup.pending_withdrawals),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/nuchain/batch/create")
async def nuchain_create_batch(sequencer: str = None):
    """Create a new transaction batch"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    try:
        batch = nuchain_rollup.create_batch(sequencer=sequencer)
        return batch.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/nuchain/batch/{batch_id}")
async def nuchain_get_batch(batch_id: int):
    """Get batch details"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    batch = nuchain_rollup.batches.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} not found")

    return batch.to_dict()


@app.post("/nuchain/batch/{batch_id}/prove")
async def nuchain_prove_batch(batch_id: int, use_cysic: bool = True):
    """Generate ZK proof for a batch"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    try:
        proof = nuchain_rollup.generate_proof(batch_id, use_cysic=use_cysic)
        return {
            "success": True,
            "batch_id": batch_id,
            "proof_hash": proof.proof_hash(),
            "proof_system": proof.proof_system,
            "cysic_accelerated": proof.cysic_accelerated,
            "compute_time_ms": proof.compute_time_ms,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/nuchain/batch/{batch_id}/submit")
async def nuchain_submit_batch(batch_id: int):
    """Submit batch proof to L1"""
    if not NUCHAIN_AVAILABLE or not nuchain_rollup:
        raise HTTPException(status_code=503, detail="nuChain not available")

    try:
        result = nuchain_rollup.submit_to_l1(batch_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# CYSIC PROVER ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/cysic/status")
async def cysic_status():
    """Get Cysic prover status"""
    if not NUCHAIN_AVAILABLE or not cysic_prover:
        raise HTTPException(status_code=503, detail="Cysic prover not available")

    return cysic_prover.get_stats()


@app.get("/cysic/hardware")
async def cysic_hardware():
    """Get Cysic hardware status"""
    if not NUCHAIN_AVAILABLE or not cysic_prover:
        raise HTTPException(status_code=503, detail="Cysic prover not available")

    return cysic_prover.get_hardware_status()


class CysicProofRequest(BaseModel):
    wallet: str
    circuit_type: str = "balance_transfer"
    public_inputs: List[str]


@app.post("/cysic/prove")
async def cysic_prove(request: CysicProofRequest):
    """Generate ZK proof with Cysic hardware"""
    if not NUCHAIN_AVAILABLE or not cysic_miner:
        raise HTTPException(status_code=503, detail="Cysic prover not available")

    try:
        circuit = CircuitType(request.circuit_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid circuit type: {request.circuit_type}")

    # Register NFT bonuses if available
    if NFT_AVAILABLE:
        try:
            integration = MiningGameIntegration()
            profile = integration.get_combined_profile(request.wallet)
            modifiers = profile.get_mining_modifiers()
            cysic_miner.register_nft_bonus(request.wallet, {
                "hashrate": profile.total_hashrate,
                "efficiency": profile.total_efficiency,
                "stake_weight": profile.total_stake_weight,
                "luck_boost": profile.total_luck,
                "genesis_bonus": profile.genesis_badge_bonus,
            })
        except Exception:
            pass

    result = cysic_miner.mine_proof(
        wallet=request.wallet,
        circuit_type=circuit,
        public_inputs=request.public_inputs,
    )

    return result.to_dict()


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def run_server():
    """Run the API server"""
    import uvicorn
    uvicorn.run(app, host=API_HOST, port=API_PORT)


if __name__ == "__main__":
    run_server()
