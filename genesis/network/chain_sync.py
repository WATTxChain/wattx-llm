"""
Peer-to-peer sync for the 7 genesis chains (step 3 of WATTx merged mining).

Each genesis node exposes /p2p/* on its API. Nodes keep each other's chains in step:

  * Tips are compared by CUMULATIVE WORK (auxpow.block_work), not height.
  * A peer branch is downloaded, every block is checked against the consensus rules
    below, and only a branch with strictly more work replaces ours. The swap is one
    SQLite transaction (Chain.replace_from), and blocks dropped by a reorg are written to
    GENESIS_HOME/orphans/<chain>/ first, so no data is lost silently.
  * New local blocks are announced to peers (POST /p2p/announce); peers then pull.

Consensus rules for a block received from a peer (index ≥ 2; blocks 0/1 are fixed):
  - links to its parent (index + previous_hash) and its hash recomputes
  - timestamp > median of the previous 11 blocks, and ≤ now + 2h
  - proof:
      merge-mined: auxpow structure verifies (auxpow.verify_stored), its target equals
        the consensus target for its height (auxpow.next_target), and its WATTx parent
        header hasn't produced an earlier block on this chain. Work is then checked by mode:
          native       recomputed here (trustless)
          wattx-chain  checked against our own WATTx node if GENESIS_WATTX_RPC_URL is set;
                       otherwise accepted only from a trusted peer
          attested     pool-attested shares can't be re-checked: trusted peers only
      self-mined X25X: proof verifies with ≥ GENESIS_P2P_MIN_X25X_DIFFICULTY leading zero
        bytes (default 1); refused entirely when merged mining is enforced
Environment:
  GENESIS_PEERS             comma-separated peer API URLs (e.g. https://genesis2.example:8000)
  GENESIS_TRUSTED_PEERS     subset whose attested / unconfirmed merge-mined blocks we accept
  GENESIS_P2P_URL           our own public URL, sent with announcements
  GENESIS_P2P_LISTEN        host:port for a listener serving ONLY /p2p/* (keep the main API local)
  GENESIS_P2P_KEY           optional shared key: /p2p/* then requires X-P2P-Key (private networks)
  GENESIS_P2P_OPEN          1 = learn new peers from announcements / peer lists (default 0)
  GENESIS_P2P_INTERVAL      seconds between full sync rounds (default 15)
  GENESIS_P2P_MAX_REORG     deepest reorg accepted automatically (default 500 blocks)
  GENESIS_P2P_MIN_X25X_DIFFICULTY  default 1 (what the API endpoints mine at); must match network-wide
"""

from __future__ import annotations

import hmac
import json
import os
import queue
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

try:  # module-level so FastAPI can resolve annotations (this file uses postponed annotations)
    from fastapi import APIRouter, HTTPException, Query, Request
except ImportError:  # sync logic is usable without the web stack
    APIRouter = HTTPException = Query = Request = None

from genesis.chains import auxpow as A
from genesis.chains import oracle_sig
from genesis.chains.multi_chain import GENESIS_HASH, Block, Chain, ChainType

PROTOCOL = 1
MAX_HASHES = 2000
MAX_BLOCKS = 200
MAX_RESPONSE = 32 * 1024 * 1024
MAX_BLOCK_BYTES = 4 * 1024 * 1024
MTP_WINDOW = 11
MAX_FUTURE_S = 2 * 3600
MAX_PEERS = 32
BAN_S = 3600


class SyncError(Exception):
    pass


class Unverifiable(SyncError):
    """A block we can't check ourselves (attested / unconfirmed parent) from a peer we don't trust."""


