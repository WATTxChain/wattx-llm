"""
Merged mining of the 7 genesis chains with WATTx (WATTx = parent, genesis chains = aux).

Each genesis chain is secured by one WATTx proof-of-work algorithm:

    cpu → randomx    gpu → kheavyhash   memory → ethash    storage → equihash
    network → x11    input → sha256d    output → scrypt

How a block gets merge-mined
────────────────────────────
1. GET /auxpow/work returns a block template for every chain and the 7 templates'
   merkle root. The WATTx stratum puts   COMMITMENT = b"GNSS" + root(32 bytes)
   in the coinbase of the WATTx block it is mining (exactly once).
2. A share/block whose header uses chain X's algorithm is submitted to
   POST /auxpow/submit together with: the WATTx header, the coinbase, the
   coinbase's merkle branch, and chain X's branch in the 7-chain tree.
3. The genesis chain checks: template is current, branch → root, root committed in
   the coinbase, coinbase → header merkle root, header algorithm = chain X's algorithm,
   and that real work was done (see VERIFICATION MODES). Then it appends the block.

Verification modes (strongest first, recorded in every block)
──────────────────────────────────────────────────────────────
native       Solo SHA256d/Scrypt WATTx headers: the PoW hash is recomputed here and
             must meet this chain's target. Trustless, share-level.
wattx-chain  The WATTx block is in the active chain of our own WATTx node
             (getblockheader, ≥ GENESIS_AUX_MIN_CONF confirmations), so WATTx consensus
             already verified its work (solo or AuxPoW). Trustless w.r.t. our node,
             block-level only.
attested     The local WATTx stratum validated the share and submitted it with the
             shared secret (X-Aux-Secret). Trusts the pool operator; share-level.

Hash/byte conventions: every hash in a proof is hex in INTERNAL byte order (as
serialized), except `parent_block_hash`/RPC hashes, which use display (reversed) order.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

CHAIN_ORDER = ["cpu", "gpu", "memory", "storage", "network", "input", "output"]
CHAIN_SLOT = {c: i for i, c in enumerate(CHAIN_ORDER)}
TREE_SIZE = 8  # 7 chains + 1 empty slot → fixed height-3 tree

CHAIN_ALGO = {
    "cpu": "randomx",
    "gpu": "kheavyhash",
    "memory": "ethash",
    "storage": "equihash",
    "network": "x11",
    "input": "sha256d",
    "output": "scrypt",
}
# WATTx x25x::Algorithm ids (src/crypto/x25x/x25x.h), carried in nVersion bits 8-15
WATTX_ALGO_IDS = {"sha256d": 0, "scrypt": 1, "ethash": 2, "randomx": 3, "equihash": 4, "x11": 5, "kheavyhash": 7}
ALGO_BY_ID = {v: k for k, v in WATTX_ALGO_IDS.items()}
NATIVE_ALGOS = {"sha256d", "scrypt"}
AUXPOW_VERSION_FLAG = 0x00010000  # WATTx block whose work is in a parent chain

MAGIC = b"GNSS"
EMPTY_LEAF = b"\x00" * 32
POW_LIMIT = (1 << 248) - 1        # easiest allowed target (8 leading zero bits)
RETARGET_INTERVAL = 10
TEMPLATE_TTL_S = 15 * 60
TEMPLATE_REFRESH_S = 30
MAX_TXS_PER_BLOCK = 500


# ── consensus: work and difficulty (identical on every node) ────────────────

def block_work(block) -> int:
    """Expected hashes behind a block; peers pick the branch with the most total work."""
    if block.index <= 1:
        return 0                                   # fixed genesis + fork blocks
    a = block.data.auxpow
    if a:
        return (1 << 256) // (int(a["target"], 16) + 1)
    p = block.data.x25x_proof
    if p:
        return 256 ** max(0, int(p.get("difficulty", 0)))   # leading zero BYTES
    return 256                                     # legacy "00"-prefix sha256 block


def next_target(aux_count: int, recent: List[Tuple[str, int]], block_seconds: int) -> int:
    """
    Target for the next merge-mined block, derived only from the chain itself.
      aux_count — merge-mined blocks before the new one
      recent    — the last ≤RETARGET_INTERVAL of them as (timestamp, target), oldest first
    Every RETARGET_INTERVAL merge-mined blocks, steer toward block_seconds (clamped 4×).
    """
    if aux_count == 0 or not recent:
        return POW_LIMIT
    prev = recent[-1][1]
    if aux_count % RETARGET_INTERVAL != 0 or len(recent) < RETARGET_INTERVAL:
        return prev
    window = recent[-RETARGET_INTERVAL:]
    t0 = datetime.fromisoformat(window[0][0].replace("Z", "+00:00"))
    t1 = datetime.fromisoformat(window[-1][0].replace("Z", "+00:00"))
    actual = max(1.0, (t1 - t0).total_seconds())
    desired = block_seconds * (RETARGET_INTERVAL - 1)
    ratio = min(4.0, max(0.25, actual / desired))
    return min(POW_LIMIT, max(1, int(prev * ratio)))


# ── hashing helpers ──────────────────────────────────────────────────────────

def sha256d(b: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(b).digest()).digest()


def scrypt_pow(header: bytes) -> bytes:
    # Litecoin/WATTx scrypt: password = salt = header, N=1024, r=1, p=1
    return hashlib.scrypt(header, salt=header, n=1024, r=1, p=1, dklen=32)


def hash_to_int(h: bytes) -> int:
    """Interpret an internal-order hash as a little-endian 256-bit number (Bitcoin convention)."""
    return int.from_bytes(h, "little")


def chain_leaf(chain: str, work_hash: bytes) -> bytes:
    """Domain-separated leaf so a template from one chain can't be used for another."""
    return sha256d(b"genesis-aux-leaf:" + chain.encode() + b":" + work_hash)


