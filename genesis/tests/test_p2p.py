"""P2P chain-sync test: several genesis nodes talking real HTTP on localhost.

Run: python genesis/tests/test_p2p.py   (needs fastapi + uvicorn)
"""
import json, os, socket, struct, sys, tempfile, threading, time, glob
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import uvicorn
from fastapi import FastAPI

from genesis.chains.multi_chain import MultiChainManager, ChainType, BlockData, Chain
from genesis.chains import auxpow as A
from genesis.network import chain_sync as S

FAILS = 0
def check(name, cond, extra=""):
    global FAILS
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  {extra}" if extra else ""))
    if not cond: FAILS += 1

def wait_for(fn, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if fn(): return True
        time.sleep(0.1)
    return False

# ── WATTx parent construction (same format as test_auxpow) ───────────────────
def varint(n): return bytes([n]) if n < 0xfd else b"\xfd" + struct.pack("<H", n)

def coinbase_with(payload):
    script = bytes([2]) + struct.pack("<H", 1234) + bytes([len(payload)]) + payload + os.urandom(4)
    return (struct.pack("<I", 1) + b"\x01" + b"\x00" * 32 + b"\xff\xff\xff\xff" + varint(len(script)) + script
            + b"\xff\xff\xff\xff" + b"\x01" + struct.pack("<q", 500_000_000) + b"\x01\x51" + struct.pack("<I", 0))

def header(algo, merkle, nonce):
    v = 0x20000000 | (A.WATTX_ALGO_IDS[algo] << 8)
    return (struct.pack("<I", v) + os.urandom(32) + merkle + struct.pack("<III", 1_700_000_000, 0x1d00ffff, nonce)
            + b"\x00" * 64 + b"\x00" * 32 + b"\xff\xff\xff\xff" + b"\x00" + b"\x00" * 4 + b"\x00" * 32 + b"\x00" * 4)

def parent_proof(work, chain, mine_to=None):
    cb = coinbase_with(A.MAGIC + bytes.fromhex(work["root"]))
    merkle = A.sha256d(A.coinbase_legacy_bytes(cb))
    algo = A.CHAIN_ALGO[chain]
    nonce = 0
    while True:
        h = header(algo, merkle, nonce)
        if mine_to is None: break
        pw = A.sha256d(h) if algo == "sha256d" else A.scrypt_pow(h)
        if A.hash_to_int(pw) <= mine_to: break
        nonce += 1
    c = work["chains"][chain]
    return {"chain": chain, "work_hash": c["work_hash"], "header": h.hex(), "coinbase": cb.hex(),
            "coinbase_branch": [], "aux_branch": c["aux_branch"]}

# ── a node = chains + auxpow + sync + HTTP server ───────────────────────────
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Node:
    def __init__(self, name, peers=(), trusted=(), key="", open_network=False, max_reorg=500, port=None):
        self.name = name
        self.port = port or free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.home = tempfile.mkdtemp(prefix=f"gen-p2p-{name}-")
        self.cm = MultiChainManager(genesis_home=self.home)
        self.aux = A.AuxPowManager(self.cm, self.home, mode="on", secret="pool-secret")
        for ct in ChainType:
            ch = self.cm.get_chain(ct); ch.aux_verifier = self.aux.verify_stored; ch.aux_enqueue = self.aux.enqueue
        self.sync = S.SyncManager(self.cm, self.aux, self.home, peers=list(peers), trusted=list(trusted),
                                  self_url=self.url, key=key, open_network=open_network, interval=3600,
                                  max_reorg=max_reorg, timeout=5)
        app = FastAPI()
        app.include_router(S.create_p2p_router(lambda: self.sync))
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))
        threading.Thread(target=self.server.run, daemon=True).start()
        wait_for(lambda: self.server.started, 10)

    def chain(self, c): return self.cm.get_chain(ChainType(c))
    def tip(self, c): return self.chain(c).get_latest_block().hash
    def height(self, c): return self.chain(c).get_height()

    def merge_mine(self, chain="input", n=1, attested=False):
        for _ in range(n):
            w = self.aux.get_work()
            if attested:
                p = parent_proof(w, chain); p["pow_hash"] = "00" * 32
                r = self.aux.submit(p, attested_ok=True)
            else:
                r = self.aux.submit(parent_proof(w, chain, mine_to=self.aux.target(chain)))
            assert r["accepted"], r
            time.sleep(0.002)   # distinct timestamps (median-time-past rule)

    def self_mine(self, chain="cpu", n=1):
        for i in range(n):
            self.chain(chain).mine_block(BlockData(action="compute", payload={"job": f"{self.name}-{i}-{time.time_ns()}"}), difficulty=2)

    def peer(self, url): return self.sync.peers[url]