def _parse_ts(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def consensus_params(aux, min_x25x: int = 1) -> Dict[str, Any]:
    """Parameters every node on one network must share; peers that differ are refused."""
    return {
        "min_x25x_difficulty": min_x25x,
        "genesis_hash": GENESIS_HASH,
        "aux_block_seconds": aux.block_seconds if aux else 60,
        "retarget_interval": A.RETARGET_INTERVAL,
        "pow_limit": format(A.POW_LIMIT, "064x"),
        "merge_mining": (aux.mode if aux else "off"),
    }


# ── validation ───────────────────────────────────────────────────────────────

class BranchValidator:
    """Validates a run of peer blocks that extends our chain at `fork_index`."""

    def __init__(self, chain: Chain, aux, fork_index: int, trusted: bool,
                 min_x25x_difficulty: int = 1):
        self.chain = chain
        self.aux = aux
        self.trusted = trusted
        self.min_x25x = min_x25x_difficulty
        self.fork_index = fork_index
        self.prev = chain.get_block(fork_index)
        if self.prev is None:
            raise SyncError(f"fork point {fork_index} missing locally")
        self.aux_count, self.aux_recent = chain.aux_history(fork_index + 1, A.RETARGET_INTERVAL)
        self.mtp = [b.timestamp for b in chain.get_blocks_range(max(0, fork_index - MTP_WINDOW + 1), MTP_WINDOW)]
        self.branch_parents: Set[str] = set()
        self.work = 0

    def _parent_used_below_fork(self, parent: str) -> bool:
        import sqlite3
        conn = sqlite3.connect(str(self.chain.db_path))
        try:
            return conn.execute("SELECT 1 FROM blocks WHERE idx <= ? AND json_extract(data, '$.auxpow.parent_block_hash') = ? LIMIT 1",
                                (self.fork_index, parent)).fetchone() is not None
        finally:
            conn.close()

    def check(self, block: Block) -> None:
        ct = self.chain.chain_type
        if block.chain_type != ct:
            raise SyncError("wrong chain")
        if block.index != self.prev.index + 1 or block.previous_hash != self.prev.hash:
            raise SyncError(f"block {block.index} does not link to {self.prev.index}")
        if block.index < 2:
            raise SyncError("blocks 0 and 1 are fixed")
        claimed = getattr(block, "_claimed_hash", "")
        computed = block._compute_hash()
        if claimed and claimed != computed:
            raise SyncError(f"block {block.index}: hash mismatch")
        block._hash = computed
        if len(json.dumps(block.data.to_dict())) > MAX_BLOCK_BYTES:
            raise SyncError(f"block {block.index}: too large")
        ok, why = oracle_sig.check_block(block.chain_type.value, block.data.action, block.data.payload, block.timestamp)
        if not ok:
            raise SyncError(f"block {block.index}: {why}")

        ts = _parse_ts(block.timestamp)
        median = statistics.median_low([_parse_ts(t) for t in self.mtp])
        if ts <= median:
            raise SyncError(f"block {block.index}: timestamp not after median of last {MTP_WINDOW}")
        if (ts - datetime.now(timezone.utc)).total_seconds() > MAX_FUTURE_S:
            raise SyncError(f"block {block.index}: timestamp too far in the future")

        a = block.data.auxpow
        if a:
            if self.aux is None or self.aux.mode == "off":
                raise SyncError("merge-mined block, but merged mining is off on this node")
            expected = A.next_target(self.aux_count, self.aux_recent, self.aux.block_seconds)
            mode = a.get("mode")
            needs_trust = mode == "attested" or (mode == "wattx-chain" and not self.aux.rpc)
            if needs_trust and not self.trusted:
                raise Unverifiable(f"block {block.index}: {mode} proof can't be checked here and the peer isn't trusted")
            if mode not in ("native", "wattx-chain", "attested"):
                raise SyncError(f"block {block.index}: unknown auxpow mode")
            ok, msg = self.aux.verify_stored(block, expected_target=expected)
            if not ok:
                raise SyncError(f"block {block.index}: {msg}")
            parent = a.get("parent_block_hash", "")
            if parent in self.branch_parents or self._parent_used_below_fork(parent):
                raise SyncError(f"block {block.index}: WATTx parent already used on this chain")
            self.branch_parents.add(parent)
            self.aux_count += 1
            self.aux_recent = (self.aux_recent + [(block.timestamp, int(a["target"], 16))])[-A.RETARGET_INTERVAL:]
        elif block.data.x25x_proof:
            if self.chain.merge_mining_enforced:
                raise SyncError(f"block {block.index}: self-mined blocks are not allowed (merged mining enforced)")
            if int(block.data.x25x_proof.get("difficulty", 0)) < self.min_x25x:
                raise SyncError(f"block {block.index}: X25X difficulty below network minimum")
            ok, msg = self.chain.verify_block(block)
            if not ok:
                raise SyncError(f"block {block.index}: {msg}")
        else:
            raise SyncError(f"block {block.index}: no proof of work")

        self.work += A.block_work(block)
        self.mtp = (self.mtp + [block.timestamp])[-MTP_WINDOW:]
        self.prev = block


# ── peers ────────────────────────────────────────────────────────────────────

def _norm_url(u: str) -> Optional[str]:
    u = (u or "").strip().rstrip("/")
    p = urllib.parse.urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    return u


class Peer:
    def __init__(self, url: str, trusted: bool = False, configured: bool = False):
        self.url = url
        self.trusted = trusted
        self.configured = configured
        self.fail_count = 0
        self.next_try = 0.0
        self.banned_until = 0.0
        self.last_info: Optional[Dict[str, Any]] = None
        self.last_seen: Optional[float] = None
        self.last_error: Optional[str] = None

    def status(self) -> Dict[str, Any]:
        chains = {c: {"height": v.get("height"), "chainwork": v.get("chainwork")}
                  for c, v in ((self.last_info or {}).get("chains") or {}).items()}
        return {"url": self.url, "trusted": self.trusted, "configured": self.configured,
                "last_seen": self.last_seen, "last_error": self.last_error,
                "banned": self.banned_until > time.time(), "fail_count": self.fail_count,
                "chains": chains}


class SyncManager:
    def __init__(self, chain_manager, aux=None, genesis_home: Optional[str] = None,
                 peers: Optional[List[str]] = None, trusted: Optional[List[str]] = None,
                 self_url: str = "", key: str = "", open_network: bool = False,
                 interval: float = 15.0, max_reorg: int = 500, min_x25x_difficulty: int = 1,
                 timeout: float = 10.0):
        self.cm = chain_manager
        self.aux = aux
        self.home = Path(genesis_home or chain_manager.genesis_home)
        self.self_url = _norm_url(self_url) or ""
        self.key = key
        self.open = open_network
        self.interval = max(1.0, interval)
        self.max_reorg = max_reorg
        self.min_x25x = min_x25x_difficulty
        self.timeout = timeout
        self.node_id = os.urandom(8).hex()
        self.lock = threading.RLock()
        self.chain_locks = {ct: threading.Lock() for ct in ChainType}
        trusted_set = {u for u in (_norm_url(t) for t in (trusted or [])) if u}
        self.peers: Dict[str, Peer] = {}
        for u in list(peers or []) + sorted(trusted_set):
            n = _norm_url(u)
            if n and n != self.self_url and n not in self.peers:
                self.peers[n] = Peer(n, trusted=n in trusted_set, configured=True)
        self.events: "queue.Queue[Tuple[str, Optional[str]]]" = queue.Queue()
        self.announce_q: "queue.Queue[str]" = queue.Queue()
        self.stats = {"reorgs": 0, "blocks_synced": 0, "rejected": 0, "announces_sent": 0}
        self.log: List[str] = []
        self._stop = threading.Event()
        self._threads: List[threading.Thread] = []
        self.compatible = {ct.value: self.cm.get_chain(ct).is_canonical_base() for ct in ChainType}
        for ct in ChainType:
            self.cm.get_chain(ct).block_listeners.append(self._on_local_block)

    # logging
    def _log(self, msg: str):
        line = f"{datetime.utcnow().isoformat(timespec='seconds')}Z {msg}"
        print(f"[p2p] {msg}")
        with self.lock:
            self.log = (self.log + [line])[-200:]

    # ── HTTP client ──
    def _get(self, peer: Peer, path: str) -> Any:
        return self._req(peer.url + path)

    def _req(self, url: str, body: Optional[Dict[str, Any]] = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                     headers={"Content-Type": "application/json", "User-Agent": "genesis-p2p/1"})
        if self.key:
            req.add_header("X-P2P-Key", self.key)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            raw = r.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise SyncError("response too large")
        return json.loads(raw)

    # ── what we serve ──
    def info(self) -> Dict[str, Any]:
        chains = {}
        for ct in ChainType:
            ch = self.cm.get_chain(ct)
            tip = ch.get_latest_block()
            chains[ct.value] = {"height": ch.get_height(), "tip": tip.hash if tip else None,
                                "chainwork": format(ch.chainwork(), "x"), "compatible": self.compatible[ct.value]}
        with self.lock:
            peer_urls = [p.url for p in self.peers.values() if p.last_seen and p.banned_until < time.time()]
        return {"protocol": PROTOCOL, "node_id": self.node_id, "url": self.self_url,
                "consensus": consensus_params(self.aux, self.min_x25x), "chains": chains, "peers": peer_urls[:MAX_PEERS]}

    def status(self) -> Dict[str, Any]:
        with self.lock:
            return {"node_id": self.node_id, "url": self.self_url, "open": self.open,
                    "peers": [p.status() for p in self.peers.values()], "stats": dict(self.stats),
                    "compatible": self.compatible, "log": self.log[-30:]}

    def check_key(self, provided: Optional[str]) -> bool:
        return not self.key or (bool(provided) and hmac.compare_digest(self.key, provided))

    def handle_announce(self, body: Dict[str, Any]) -> Dict[str, Any]:
        url = _norm_url(str(body.get("url") or ""))
        chain = str(body.get("chain") or "")
        if chain not in {ct.value for ct in ChainType}:
            return {"ok": False, "reason": "unknown chain"}
        if not url or url == self.self_url:
            return {"ok": False, "reason": "announce needs the sender's url"}
        with self.lock:
            peer = self.peers.get(url)
            if peer is None:
                if not self.open or len(self.peers) >= MAX_PEERS:
                    return {"ok": False, "reason": "unknown peer (add it to GENESIS_PEERS)"}
                self.peers[url] = Peer(url)
                self._log(f"learned peer {url} from announcement")
        self.events.put((chain, url))
        return {"ok": True}

    # ── announcing our blocks ──
    def _on_local_block(self, chain: Chain, block: Block):
        self.announce_q.put(chain.chain_type.value)

    def _announcer(self):
        while not self._stop.is_set():
            try:
                first = self.announce_q.get(timeout=0.5)
            except queue.Empty:
                continue
            time.sleep(0.2)                      # coalesce bursts (batch syncs, multi-chain submits)
            pending = {first}
            while True:
                try:
                    pending.add(self.announce_q.get_nowait())
                except queue.Empty:
                    break
            if not self.self_url:
                continue                         # peers can't pull from a node with no public URL
            with self.lock:
                targets = [p for p in self.peers.values() if p.banned_until < time.time()]
            for c in pending:
                ch = self.cm.get_chain(ChainType(c))
                tip = ch.get_latest_block()
                msg = {"url": self.self_url, "chain": c, "height": ch.get_height(), "tip": tip.hash,
                       "chainwork": format(ch.chainwork(), "x")}
                for p in targets:
                    try:
                        self._req(p.url + "/p2p/announce", msg)
                        with self.lock:
                            self.stats["announces_sent"] += 1
                    except Exception:
                        pass                     # the peer's own sync round will catch up

    # ── syncing ──
    def _fetch_info(self, peer: Peer) -> Optional[Dict[str, Any]]:
        now = time.time()
        if peer.banned_until > now or peer.next_try > now:
            return None
        try:
            info = self._get(peer, "/p2p/info")
        except Exception as e:
            peer.fail_count += 1
            peer.next_try = now + min(300, 2 ** min(peer.fail_count, 8))
            peer.last_error = f"unreachable: {e}"
            return None
        mine = consensus_params(self.aux, self.min_x25x)
        if info.get("protocol") != PROTOCOL or info.get("consensus") != mine:
            peer.last_error = "different network (protocol or consensus parameters)"
            peer.next_try = now + 300
            return None
        peer.fail_count = 0
        peer.last_seen = now
        peer.last_error = None
        peer.last_info = info
        if self.open:
            with self.lock:
                for u in info.get("peers", [])[:MAX_PEERS]:
                    n = _norm_url(u)
                    if n and n != self.self_url and n not in self.peers and len(self.peers) < MAX_PEERS:
                        self.peers[n] = Peer(n)
                        self._log(f"learned peer {n} from {peer.url}")
        return info

    def _ban(self, peer: Peer, why: str):
        peer.banned_until = time.time() + BAN_S
        peer.last_error = f"banned 1h: {why}"
        with self.lock:
            self.stats["rejected"] += 1
        self._log(f"{peer.url}: {why} → banned for 1h")

    def _find_fork(self, peer: Peer, chain: Chain, peer_height: int) -> int:
        hi = min(chain.get_height(), peer_height) - 1
        ours_top = chain.get_height() - 1
        while hi >= 1:
            lo = max(1, hi - MAX_HASHES + 1)
            if ours_top - lo > self.max_reorg + MAX_HASHES:
                raise SyncError(f"no common block within {self.max_reorg} blocks")
            theirs = self._get(peer, f"/p2p/chains/{chain.chain_type.value}/hashes?start={lo}&count={hi - lo + 1}")
            ours = chain.get_hashes_range(lo, hi - lo + 1)
            for i in range(min(len(theirs), len(ours)) - 1, -1, -1):
                if theirs[i] == ours[i]:
                    return lo + i
            hi = lo - 1
        raise SyncError("peer does not share our fork block (different network)")

    def sync_chain(self, peer: Peer, chain_name: str, info: Dict[str, Any]) -> str:
        ct = ChainType(chain_name)
        chain = self.cm.get_chain(ct)
        if not self.compatible[chain_name]:
            return "local chain predates deterministic block 1; cannot sync"
        theirs = info["chains"].get(chain_name) or {}
        if not theirs.get("compatible", False):
            return "peer chain incompatible"
        peer_work = int(theirs.get("chainwork", "0"), 16)
        if peer_work <= chain.chainwork():
            return "up to date"
        with self.chain_locks[ct]:
            return self._sync_locked(peer, chain, int(theirs["height"]))

    def _sync_locked(self, peer: Peer, chain: Chain, peer_height: int) -> str:
        name = chain.chain_type.value
        fork = self._find_fork(peer, chain, peer_height)
        our_tip = chain.get_height() - 1
        depth = our_tip - fork
        if depth > self.max_reorg:
            raise SyncError(f"reorg of {depth} blocks exceeds GENESIS_P2P_MAX_REORG={self.max_reorg}")
        v = BranchValidator(chain, self.aux, fork, trusted=peer.trusted, min_x25x_difficulty=self.min_x25x)
        base_work = chain.chainwork(fork)
        branch: List[Block] = []
        start = fork + 1
        appended = 0
        while True:
            raw = self._get(peer, f"/p2p/chains/{name}/blocks?start={start}&count={MAX_BLOCKS}")
            if not raw:
                break
            batch = []
            for d in raw:
                try:
                    b = Chain.from_wire(d)
                except Exception as e:
                    raise _Invalid(f"malformed block: {e}")
                try:
                    v.check(b)
                except Unverifiable:
                    if depth == 0 and batch:      # keep the verified prefix of a plain extension
                        chain.replace_from(batch[0].index - 1, batch, expected_tip=batch[0].previous_hash)
                        with self.lock:
                            self.stats["blocks_synced"] += len(batch)
                    raise
                except SyncError as e:
                    raise _Invalid(str(e))
                batch.append(b)
            start += len(batch)
            if depth == 0:
                # plain extension of our tip: commit batch by batch (no need to hold the branch)
                chain.replace_from(batch[0].index - 1, batch, expected_tip=batch[0].previous_hash)
                appended += len(batch)
            else:
                branch.extend(batch)
            if len(raw) < MAX_BLOCKS:
                break
        if depth == 0:
            with self.lock:
                self.stats["blocks_synced"] += appended
            if appended:
                self._log(f"{name}: +{appended} blocks from {peer.url} (height {chain.get_height()})")
            return f"extended by {appended}"

        # real reorg: only if the downloaded branch really carries more work than ours
        if base_work + v.work <= chain.chainwork():
            raise _Invalid(f"branch has less work than claimed ({len(branch)} blocks)")
        removed = chain.get_blocks_range(fork + 1, 10 ** 9)
        self._save_orphans(chain, removed)
        chain.replace_from(fork, branch, expected_tip=removed[-1].hash)
        self._requeue_orphaned_txs(name, removed, branch)
        with self.lock:
            self.stats["reorgs"] += 1
            self.stats["blocks_synced"] += len(branch)
        self._log(f"{name}: REORG at {fork}: -{len(removed)} +{len(branch)} blocks from {peer.url}")
        return f"reorg -{len(removed)} +{len(branch)}"

    def _save_orphans(self, chain: Chain, removed: List[Block]):
        if not removed:
            return
        d = self.home / "orphans" / chain.chain_type.value
        d.mkdir(parents=True, exist_ok=True)
        stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        with open(d / f"{stamp}_from{removed[0].index}.json", "w") as f:
            json.dump([Chain.to_wire(b) for b in removed], f)

    def _requeue_orphaned_txs(self, chain_name: str, removed: List[Block], branch: List[Block]):
        """Data in dropped blocks goes back into the merged-mining mempool (if enabled)."""
        if not self.aux or self.aux.mode == "off":
            return
        kept = set()
        for b in branch:
            for tx in (b.data.payload.get("transactions") or []) if b.data.action == "merge_mined" else []:
                kept.add(json.dumps({k: v for k, v in tx.items() if k != "id"}, sort_keys=True))
        n = 0
        for b in removed:
            if b.data.action == "merge_mined":
                txs = b.data.payload.get("transactions") or []
            else:
                d = b.data.to_dict()
                d.pop("x25x_proof", None)
                txs = [d]
            for tx in txs:
                body = {k: v for k, v in tx.items() if k != "id"}
                if json.dumps(body, sort_keys=True) not in kept:
                    self.aux.enqueue(chain_name, body)
                    n += 1
        if n:
            self._log(f"{chain_name}: re-queued {n} orphaned transactions")

    def sync_round(self, only_chain: Optional[str] = None, only_peer: Optional[str] = None):
        with self.lock:
            peers = [p for p in self.peers.values() if only_peer is None or p.url == only_peer]
        for peer in peers:
            info = self._fetch_info(peer)
            if info is None:
                continue
            for ct in ChainType:
                if only_chain and ct.value != only_chain:
                    continue
                try:
                    self.sync_chain(peer, ct.value, info)
                except _Invalid as e:
                    self._ban(peer, f"{ct.value}: {e}")
                    break
                except Unverifiable as e:
                    # not misbehaviour: the peer accepted blocks under a trust we don't share
                    peer.last_error = f"{ct.value}: {e}"
                    self._log(f"{peer.url} {ct.value}: skipped ({e})")
                except Exception as e:
                    peer.last_error = f"{ct.value}: {e}"
                    self._log(f"{peer.url} {ct.value}: {e}")

    def _loop(self):
        next_full = 0.0
        while not self._stop.is_set():
            timeout = max(0.0, next_full - time.time())
            try:
                chain, url = self.events.get(timeout=timeout)
                self.sync_round(only_chain=chain, only_peer=url)
            except queue.Empty:
                self.sync_round()
                next_full = time.time() + self.interval

    def start(self):
        for target in (self._loop, self._announcer):
            t = threading.Thread(target=target, daemon=True, name=f"genesis-p2p-{target.__name__}")
            t.start()
            self._threads.append(t)
        bad = [c for c, ok in self.compatible.items() if not ok]
        if bad:
            self._log(f"WARNING: chains {bad} were created before block 1 was made deterministic and can't sync. "
                      f"Move GENESIS_HOME/chains/<chain>/ aside to start them fresh.")
        self._log(f"started: {len(self.peers)} peer(s), self url {self.self_url or '(none: announcements off)'}")

    def stop(self):
        self._stop.set()


class _Invalid(SyncError):
    """The peer sent consensus-invalid data (ban-worthy), as opposed to a network error."""


# ── HTTP endpoints ───────────────────────────────────────────────────────────

def create_p2p_router(get_sync: Callable[[], Optional[SyncManager]]):
    router = APIRouter(prefix="/p2p", tags=["p2p"])

    def _sync(request: Request) -> SyncManager:
        s = get_sync()
        if s is None:
            raise HTTPException(status_code=503, detail="P2P sync is disabled")
        if not s.check_key(request.headers.get("x-p2p-key")):
            raise HTTPException(status_code=401, detail="bad or missing X-P2P-Key")
        return s

    def _chain(s: SyncManager, chain: str) -> Chain:
        try:
            return s.cm.get_chain(ChainType(chain))
        except ValueError:
            raise HTTPException(status_code=404, detail="unknown chain")

    @router.get("/info")
    def p2p_info(request: Request):
        return _sync(request).info()

    @router.get("/status")
    def p2p_status(request: Request):
        return _sync(request).status()

    @router.get("/chains/{chain}/hashes")
    def p2p_hashes(request: Request, chain: str, start: int = Query(0, ge=0), count: int = Query(MAX_HASHES, ge=1, le=MAX_HASHES)):
        s = _sync(request)
        return _chain(s, chain).get_hashes_range(start, count)

    @router.get("/chains/{chain}/blocks")
    def p2p_blocks(request: Request, chain: str, start: int = Query(0, ge=0), count: int = Query(MAX_BLOCKS, ge=1, le=MAX_BLOCKS)):
        s = _sync(request)
        return [Chain.to_wire(b) for b in _chain(s, chain).get_blocks_range(start, count)]

    @router.post("/announce")
    async def p2p_announce(request: Request):
        s = _sync(request)
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="invalid JSON")
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="expected an object")
        return s.handle_announce(body)

    return router


