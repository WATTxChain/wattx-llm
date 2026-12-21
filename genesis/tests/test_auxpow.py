"""Merged-mining regression test: real-format WATTx parents against the genesis chains.

Run: python genesis/tests/test_auxpow.py   (needs fastapi-free deps only: cryptography)
"""
import json, os, sys, tempfile, threading, http.server, hashlib, struct
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from genesis.chains.multi_chain import MultiChainManager, ChainType, BlockData
from genesis.chains import auxpow as A

FAILS = 0
def check(name, cond, extra=""):
    global FAILS
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  {extra}" if extra else ""))
    if not cond: FAILS += 1

def expect_reject(name, fn, needle):
    try:
        fn(); check(name, False, "accepted!")
    except A.ProofError as e:
        check(name, needle in str(e), str(e))

# ── WATTx parent construction ────────────────────────────────────────────────
def varint(n):
    return bytes([n]) if n < 0xfd else b"\xfd" + struct.pack("<H", n)

def coinbase_with(payload: bytes, height=1234, extra=b""):
    script = bytes([2]) + struct.pack("<H", height) + bytes([len(payload)]) + payload + extra
    return (struct.pack("<I", 1) + b"\x01" + b"\x00" * 32 + b"\xff\xff\xff\xff" + varint(len(script)) + script
            + b"\xff\xff\xff\xff" + b"\x01" + struct.pack("<q", 500_000_000) + b"\x01\x51" + struct.pack("<I", 0))

def header(algo, merkle, nonce, auxflag=False):
    v = 0x20000000 | (A.WATTX_ALGO_IDS[algo] << 8) | (A.AUXPOW_VERSION_FLAG if auxflag else 0)
    return (struct.pack("<I", v) + os.urandom(32) + merkle + struct.pack("<III", 1_700_000_000, 0x1d00ffff, nonce)
            + b"\x00" * 64 + b"\x00" * 32 + b"\xff\xff\xff\xff" + b"\x00" + b"\x00" * 4 + b"\x00" * 32 + b"\x00" * 4)

def build_parent(work, chain, algo=None, mine_to=None, auxflag=False, coinbase=None, extra_txids=()):
    root = bytes.fromhex(work["root"])
    cb = coinbase or coinbase_with(A.MAGIC + root)
    txid = A.sha256d(A.coinbase_legacy_bytes(cb))
    branch = []
    merkle = txid
    for t in extra_txids:          # coinbase + one sibling → branch of 1
        branch.append(t); merkle = A.sha256d(merkle + t)
    algo = algo or A.CHAIN_ALGO[chain]
    nonce = 0
    while True:
        h = header(algo, merkle, nonce, auxflag)
        if mine_to is None:
            break
        pw = A.sha256d(h) if algo == "sha256d" else A.scrypt_pow(h)
        if A.hash_to_int(pw) <= mine_to:
            break
        nonce += 1
    c = work["chains"][chain]
    return {"chain": chain, "work_hash": c["work_hash"], "header": h.hex(), "coinbase": cb.hex(),
            "coinbase_branch": [b.hex() for b in branch], "aux_branch": c["aux_branch"]}

# ── mock WATTx node ──────────────────────────────────────────────────────────
CONFIRMED = {}
class RPC(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        h = req["params"][0]
        body = {"result": {"hash": h, "confirmations": CONFIRMED[h]}, "error": None} if h in CONFIRMED \
            else {"result": None, "error": {"code": -5, "message": "Block not found"}}
        out = json.dumps(body).encode()
        self.send_response(200 if h in CONFIRMED else 500); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), RPC)
threading.Thread(target=srv.serve_forever, daemon=True).start()

home = tempfile.mkdtemp(prefix="gen-aux-")
cm = MultiChainManager(genesis_home=home)
mgr = A.AuxPowManager(cm, home, mode="on", rpc=A.WattxRpc(f"http://127.0.0.1:{srv.server_port}"), secret="s3cret", min_conf=2)
for ct in ChainType:
    ch = cm.get_chain(ct); ch.aux_verifier = mgr.verify_stored; ch.aux_enqueue = mgr.enqueue

# 1. native sha256d → INPUT
w = mgr.get_work()
check("commitment is GNSS + root", w["commitment"] == (b"GNSS".hex() + w["root"]))
check("7 chains with algo mapping", [w["chains"][c]["algo"] for c in A.CHAIN_ORDER] ==
      ["randomx", "kheavyhash", "ethash", "equihash", "x11", "sha256d", "scrypt"])
p = build_parent(w, "input", mine_to=A.POW_LIMIT)
r = mgr.submit(p)
check("native sha256d share mines INPUT block", r["accepted"] and r["mode"] == "native", json.dumps(r))
blk = cm.get_chain(ChainType.INPUT).get_latest_block()
ok, msg = cm.get_chain(ChainType.INPUT).verify_block(blk)
check("stored block re-verifies", ok, msg)
expect_reject("same WATTx header can't be reused", lambda: mgr.submit(p), "unknown or expired template")

# replay with a fresh template but the same header
w2 = mgr.get_work()
p_re = dict(p, work_hash=w2["chains"]["input"]["work_hash"], aux_branch=w2["chains"]["input"]["aux_branch"])
expect_reject("replayed header vs new template fails commitment", lambda: mgr.submit(p_re), "commitment")

# 2. native scrypt → OUTPUT, with a second tx in the parent block (coinbase branch of 1)
w = mgr.get_work()
p = build_parent(w, "output", mine_to=A.POW_LIMIT, extra_txids=[os.urandom(32)])
r = mgr.submit(p)
check("native scrypt share mines OUTPUT block (coinbase branch)", r["accepted"] and r["mode"] == "native")