print("── fixed base blocks")
a = Node("a")
b = Node("b", peers=[a.url])
for ct in ChainType:
    if a.chain(ct.value).get_block(1).hash != b.chain(ct.value).get_block(1).hash: break
else:
    ct = None
check("block 0 and block 1 identical on two fresh nodes (all 7 chains)", ct is None)
check("both report a canonical base", all(a.sync.compatible.values()) and all(b.sync.compatible.values()))

print("── initial sync")
a.merge_mine("input", 4)
a.self_mine("cpu", 2)
b.sync.sync_round()
check("B pulls A's merge-mined INPUT blocks", b.tip("input") == a.tip("input") and b.height("input") == 6, f"B={b.height('input')}")
check("B pulls A's self-mined CPU blocks (X25X verified)", b.tip("cpu") == a.tip("cpu"))
check("chainwork matches after sync", b.chain("input").chainwork() == a.chain("input").chainwork())
ok, msg = b.chain("input").verify_block(b.chain("input").get_latest_block())
check("synced block re-verifies on B", ok, msg)
b.sync.sync_round()
check("second round is a no-op", b.sync.stats["blocks_synced"] == 6 and b.sync.stats["reorgs"] == 0, json.dumps(b.sync.stats))

print("── announcements")
a2 = a  # A learns B via config so A announces to it
a.sync.peers[b.url] = S.Peer(b.url, configured=True)
a.sync.start(); b.sync.start()
time.sleep(0.5)
a.merge_mine("input", 1)
check("B syncs A's new block from the announcement (no polling)", wait_for(lambda: b.tip("input") == a.tip("input"), 10),
      f"A={a.height('input')} B={b.height('input')}")
b.merge_mine("input", 1)
check("…and A syncs B's block the same way", wait_for(lambda: a.tip("input") == b.tip("input"), 10))
a.sync.stop(); b.sync.stop(); time.sleep(0.7)

print("── fork + reorg to most work")
# partition: both extend INPUT independently. A queues a tx first so its block carries data.
a.aux.enqueue("input", {"action": "ingest", "payload": {"doc": "only-on-A"}, "size_bytes": 10})
a.merge_mine("input", 2)
b.merge_mine("input", 3)
fork_h = a.height("input") - 2
check("chains diverged", a.tip("input") != b.tip("input"))
b.sync.sync_round()
check("B ignores A's branch (less work)", b.height("input") == fork_h + 3 and b.sync.stats["reorgs"] == 0)
a.sync.sync_round()
check("A reorgs onto B's heavier branch", a.tip("input") == b.tip("input") and a.sync.stats["reorgs"] == 1, json.dumps(a.sync.stats))
orphans = glob.glob(os.path.join(a.home, "orphans", "input", "*.json"))
saved = json.load(open(orphans[0])) if orphans else []
check("A saved its 2 orphaned blocks before replacing them", len(saved) == 2)
check("A's orphaned tx went back to its mempool", a.aux.mempool_size("input") == 1)
check("A's chain is internally consistent after reorg",
      all(a.chain("input").get_block(i).previous_hash == a.chain("input").get_block(i - 1).hash for i in range(2, a.height("input"))))
check("A's work cache matches B after reorg", a.chain("input").chainwork() == b.chain("input").chainwork())
a.merge_mine("input", 1)
check("A mines on the new tip (requeued tx included)", a.aux.mempool_size("input") == 0)
b.sync.sync_round()
check("B follows", b.tip("input") == a.tip("input"))

print("── difficulty is consensus")
# push both past a retarget boundary
need = A.RETARGET_INTERVAL - (a.chain("input").aux_history(a.height("input"))[0] % A.RETARGET_INTERVAL)
a.merge_mine("input", need)
b.sync.sync_round()
check("retarget happened and B computes the same next target", a.aux.target("input") < A.POW_LIMIT and a.aux.target("input") == b.aux.target("input"),
      f"{a.aux.target('input'):x}")