def serve_p2p_only(sync: SyncManager, listen: str) -> None:
    """
    Serve ONLY the /p2p routes on their own port (GENESIS_P2P_LISTEN=host:port), so the
    main API — which has unauthenticated write endpoints — can stay on localhost while
    peers (or a Cloudflare tunnel hostname) reach the sync endpoints.
    """
    import uvicorn
    from fastapi import FastAPI
    host, _, port = listen.rpartition(":")
    app = FastAPI(title="Genesis P2P", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(create_p2p_router(lambda: sync))
    server = uvicorn.Server(uvicorn.Config(app, host=host or "127.0.0.1", port=int(port), log_level="warning"))
    threading.Thread(target=server.run, daemon=True, name="genesis-p2p-http").start()
    sync._log(f"P2P-only listener on {host or '127.0.0.1'}:{port}")


def from_env(chain_manager, aux, genesis_home: str) -> Optional[SyncManager]:
    split = lambda v: [x for x in (s.strip() for s in os.environ.get(v, "").split(",")) if x]
    if os.environ.get("GENESIS_P2P", "on").lower() == "off":
        return None
    return SyncManager(
        chain_manager, aux, genesis_home,
        peers=split("GENESIS_PEERS"),
        trusted=split("GENESIS_TRUSTED_PEERS"),
        self_url=os.environ.get("GENESIS_P2P_URL", ""),
        key=os.environ.get("GENESIS_P2P_KEY", ""),
        open_network=os.environ.get("GENESIS_P2P_OPEN", "0") == "1",
        interval=float(os.environ.get("GENESIS_P2P_INTERVAL", "15")),
        max_reorg=int(os.environ.get("GENESIS_P2P_MAX_REORG", "500")),
        min_x25x_difficulty=int(os.environ.get("GENESIS_P2P_MIN_X25X_DIFFICULTY", "1")),
    )