def merkle_parent(a: bytes, b: bytes) -> bytes:
    return sha256d(a + b)


def merkle_root_from_branch(leaf: bytes, branch: List[bytes], index: int) -> bytes:
    h = leaf
    for sibling in branch:
        h = merkle_parent(sibling, h) if index & 1 else merkle_parent(h, sibling)
        index >>= 1
    return h


def build_tree(leaves: List[bytes]) -> Tuple[bytes, List[List[bytes]]]:
    """Fixed-size tree. Returns (root, branch for each leaf)."""
    level = list(leaves)
    branches: List[List[bytes]] = [[] for _ in leaves]
    positions = list(range(len(leaves)))
    while len(level) > 1:
        for i, pos in enumerate(positions):
            branches[i].append(level[pos ^ 1])
            positions[i] = pos >> 1
        level = [merkle_parent(level[j], level[j + 1]) for j in range(0, len(level), 2)]
    return level[0], branches


# ── WATTx header / transaction parsing ───────────────────────────────────────

class ProofError(Exception):
    pass


def _varint(buf: bytes, pos: int) -> Tuple[int, int]:
    if pos >= len(buf):
        raise ProofError("truncated varint")
    b = buf[pos]
    if b < 0xFD:
        return b, pos + 1
    size = {0xFD: 2, 0xFE: 4, 0xFF: 8}[b]
    if pos + 1 + size > len(buf):
        raise ProofError("truncated varint")
    return int.from_bytes(buf[pos + 1:pos + 1 + size], "little"), pos + 1 + size


def _take(buf: bytes, pos: int, n: int) -> Tuple[bytes, int]:
    if pos + n > len(buf):
        raise ProofError("truncated data")
    return buf[pos:pos + n], pos + n


@dataclass
class WattxHeader:
    raw: bytes
    version: int
    prev_block: bytes
    merkle_root: bytes
    time: int
    bits: int
    nonce: int

    @property
    def algo(self) -> Optional[str]:
        return ALGO_BY_ID.get((self.version >> 8) & 0xFF)

    @property
    def is_auxpow(self) -> bool:
        return bool(self.version & AUXPOW_VERSION_FLAG)

    @property
    def block_hash(self) -> bytes:
        """CBlockHeader::GetHash — sha256d of the full serialized header (internal order)."""
        return sha256d(self.raw)

    @property
    def block_hash_display(self) -> str:
        return self.block_hash[::-1].hex()