# 3. rejections
w = mgr.get_work()
expect_reject("wrong algo for chain", lambda: mgr.submit(build_parent(w, "cpu", algo="sha256d", mine_to=A.POW_LIMIT)), "merge-mined with randomx")
cb_none = coinbase_with(b"no commitment here, just text....xx")
expect_reject("missing commitment", lambda: mgr.submit(build_parent(w, "input", mine_to=A.POW_LIMIT, coinbase=cb_none)), "commitment")
root = bytes.fromhex(w["root"])
cb_dup = coinbase_with(A.MAGIC + root, extra=b"\x24" + A.MAGIC + os.urandom(32))
expect_reject("duplicate GNSS tag", lambda: mgr.submit(build_parent(w, "input", mine_to=A.POW_LIMIT, coinbase=cb_dup)), "exactly once")
bad = build_parent(w, "input", mine_to=A.POW_LIMIT); bad["coinbase_branch"] = [os.urandom(32).hex()]
expect_reject("coinbase not in header merkle root", lambda: mgr.submit(bad), "merkle root")
bad = build_parent(w, "input", mine_to=A.POW_LIMIT); bad["aux_branch"] = [os.urandom(32).hex()] * 3
expect_reject("forged aux branch", lambda: mgr.submit(bad), "commitment")
_orig_target = mgr.target
mgr.target = lambda c: (1 << 200) if c == "input" else _orig_target(c)
w = mgr.get_work()
weak = build_parent(w, "input", mine_to=A.POW_LIMIT)  # meets old target, not the new one (almost surely)
expect_reject("insufficient native work", lambda: mgr.submit(weak), "does not meet")
mgr.target = _orig_target

# 4. non-native algos
w = mgr.get_work()
p_rx = build_parent(w, "cpu")
expect_reject("randomx without RPC confirmation or attestation", lambda: mgr.submit(p_rx), "cannot verify randomx")
p_rx["pow_hash"] = ("01" + "00" * 31)
r = mgr.submit(p_rx, attested_ok=True)
check("attested randomx share accepted (pool secret)", r["accepted"] and r["mode"] == "attested")
w = mgr.get_work()
p_hi = build_parent(w, "cpu"); p_hi["pow_hash"] = "ff" * 32
expect_reject("attested share must still meet target", lambda: mgr.submit(p_hi, attested_ok=True), "does not meet")

# 5. wattx-chain mode via node RPC (kheavyhash → GPU)
w = mgr.get_work()
p_kh = build_parent(w, "gpu")
hdr = A.parse_wattx_header(bytes.fromhex(p_kh["header"]))
CONFIRMED[hdr.block_hash_display] = 1
expect_reject("1 confirmation < min_conf 2", lambda: mgr.submit(p_kh), "cannot verify")
CONFIRMED[hdr.block_hash_display] = 3
r = mgr.submit(p_kh)
check("confirmed WATTx kheavyhash block mines GPU block", r["accepted"] and r["mode"] == "wattx-chain")
ok, msg = cm.get_chain(ChainType.GPU).verify_block(cm.get_chain(ChainType.GPU).get_latest_block())
check("GPU block re-verifies against node", ok and "confirmed 3" in msg, msg)

# 6. a merge-mined WATTx header (AuxPoW flag) is not native even for sha256d
w = mgr.get_work()
p_aux = build_parent(w, "input", mine_to=A.POW_LIMIT, auxflag=True)
expect_reject("AuxPoW-flag WATTx header not natively verifiable", lambda: mgr.submit(p_aux), "cannot verify sha256d")
hdr = A.parse_wattx_header(bytes.fromhex(p_aux["header"])); CONFIRMED[hdr.block_hash_display] = 6
r = mgr.submit(p_aux)
check("…but accepted once the node confirms that WATTx block", r["accepted"] and r["mode"] == "wattx-chain")

# 7. enforce mode: self-mining queues, merge-mined block includes the queue
for ct in ChainType: cm.get_chain(ct).merge_mining_enforced = True
net = cm.get_chain(ChainType.NETWORK)
h0 = net.get_height()
pb = net.mine_block(BlockData(action="transfer", payload={"bytes": 4096, "prompt": "should be redacted on explorer"}), difficulty=1)
check("enforce: mine_block queues instead of mining", getattr(pb, "pending", False) and net.get_height() == h0, pb.hash)
w = mgr.get_work()
check("next NETWORK template carries the queued tx", w["chains"]["network"]["tx_count"] == 1)
p_x11 = build_parent(w, "network"); p_x11["pow_hash"] = "00" * 32
r = mgr.submit(p_x11, attested_ok=True)
blk = net.get_latest_block()
txs = blk.data.payload["transactions"]
check("merge-mined NETWORK block includes it, mempool drained", r["transactions"] == 1 and txs[0]["action"] == "transfer" and mgr.mempool_size("network") == 0)

# 8. tamper detection on stored block
blk.data.payload["transactions"][0]["payload"]["bytes"] = 1
ok, msg = net.verify_block(blk)
check("tampered block fails re-verification", not ok and "work hash" in msg, msg)

# 9. retarget after 10 fast blocks
before = mgr.target("input")
for i in range(10):
    w = mgr.get_work()
    mgr.submit(build_parent(w, "input", mine_to=mgr.target("input")))
after = mgr.target("input")
check("retarget hardens after fast blocks (≤ 4× per step)", after < before and after >= before // 4, f"{before:x} → {after:x}")

# 10. explorer-facing status
st = mgr.status()
check("status counts modes", st["chains"]["input"]["merge_mined"].get("native", 0) >= 11 and st["chains"]["gpu"]["merge_mined"].get("wattx-chain") == 1)

srv.shutdown()
print(f"\n{FAILS} FAILED" if FAILS else "\nALL PASSED")
sys.exit(1 if FAILS else 0)
