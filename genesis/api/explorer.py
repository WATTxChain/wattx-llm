"""
Block explorer endpoints for the 7 genesis chains (read-only).

Mounted on the unified API under /explorer. Opens each chain's SQLite DB in
read-only mode, so nothing here can modify a chain. Payloads are public on
the explorer, so likely-sensitive keys are redacted and large values truncated.
"""

import json
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from genesis.chains.multi_chain import GENESIS_HASH, ChainType

REDACT_KEYS = {
    "prompt", "prompts", "messages", "message_content", "content", "input", "input_data",
    "output", "output_data", "text", "email", "password", "secret", "private_key",
    "privatekey", "mnemonic", "seed", "api_key", "apikey", "token", "auth", "authorization",
}
MAX_STR = 400
MAX_ITEMS = 50

CHAIN_ORDER = ["cpu", "gpu", "memory", "storage", "network", "input", "output"]


def _redact(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "…"
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if i >= MAX_ITEMS:
                out["…"] = f"{len(value) - MAX_ITEMS} more keys"
                break
            out[k] = "[redacted]" if str(k).lower() in REDACT_KEYS else _redact(v, depth + 1)
        return out
    if isinstance(value, list):
        items = [_redact(v, depth + 1) for v in value[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            items.append(f"… {len(value) - MAX_ITEMS} more")
        return items
    if isinstance(value, str) and len(value) > MAX_STR:
        return value[:MAX_STR] + f"… ({len(value)} chars)"
    return value


def _parse_ts(ts: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError):
        return None


def create_explorer_router(get_manager: Callable[[], Any], verify: Callable[[str, int], Optional[Dict]],
                           aux_info: Optional[Callable[[str], Optional[Dict]]] = None) -> APIRouter:
    """
    get_manager: returns the live MultiChainManager (it's created at API startup).
    verify(chain, index): returns {"valid": bool, "message": str} using the chain's own verifier.
    """
    router = APIRouter(prefix="/explorer", tags=["explorer"])

    def _chain_type(chain: str) -> ChainType:
        try:
            return ChainType(chain.lower())
        except ValueError:
            raise HTTPException(status_code=404, detail=f"Unknown chain: {chain}")

    def _conn(chain: str) -> sqlite3.Connection:
        db_path = get_manager().get_chain(_chain_type(chain)).db_path
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def _summary(row: sqlite3.Row) -> Dict[str, Any]:
        data = json.loads(row["data"])
        proof = data.get("x25x_proof") or {}
        aux = data.get("auxpow") or None
        txs = (data.get("payload") or {}).get("transactions") if data.get("action") == "merge_mined" else None
        return {
            "index": row["idx"],
            "hash": row["hash"],
            "previous_hash": row["previous_hash"],
            "timestamp": row["timestamp"],
            "action": data.get("action"),
            "size_bytes": data.get("size_bytes", 0),
            "node_id": row["node_id"],
            "nonce": row["nonce"],
            "stake_value": row["stake_value"],
            "algorithms": proof.get("algorithm_chain") or ([aux["algo"]] if aux else []),
            "tx_count": len(txs) if isinstance(txs, list) else None,
            "merge_mined": {
                "algo": aux.get("algo"),
                "mode": aux.get("mode"),
                "parent_block_hash": aux.get("parent_block_hash"),
            } if aux else None,
        }

    @router.get("/chains")
    async def overview():
        """One row per chain for the explorer home page."""
        rows = []
        for name in CHAIN_ORDER:
            with _conn(name) as conn:
                height = conn.execute("SELECT COUNT(*) FROM blocks").fetchone()[0]
                latest = conn.execute("SELECT * FROM blocks ORDER BY idx DESC LIMIT 1").fetchone()
                since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
                day = conn.execute(
                    "SELECT COUNT(*) FROM blocks WHERE idx > 1 AND timestamp >= ?", (since,)
                ).fetchone()[0]
            rows.append({
                "chain": name,
                "height": height,
                "blocks24h": day,
                "latest": _summary(latest) if latest else None,
            })
        return {"genesis_hash": GENESIS_HASH, "chains": rows}

    @router.get("/{chain}/stats")
    async def chain_stats(chain: str, days: int = Query(14, ge=1, le=90)):
        with _conn(chain) as conn:
            rows = conn.execute("SELECT idx, timestamp, data, node_id, stake_value FROM blocks ORDER BY idx").fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Chain is empty")

        fork_payload = json.loads(rows[1]["data"]).get("payload", {}) if len(rows) > 1 else {}
        identity = fork_payload.get("chain_identity", {})
        fork_config = fork_payload.get("fork_config", {})

        actions: Counter = Counter()
        nodes: Counter = Counter()
        total_size = 0
        algo_counts: Counter = Counter()
        times: List[datetime] = []
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        per_day: Counter = Counter()

        merged: Counter = Counter()
        for r in rows[2:]:  # skip shared genesis + fork
            data = json.loads(r["data"])
            if data.get("auxpow"):
                merged[data["auxpow"].get("mode") or "unknown"] += 1
            inner = (data.get("payload") or {}).get("transactions") if data.get("action") == "merge_mined" else None
            if isinstance(inner, list):
                for tx in inner:
                    actions[(tx or {}).get("action") or "unknown"] += 1
            else:
                actions[data.get("action") or "unknown"] += 1
            nodes[r["node_id"] or "unknown"] += 1
            total_size += int(data.get("size_bytes") or 0)
            for algo in (data.get("x25x_proof") or {}).get("algorithm_chain") or []:
                algo_counts[algo] += 1
            ts = _parse_ts(r["timestamp"])
            if ts:
                times.append(ts)
                if ts >= cutoff:
                    per_day[ts.date().isoformat()] += 1

        today = datetime.now(timezone.utc).date()
        series = [
            {"date": (today - timedelta(days=i)).isoformat(), "blocks": per_day.get((today - timedelta(days=i)).isoformat(), 0)}
            for i in range(days - 1, -1, -1)
        ]
        intervals = [(b - a).total_seconds() for a, b in zip(times, times[1:]) if b >= a]

        return {
            "chain": chain.lower(),
            "identity": identity,
            "actions_allowed": fork_config.get("actions", []),
            "proof_type": fork_config.get("proof_type"),
            "genesis_hash": GENESIS_HASH,
            "fork_hash": None if len(rows) < 2 else get_manager().get_chain(_chain_type(chain)).get_fork_block().hash,
            "height": len(rows),
            "data_blocks": max(0, len(rows) - 2),
            "total_stake": sum(r["stake_value"] or 0 for r in rows),
            "total_size_bytes": total_size,
            "unique_nodes": len(nodes),
            "top_nodes": [{"node_id": k, "blocks": v} for k, v in nodes.most_common(10)],
            "actions": [{"action": k, "blocks": v} for k, v in actions.most_common()],
            "algorithms": [{"algorithm": k, "uses": v} for k, v in algo_counts.most_common()],
            "avg_block_interval_s": (sum(intervals) / len(intervals)) if intervals else None,
            "last_block_at": rows[-1]["timestamp"],
            "blocks_per_day": series,
            "merge_mined_blocks": sum(merged.values()),
            "merge_mined_by_mode": dict(merged),
            "auxpow": aux_info(chain.lower()) if aux_info else None,
        }

    @router.get("/{chain}/blocks")
    async def list_blocks(
        chain: str,
        before: Optional[int] = Query(None, ge=0, description="Return blocks with index < before"),
        limit: int = Query(25, ge=1, le=100),
    ):
        with _conn(chain) as conn:
            height = conn.execute("SELECT COUNT(*) FROM blocks").fetchone()[0]
            if before is None:
                rows = conn.execute("SELECT * FROM blocks ORDER BY idx DESC LIMIT ?", (limit,)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM blocks WHERE idx < ? ORDER BY idx DESC LIMIT ?", (before, limit)
                ).fetchall()
        blocks = [_summary(r) for r in rows]
        next_before = blocks[-1]["index"] if blocks and blocks[-1]["index"] > 0 else None
        return {"chain": chain.lower(), "height": height, "blocks": blocks, "next_before": next_before}

    @router.get("/{chain}/block/{ref}")
    async def get_block(chain: str, ref: str):
        """Block by index or hash, with its payload (redacted), proof and verification."""
        with _conn(chain) as conn:
            if ref.isdigit():
                row = conn.execute("SELECT * FROM blocks WHERE idx = ?", (int(ref),)).fetchone()
            else:
                row = conn.execute("SELECT * FROM blocks WHERE hash = ?", (ref.lower(),)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Block not found")
            nxt = conn.execute("SELECT hash FROM blocks WHERE idx = ?", (row["idx"] + 1,)).fetchone()
            height = conn.execute("SELECT COUNT(*) FROM blocks").fetchone()[0]

        data = json.loads(row["data"])
        return {
            **_summary(row),
            "chain": chain.lower(),
            "height": height,
            "confirmations": height - row["idx"],
            "next_hash": nxt["hash"] if nxt else None,
            "data_hash": data.get("data_hash"),
            "encrypted": data.get("encrypted"),
            "payload": _redact(data.get("payload")),
            "x25x_proof": _redact(data.get("x25x_proof")),
            "auxpow": data.get("auxpow"),
            "verification": verify(chain.lower(), row["idx"]),
        }

    @router.get("/search")
    async def search(q: str = Query(..., min_length=1, max_length=128)):
        """Find a block hash across all chains (or an index, which matches on every chain)."""
        q = q.strip().lower()
        hits = []
        for name in CHAIN_ORDER:
            with _conn(name) as conn:
                if q.isdigit():
                    row = conn.execute("SELECT * FROM blocks WHERE idx = ?", (int(q),)).fetchone()
                else:
                    row = conn.execute("SELECT * FROM blocks WHERE hash = ? OR hash LIKE ?", (q, f"{q}%")).fetchone() \
                        if len(q) >= 8 else None
            if row:
                hits.append({"chain": name, **_summary(row)})
        return {"query": q, "results": hits}

    return router