def parse_wattx_header(raw: bytes) -> WattxHeader:
    """
    Qtum-extended WATTx header (primitives/block.h SERIALIZE_METHODS):
    nVersion, hashPrevBlock, hashMerkleRoot, nTime, nBits, nNonce, hashStateRoot,
    hashUTXORoot, prevoutStake(32+4), vchBlockSigDlgt(varint+bytes), nShift(4), nAdder(32), nGapSize(4)
    The whole input must be exactly one header.
    """
    p = 0
    version_b, p = _take(raw, p, 4)
    prev, p = _take(raw, p, 32)
    merkle, p = _take(raw, p, 32)
    t, p = _take(raw, p, 4)
    bits, p = _take(raw, p, 4)
    nonce, p = _take(raw, p, 4)
    _, p = _take(raw, p, 32 + 32 + 36)          # state root, utxo root, prevoutStake
    sig_len, p = _varint(raw, p)
    if sig_len > 100:
        raise ProofError("implausible vchBlockSigDlgt length")
    _, p = _take(raw, p, sig_len)
    _, p = _take(raw, p, 4 + 32 + 4)            # nShift, nAdder, nGapSize
    if p != len(raw):
        raise ProofError(f"header has {len(raw) - p} trailing bytes")
    return WattxHeader(
        raw=raw,
        version=int.from_bytes(version_b, "little", signed=True) & 0xFFFFFFFF,
        prev_block=prev,
        merkle_root=merkle,
        time=int.from_bytes(t, "little"),
        bits=int.from_bytes(bits, "little"),
        nonce=int.from_bytes(nonce, "little"),
    )


def coinbase_legacy_bytes(tx: bytes) -> bytes:
    """
    Validate that `tx` is a coinbase transaction and return its non-witness
    serialization (what the txid commits to). Rejects trailing data.
    """
    p = 0
    version, p = _take(tx, p, 4)
    segwit = len(tx) > p + 1 and tx[p] == 0x00 and tx[p + 1] == 0x01
    if segwit:
        p += 2
    body_start = p
    n_in, p = _varint(tx, p)
    if n_in != 1:
        raise ProofError("coinbase must have exactly one input")
    prevout, p = _take(tx, p, 36)
    if prevout != b"\x00" * 32 + b"\xff\xff\xff\xff":
        raise ProofError("not a coinbase (input is not the null prevout)")
    slen, p = _varint(tx, p)
    if slen > 100:
        raise ProofError("coinbase scriptSig longer than consensus allows")
    _, p = _take(tx, p, slen + 4)
    n_out, p = _varint(tx, p)
    if n_out == 0 or n_out > 10_000:
        raise ProofError("bad output count")
    for _ in range(n_out):
        _, p = _take(tx, p, 8)
        olen, p = _varint(tx, p)
        _, p = _take(tx, p, olen)
    body_end = p
    if segwit:
        items, p = _varint(tx, p)
        for _ in range(items):
            ilen, p = _varint(tx, p)
            _, p = _take(tx, p, ilen)
    _, p = _take(tx, p, 4)  # locktime
    if p != len(tx):
        raise ProofError("trailing bytes after coinbase")
    return version + tx[body_start:body_end] + tx[p - 4:p]


# ── WATTx node RPC (for wattx-chain verification) ────────────────────────────