c = Node("c")                                   # an attacker serving cheap blocks
for cc in ChainType:  # copy A's INPUT chain into C so it extends the same history
    pass
blocks = a.chain("input").get_blocks_range(2, 10**6)
c.chain("input").replace_from(1, blocks)
c.aux.target = lambda ch, _o=c.aux.target: A.POW_LIMIT     # C ignores the retarget
c.merge_mine("input", 3)
a.sync.peers[c.url] = S.Peer(c.url, configured=True)
h0 = a.height("input")
a.sync.sync_round(only_peer=c.url)
check("A rejects blocks that declare an easier-than-consensus target", a.height("input") == h0)
check("…and bans the peer", a.peer(c.url).banned_until > time.time(), a.peer(c.url).last_error or "")

print("── tampering and trust")
d = Node("d")
d.chain("input").replace_from(1, a.chain("input").get_blocks_range(2, 10**6))
d.merge_mine("input", 1)
tb = d.chain("input").get_latest_block()
tb.data.payload["tx_count"] = 999; tb._hash = None
d.chain("input").replace_from(tb.index - 1, [tb])               # hash recomputed, content forged
a.sync.peers[d.url] = S.Peer(d.url, configured=True)
h0 = a.height("input")
a.sync.sync_round(only_peer=d.url)
check("A rejects a block whose contents don't match its merge-mined work hash", a.height("input") == h0, a.peer(d.url).last_error or "")

e = Node("e")                                   # randomx (CPU chain) shares can only be pool-attested
e.chain("cpu").replace_from(1, a.chain("cpu").get_blocks_range(2, 10**6))
e.merge_mine("cpu", 2, attested=True)
a.sync.peers[e.url] = S.Peer(e.url, configured=True)
hc = a.height("cpu")
a.sync.sync_round(only_peer=e.url)
check("attested (pool-only) blocks refused from an untrusted peer, without a ban", a.height("cpu") == hc and "isn't trusted" in (a.peer(e.url).last_error or "") and a.peer(e.url).banned_until == 0,
      a.peer(e.url).last_error or "")
a.sync.peers[e.url] = S.Peer(e.url, trusted=True, configured=True)
a.sync.sync_round(only_peer=e.url)
check("…and accepted from a trusted peer", a.tip("cpu") == e.tip("cpu"))

print("── reorg depth limit")
f = Node("f", max_reorg=2)
f.chain("input").replace_from(1, a.chain("input").get_blocks_range(2, 10**6))
f.merge_mine("input", 4)          # f's private branch
a.merge_mine("input", 6)          # A's heavier branch from the same point
f.sync.peers[a.url] = S.Peer(a.url, configured=True)
fh = f.tip("input")
f.sync.sync_round()
check("F refuses a reorg deeper than GENESIS_P2P_MAX_REORG", f.tip("input") == fh and "exceeds" in (f.peer(a.url).last_error or ""),
      f.peer(a.url).last_error or "")

print("── access control")
g = Node("g", key="net-key")
import urllib.request, urllib.error
try:
    urllib.request.urlopen(g.url + "/p2p/info", timeout=5); code = 200
except urllib.error.HTTPError as ex:
    code = ex.code
check("node with GENESIS_P2P_KEY refuses requests without the key", code == 401)
h = Node("h", peers=[g.url], key="net-key")
h.sync.sync_round()
check("…and serves peers that send it", h.peer(g.url).last_seen is not None)
r = a.sync.handle_announce({"url": "http://127.0.0.1:1", "chain": "input"})
check("announcement from an unknown peer is ignored (closed network)", not r["ok"])
o = Node("o", open_network=True)
r = o.sync.handle_announce({"url": a.url, "chain": "input"})
check("open network learns the announcing peer", r["ok"] and a.url in o.sync.peers)
o.sync.sync_round()
check("…and syncs from it", o.tip("input") == a.tip("input"), f"o={o.height('input')} a={a.height('input')}")
check("…keeping the verifiable prefix of A's CPU chain and stopping at the attested blocks",
      o.height("cpu") == 4 and o.peer(a.url).banned_until == 0, f"o cpu={o.height('cpu')} err={o.peer(a.url).last_error}")

print("\nALL PASSED" if FAILS == 0 else f"\n{FAILS} FAILED")
sys.exit(1 if FAILS else 0)