@dataclass
class WattxRpc:
    url: str
    user: str = ""
    password: str = ""

    def call(self, method: str, params: list) -> Any:
        body = json.dumps({"jsonrpc": "1.0", "id": "genesis-aux", "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        if self.user or self.password:
            token = base64.b64encode(f"{self.user}:{self.password}".encode()).decode()
            req.add_header("Authorization", f"Basic {token}")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                resp = json.loads(r.read())
        except urllib.error.HTTPError as e:  # bitcoind-style errors come back as HTTP 500 with a JSON body
            resp = json.loads(e.read() or b"{}")
        if resp.get("error"):
            raise ProofError(f"wattx rpc {method}: {resp['error'].get('message', resp['error'])}")
        return resp.get("result")


# ── templates ────────────────────────────────────────────────────────────────

@dataclass
class Template:
    chain: str
    index: int
    previous_hash: str
    timestamp: str
    data: Dict[str, Any]          # BlockData.to_dict() without auxpow
    target: int
    tx_ids: List[str]
    created: float = field(default_factory=time.time)

    @property
    def work_hash(self) -> bytes:
        content = json.dumps({
            "index": self.index,
            "chain_type": self.chain,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "target": format(self.target, "064x"),
        }, sort_keys=True).encode()
        return sha256d(content)


# ── the manager ──────────────────────────────────────────────────────────────

class AuxPowManager:
    """
    mode: "off"     — merged mining disabled (self-mined X25X blocks only)
          "on"      — merged-mined blocks accepted alongside self-mined ones
          "enforce" — self-mining disabled: mine_block() queues data for the next
                      merge-mined block (the only way blocks are produced)
    """

    def __init__(self, chain_manager, genesis_home: str, mode: str = "on",
                 rpc: Optional[WattxRpc] = None, secret: str = "", min_conf: int = 1,
                 block_seconds: int = 60):
        self.cm = chain_manager
        self.mode = mode
        self.rpc = rpc
        self.secret = secret
        self.min_conf = max(1, min_conf)
        self.block_seconds = max(5, block_seconds)
        self.db_path = Path(genesis_home) / "auxpow.db"
        self.lock = threading.RLock()
        self.templates: "OrderedDict[str, Template]" = OrderedDict()
        self.current: Dict[str, Template] = {}
        self._init_db()

    # persistence
    def _db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS params (chain TEXT PRIMARY KEY, target TEXT NOT NULL)")
            c.execute("""CREATE TABLE IF NOT EXISTS mempool (
                id TEXT PRIMARY KEY, chain TEXT NOT NULL, data TEXT NOT NULL, submitted_at TEXT NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS mempool_chain ON mempool(chain, submitted_at)")
            c.execute("""CREATE TABLE IF NOT EXISTS used_parents (
                parent_hash TEXT PRIMARY KEY, chain TEXT NOT NULL, block_index INTEGER NOT NULL,
                mode TEXT NOT NULL, accepted_at TEXT NOT NULL)""")
            for chain in CHAIN_ORDER:
                c.execute("INSERT OR IGNORE INTO params(chain, target) VALUES (?, ?)", (chain, format(POW_LIMIT, "064x")))

    def target(self, chain: str) -> int:
        """Target for the next block on `chain`, computed from the chain (consensus rule)."""
        from genesis.chains.multi_chain import ChainType
        ch = self.cm.get_chain(ChainType(chain))
        count, recent = ch.aux_history(ch.get_height())
        return next_target(count, recent, self.block_seconds)

    @staticmethod
    def difficulty(target: int) -> float:
        return POW_LIMIT / max(1, target)

    # mempool
    def enqueue(self, chain: str, data_dict: Dict[str, Any]) -> str:
        tx_id = sha256d(json.dumps({"chain": chain, "data": data_dict, "t": time.time_ns()}, sort_keys=True).encode()).hex()
        with self._db() as c:
            c.execute("INSERT INTO mempool(id, chain, data, submitted_at) VALUES (?, ?, ?, ?)",
                      (tx_id, chain, json.dumps(data_dict), datetime.utcnow().isoformat() + "Z"))
        return tx_id

    def mempool_size(self, chain: str) -> int:
        with self._db() as c:
            return c.execute("SELECT COUNT(*) FROM mempool WHERE chain = ?", (chain,)).fetchone()[0]

    # templates
    def _new_template(self, chain: str) -> Template:
        from genesis.chains.multi_chain import ChainType
        ch = self.cm.get_chain(ChainType(chain))
        tip = ch.get_latest_block()
        with self._db() as c:
            rows = c.execute("SELECT id, data FROM mempool WHERE chain = ? ORDER BY submitted_at LIMIT ?",
                             (chain, MAX_TXS_PER_BLOCK)).fetchall()
        txs = []
        size = 0
        for r in rows:
            d = json.loads(r["data"])
            d.pop("x25x_proof", None)
            d.pop("auxpow", None)
            txs.append({"id": r["id"], **d})
            size += int(d.get("size_bytes") or 0)
        data = {
            "action": "merge_mined",
            "payload": {"transactions": txs, "tx_count": len(txs)},
            "data_hash": sha256d(json.dumps(txs, sort_keys=True).encode()).hex(),
            "size_bytes": size,
            "encrypted": False,
        }
        return Template(
            chain=chain,
            index=tip.index + 1,
            previous_hash=tip.hash,
            timestamp=datetime.utcnow().isoformat() + "Z",
            data=data,
            target=self.target(chain),
            tx_ids=[t["id"] for t in txs],
        )

    def get_work(self) -> Dict[str, Any]:
        """Templates for all 7 chains + the commitment the WATTx coinbase must carry."""
        from genesis.chains.multi_chain import ChainType
        with self.lock:
            now = time.time()
            for chain in CHAIN_ORDER:
                cur = self.current.get(chain)
                tip = self.cm.get_chain(ChainType(chain)).get_latest_block()
                stale = (
                    cur is None
                    or cur.previous_hash != tip.hash
                    or cur.target != self.target(chain)
                    or now - cur.created > TEMPLATE_REFRESH_S
                    or len(cur.tx_ids) != min(self.mempool_size(chain), MAX_TXS_PER_BLOCK)
                )
                if stale:
                    t = self._new_template(chain)
                    self.current[chain] = t
                    self.templates[t.work_hash.hex()] = t
            # expire old templates
            for k in list(self.templates):
                if now - self.templates[k].created > TEMPLATE_TTL_S:
                    del self.templates[k]
            while len(self.templates) > 1024:
                self.templates.popitem(last=False)

            leaves = [chain_leaf(c, self.current[c].work_hash) for c in CHAIN_ORDER] + [EMPTY_LEAF]
            root, branches = build_tree(leaves)
            chains = {}
            for c in CHAIN_ORDER:
                t = self.current[c]
                chains[c] = {
                    "slot": CHAIN_SLOT[c],
                    "algo": CHAIN_ALGO[c],
                    "algo_id": WATTX_ALGO_IDS[CHAIN_ALGO[c]],
                    "height": t.index,
                    "previous_hash": t.previous_hash,
                    "work_hash": t.work_hash.hex(),
                    "target": format(t.target, "064x"),
                    "difficulty": self.difficulty(t.target),
                    "tx_count": len(t.tx_ids),
                    "aux_branch": [b.hex() for b in branches[CHAIN_SLOT[c]]],
                }
            return {
                "mode": self.mode,
                "root": root.hex(),
                "commitment": (MAGIC + root).hex(),
                "tree_size": TREE_SIZE,
                "chains": chains,
            }

    # verification
    def _check_structure(self, chain: str, work_hash: bytes, header: WattxHeader, coinbase: bytes,
                         coinbase_branch: List[bytes], coinbase_index: int, aux_branch: List[bytes]) -> bytes:
        """Checks that don't need the template or node. Returns the aux root."""
        if chain not in CHAIN_SLOT:
            raise ProofError(f"unknown chain {chain}")
        if len(aux_branch) != 3:
            raise ProofError("aux branch must have 3 hashes (8-leaf tree)")
        root = merkle_root_from_branch(chain_leaf(chain, work_hash), aux_branch, CHAIN_SLOT[chain])

        legacy = coinbase_legacy_bytes(coinbase)
        commitment = MAGIC + root
        if legacy.count(MAGIC) != 1 or commitment not in legacy:
            raise ProofError("coinbase must contain the genesis commitment exactly once")

        if coinbase_index != 0:
            raise ProofError("coinbase must be the first transaction")
        if len(coinbase_branch) > 32:
            raise ProofError("coinbase branch too long")
        if merkle_root_from_branch(sha256d(legacy), coinbase_branch, 0) != header.merkle_root:
            raise ProofError("coinbase does not hash into the WATTx header's merkle root")

        expected = CHAIN_ALGO[chain]
        if header.algo != expected:
            raise ProofError(f"{chain} chain is merge-mined with {expected}; header uses {header.algo}")
        return root

    def _native_pow(self, header: WattxHeader) -> Optional[bytes]:
        if header.is_auxpow or header.algo not in NATIVE_ALGOS:
            return None
        return sha256d(header.raw) if header.algo == "sha256d" else scrypt_pow(header.raw)

    def _in_wattx_chain(self, header: WattxHeader) -> Optional[int]:
        if not self.rpc:
            return None
        try:
            info = self.rpc.call("getblockheader", [header.block_hash_display, True])
        except Exception:
            return None
        conf = int(info.get("confirmations", -1)) if isinstance(info, dict) else -1
        return conf if conf >= self.min_conf else None

    def submit(self, proof: Dict[str, Any], attested_ok: bool = False) -> Dict[str, Any]:
        from genesis.chains.multi_chain import Block, BlockData, ChainType
        try:
            chain = str(proof["chain"]).lower()
            work_hash = bytes.fromhex(proof["work_hash"])
            header = parse_wattx_header(bytes.fromhex(proof["header"]))
            coinbase = bytes.fromhex(proof["coinbase"])
            coinbase_branch = [bytes.fromhex(h) for h in proof.get("coinbase_branch", [])]
            coinbase_index = int(proof.get("coinbase_index", 0))
            aux_branch = [bytes.fromhex(h) for h in proof["aux_branch"]]
        except (KeyError, ValueError, TypeError) as e:
            raise ProofError(f"malformed proof: {e}")
        if any(len(h) != 32 for h in coinbase_branch + aux_branch) or len(work_hash) != 32:
            raise ProofError("hashes must be 32 bytes")

        with self.lock:
            tpl = self.templates.get(work_hash.hex())
            if tpl is None or tpl.chain != chain:
                raise ProofError("unknown or expired template")
            ch = self.cm.get_chain(ChainType(chain))
            if ch.get_latest_block().hash != tpl.previous_hash:
                raise ProofError("stale: chain tip moved")

            root = self._check_structure(chain, work_hash, header, coinbase, coinbase_branch, coinbase_index, aux_branch)

            parent = header.block_hash_display
            with self._db() as c:
                if c.execute("SELECT 1 FROM used_parents WHERE parent_hash = ?", (parent,)).fetchone():
                    raise ProofError("this WATTx header already produced a genesis block")

            # proof of work
            mode = None
            pow_hash: Optional[bytes] = self._native_pow(header)
            if pow_hash is not None:
                if hash_to_int(pow_hash) > tpl.target:
                    raise ProofError("native PoW does not meet this chain's target")
                mode = "native"
            elif (conf := self._in_wattx_chain(header)) is not None:
                mode = "wattx-chain"
            elif attested_ok:
                # pow_hash: the share's PoW hash in INTERNAL byte order (little-endian number)
                ph = proof.get("pow_hash")
                if not ph:
                    raise ProofError("attested proof needs pow_hash")
                pow_hash = bytes.fromhex(ph)
                if hash_to_int(pow_hash) > tpl.target:
                    raise ProofError("attested PoW does not meet this chain's target")
                mode = "attested"
            else:
                raise ProofError(
                    f"cannot verify {header.algo} work: not a solo sha256d/scrypt header, not "
                    f"(yet) a confirmed WATTx block, and no stratum attestation"
                )

            auxpow = {
                "version": 1,
                "mode": mode,
                "algo": header.algo,
                "parent_block_hash": parent,
                "parent_is_auxpow": header.is_auxpow,
                "header": header.raw.hex(),
                "coinbase": coinbase.hex(),
                "coinbase_branch": [h.hex() for h in coinbase_branch],
                "aux_branch": [h.hex() for h in aux_branch],
                "aux_root": root.hex(),
                "work_hash": work_hash.hex(),
                "target": format(tpl.target, "064x"),
                "pow_hash": pow_hash.hex() if pow_hash else None,
            }
            data = BlockData.from_dict({**tpl.data})
            data.auxpow = auxpow
            block = Block(
                index=tpl.index,
                chain_type=ChainType(chain),
                timestamp=tpl.timestamp,
                data=data,
                previous_hash=tpl.previous_hash,
                nonce=header.nonce,
                node_id=f"wattx:{parent[:16]}",
            )
            ch.append_block(block, expected_previous=tpl.previous_hash)

            with self._db() as c:
                c.execute("INSERT INTO used_parents(parent_hash, chain, block_index, mode, accepted_at) VALUES (?, ?, ?, ?, ?)",
                          (parent, chain, block.index, mode, datetime.utcnow().isoformat() + "Z"))
                if tpl.tx_ids:
                    c.executemany("DELETE FROM mempool WHERE id = ?", [(i,) for i in tpl.tx_ids])

            self.current.pop(chain, None)
            for k in [k for k, t in self.templates.items() if t.chain == chain]:
                del self.templates[k]
            self._maybe_retarget(chain)

            return {"accepted": True, "chain": chain, "index": block.index, "hash": block.hash,
                    "mode": mode, "parent": parent, "transactions": len(tpl.tx_ids)}

    def _maybe_retarget(self, chain: str):
        """Retargeting is now a pure function of the chain (next_target); nothing to store."""
        return

    def verify_stored(self, block, expected_target: Optional[int] = None) -> Tuple[bool, str]:
        """
        Re-verify a stored merge-mined block (explorer, P2P sync). Template/tip/replay
        checks don't apply. With expected_target, the block's declared target must equal
        the consensus target for its height (P2P: a peer can't pick its own difficulty).
        """
        a = block.data.auxpow or {}
        try:
            if expected_target is not None and int(a["target"], 16) != expected_target:
                return False, "declared target is not the consensus target for this height"
            header = parse_wattx_header(bytes.fromhex(a["header"]))
            # recompute the work hash from the block itself (data without auxpow)
            d = block.data.to_dict()
            d.pop("auxpow", None)
            tpl = Template(chain=block.chain_type.value, index=block.index, previous_hash=block.previous_hash,
                           timestamp=block.timestamp, data=d, target=int(a["target"], 16), tx_ids=[])
            if tpl.work_hash.hex() != a["work_hash"]:
                return False, "block contents do not match the committed work hash"
            self._check_structure(
                block.chain_type.value, tpl.work_hash, header, bytes.fromhex(a["coinbase"]),
                [bytes.fromhex(h) for h in a["coinbase_branch"]], 0, [bytes.fromhex(h) for h in a["aux_branch"]],
            )
            mode = a.get("mode")
            if mode == "native":
                ph = self._native_pow(header)
                if ph is None or hash_to_int(ph) > tpl.target:
                    return False, "native PoW check failed"
                return True, f"Merge-mined by WATTx ({header.algo}, native PoW verified)"
            if mode == "wattx-chain":
                if self.rpc:
                    conf = self._in_wattx_chain(header)
                    if conf is None:
                        return False, f"WATTx block {a['parent_block_hash'][:16]}… not in our node's active chain"
                    return True, f"Merge-mined by WATTx ({header.algo}, parent block confirmed {conf}×)"
                return True, f"Merge-mined by WATTx ({header.algo}, parent block confirmed at acceptance)"
            if mode == "attested":
                return True, f"Merge-mined by WATTx ({header.algo}, share attested by the pool)"
            return False, f"unknown verification mode {mode}"
        except (ProofError, KeyError, ValueError) as e:
            return False, f"auxpow invalid: {e}"

    def status(self) -> Dict[str, Any]:
        with self._db() as c:
            used = c.execute("SELECT chain, mode, COUNT(*) AS n FROM used_parents GROUP BY chain, mode").fetchall()
        per = {c: {"algo": CHAIN_ALGO[c], "target": format(self.target(c), "064x"),
                   "difficulty": self.difficulty(self.target(c)), "mempool": self.mempool_size(c), "merge_mined": {}}
               for c in CHAIN_ORDER}
        for r in used:
            per[r["chain"]]["merge_mined"][r["mode"]] = r["n"]
        return {"mode": self.mode, "rpc": bool(self.rpc), "min_conf": self.min_conf,
                "block_seconds": self.block_seconds, "chains": per}

    def check_secret(self, provided: Optional[str]) -> bool:
        return bool(self.secret) and bool(provided) and hmac.compare_digest(self.secret, provided)


def from_env(chain_manager, genesis_home: str) -> AuxPowManager:
    rpc_url = os.environ.get("GENESIS_WATTX_RPC_URL", "").strip()
    rpc = WattxRpc(rpc_url, os.environ.get("GENESIS_WATTX_RPC_USER", ""), os.environ.get("GENESIS_WATTX_RPC_PASSWORD", "")) if rpc_url else None
    return AuxPowManager(
        chain_manager,
        genesis_home,
        mode=os.environ.get("GENESIS_MERGE_MINING", "on").lower(),
        rpc=rpc,
        secret=os.environ.get("GENESIS_AUX_SECRET", ""),
        min_conf=int(os.environ.get("GENESIS_AUX_MIN_CONF", "1")),
        block_seconds=int(os.environ.get("GENESIS_AUX_BLOCK_SECONDS", "60")),
    )
