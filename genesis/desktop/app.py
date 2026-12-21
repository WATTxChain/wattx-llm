"""
GH0ST_B0Y Node Manager — desktop app for the 7 genesis chains.

  python -m genesis.desktop            (from the wattx-llm repo root)

Runs (or attaches to) a genesis node and shows its chains, sync state, peers, blocks,
merged mining and your wallets. Read-only for wallets: no keys are stored.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from genesis.desktop import backend as B
from genesis.desktop.qtcompat import QAction, QT_API, QtCore, QtGui, QtWidgets, Signal, exec_app, exec_dialog

Qt = QtCore.Qt
POLL_S = 3.0
WALLET_POLL_S = 30.0

STYLE = """
QWidget { background: #0b0b12; font-size: 13px; }   /* text colors: palette (keeps placeholders dim) */
QTabWidget::pane { border: 1px solid #23233a; }
QTabBar::tab { background: #12121d; padding: 7px 14px; border: 1px solid #23233a; border-bottom: none; }
QTabBar::tab:selected { background: #1a1a2b; color: #00f5ff; }
QPushButton { background: #1a1a2b; border: 1px solid #34345a; padding: 5px 12px; border-radius: 4px; }
QPushButton:hover { border-color: #00f5ff; }
QPushButton#primary { background: #003a40; border-color: #00f5ff; color: #00f5ff; }
QPushButton#danger { border-color: #ff4d6d; color: #ff4d6d; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {
  background: #111119; color: #4a4a5e; border-color: #23233a; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #4a4a6e; border-radius: 3px; background: #12121d; }
QCheckBox::indicator:checked { background: #00a8b0; border-color: #00f5ff; }
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QListWidget {
  background: #12121d; border: 1px solid #2a2a44; border-radius: 3px; padding: 3px; selection-background-color: #00525a; }
QTableWidget { background: #0f0f18; gridline-color: #20203a; alternate-background-color: #13131f; }
QHeaderView::section { background: #16162a; padding: 4px; border: none; border-right: 1px solid #23233a; color: #9a9ab8; }
QGroupBox { border: 1px solid #23233a; border-radius: 5px; margin-top: 14px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #00f5ff; }
QLabel#muted { color: #8888a6; }
QLabel#big { font-size: 22px; font-weight: 600; }
QFrame#card { background: #11111c; border: 1px solid #23233a; border-radius: 6px; }
QFrame#card QLabel { background: transparent; }
"""

SYNC_COLORS = {"synced": "#3ddc84", "offline": "#ff4d6d", "P2P off": "#8888a6", "no peers": "#e0b000"}


def short(h: Optional[str], n: int = 10) -> str:
    return f"{h[:n]}…" if h else "—"


def ago(ts: Optional[str]) -> str:
    if not ts:
        return "—"
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        s = int((datetime.now(timezone.utc) - dt).total_seconds())
    except ValueError:
        return ts
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{s // n}{unit} ago"
    return f"{max(s, 0)}s ago"


def fmt_num(v: Any, digits: int = 2) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.{digits}f}"
    return f"{v:,}" if isinstance(v, int) else str(v)


def item(text: Any, align_right: bool = False, color: Optional[str] = None, tip: Optional[str] = None) -> QtWidgets.QTableWidgetItem:
    it = QtWidgets.QTableWidgetItem("—" if text is None else str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if align_right:
        it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
    if color:
        it.setForeground(QtGui.QBrush(QtGui.QColor(color)))
    if tip:
        it.setToolTip(tip)
    return it


def table(headers: List[str]) -> QtWidgets.QTableWidget:
    t = QtWidgets.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    t.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
    t.horizontalHeader().setStretchLastSection(True)
    return t


# ── background workers ───────────────────────────────────────────────────────

class Poller(QtCore.QThread):
    """Polls the node API off the UI thread."""
    snapshot = Signal(dict)

    def __init__(self, get_url):
        super().__init__()
        self.get_url = get_url
        self._wake = threading.Event()
        self._stop = False

    def run(self):
        while not self._stop:
            self.snapshot.emit(B.NodeApi(self.get_url()).snapshot())
            self._wake.wait(POLL_S)
            self._wake.clear()

    def poke(self):
        self._wake.set()

    def stop(self):
        self._stop = True
        self._wake.set()
        self.wait(3000)


class Task(QtCore.QThread):
    """Run one blocking call off the UI thread; deliver (result, error)."""
    done = Signal(object, object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(), None)
        except Exception as e:
            self.done.emit(None, e)


class LogBridge(QtCore.QObject):
    line = Signal(str)


# ── tabs ─────────────────────────────────────────────────────────────────────

class OverviewTab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        self.summary = QtWidgets.QLabel("Waiting for the node…")
        self.summary.setObjectName("muted")
        lay.addWidget(self.summary)
        self.grid = QtWidgets.QGridLayout()
        self.grid.setSpacing(10)
        lay.addLayout(self.grid)
        self.cards: Dict[str, Dict[str, QtWidgets.QLabel]] = {}
        for i, c in enumerate(B.CHAINS):
            frame = QtWidgets.QFrame()
            frame.setObjectName("card")
            v = QtWidgets.QVBoxLayout(frame)
            title = QtWidgets.QLabel(f"<b>{c.upper()}</b> <span style='color:#8888a6'>· {B.CHAIN_ALGO[c]}</span>")
            height = QtWidgets.QLabel("—"); height.setObjectName("big")
            sync = QtWidgets.QLabel("—")
            detail = QtWidgets.QLabel("—"); detail.setObjectName("muted"); detail.setWordWrap(True)
            for w in (title, height, sync, detail):
                v.addWidget(w)
            self.cards[c] = {"height": height, "sync": sync, "detail": detail}
            self.grid.addWidget(frame, i // 4, i % 4)
        lay.addStretch(1)

    def update_snapshot(self, snap: Dict[str, Any]):
        rows = B.chain_rows(snap)
        p2p = snap.get("p2p") or {}
        live_peers = [p for p in p2p.get("peers", []) if p.get("last_seen") and not p.get("banned")]
        if snap.get("ok"):
            total = sum(r["height"] or 0 for r in rows)
            stats = p2p.get("stats") or {}
            self.summary.setText(
                f"{total:,} blocks across 7 chains · peers {len(live_peers)}/{len(p2p.get('peers', []))} online · "
                f"synced {stats.get('blocks_synced', 0):,} · reorgs {stats.get('reorgs', 0)} · "
                f"merged mining {(snap.get('aux') or {}).get('mode', 'off')}")
        else:
            self.summary.setText("Node offline. Start it, or check the API address in Settings.")
        for r in rows:
            card = self.cards[r["chain"]]
            card["height"].setText(fmt_num(r["height"]))
            color = SYNC_COLORS.get(r["sync"], "#ff9f1c")
            text = r["sync"] if r["compatible"] else "can't sync (old block 1)"
            card["sync"].setText(f"<span style='color:{color if r['compatible'] else '#ff4d6d'}'>● {text}</span>")
            diff = f"diff {r['difficulty']:,.1f}" if isinstance(r["difficulty"], (int, float)) else "diff —"
            card["detail"].setText(
                f"tip {short(r['tip'])} · {ago(r['tip_time'])}<br>"
                f"{fmt_num(r['blocks24h'])} blocks/24h · {diff} · mempool {fmt_num(r['mempool'])}<br>"
                f"merge-mined {fmt_num(r['merge_mined'])}"
                + (f" · best peer {fmt_num(r['peer_best'])}" if r["peer_best"] is not None else ""))


class PeersTab(QtWidgets.QWidget):
    changed = Signal()

    def __init__(self, cfg: B.Config):
        super().__init__()
        self.cfg = cfg
        lay = QtWidgets.QVBoxLayout(self)
        self.t = table(["Peer", "Trusted", "Status", "Last seen", "Heights (cpu/gpu/mem/sto/net/in/out)", "Note"])
        lay.addWidget(self.t, 3)
        row = QtWidgets.QHBoxLayout()
        self.new_url = QtWidgets.QLineEdit(); self.new_url.setPlaceholderText("https://genesis-p2p.example.com")
        self.new_trusted = QtWidgets.QCheckBox("trusted")
        self.new_trusted.setToolTip("Accept this peer's pool-attested blocks (shares this node can't re-check itself)")
        add = QtWidgets.QPushButton("Add peer"); add.clicked.connect(self.add_peer)
        rm = QtWidgets.QPushButton("Remove selected"); rm.clicked.connect(self.remove_peer)
        tr = QtWidgets.QPushButton("Toggle trusted"); tr.clicked.connect(self.toggle_trust)
        for w in (self.new_url, self.new_trusted, add, rm, tr):
            row.addWidget(w)
        lay.addLayout(row)
        note = QtWidgets.QLabel("Peer changes are saved to Settings and take effect when the node restarts.")
        note.setObjectName("muted")
        lay.addWidget(note)
        lay.addWidget(QtWidgets.QLabel("Sync log"))
        self.log = QtWidgets.QPlainTextEdit(); self.log.setReadOnly(True)
        lay.addWidget(self.log, 2)
        self._peer_urls: List[str] = []

    def update_snapshot(self, snap: Dict[str, Any]):
        p2p = snap.get("p2p")
        peers = (p2p or {}).get("peers", [])
        known = {p["url"]: p for p in peers}
        urls = list(dict.fromkeys(list(known) + self.cfg.peers + self.cfg.trusted_peers))
        self._peer_urls = urls
        self.t.setRowCount(len(urls))
        for i, u in enumerate(urls):
            p = known.get(u, {})
            trusted = p.get("trusted", u in self.cfg.trusted_peers)
            if not p:
                status, color = "not loaded (restart node)", "#8888a6"
            elif p.get("banned"):
                status, color = "banned", "#ff4d6d"
            elif p.get("last_seen"):
                status, color = "online", "#3ddc84"
            else:
                status, color = "unreachable", "#ff9f1c"
            seen = f"{int(time.time() - p['last_seen'])}s ago" if p.get("last_seen") else "—"
            heights = "/".join(fmt_num((p.get("chains") or {}).get(c, {}).get("height")) for c in B.CHAINS)
            self.t.setItem(i, 0, item(u))
            self.t.setItem(i, 1, item("yes" if trusted else "no", color="#00f5ff" if trusted else None))
            self.t.setItem(i, 2, item(status, color=color))
            self.t.setItem(i, 3, item(seen))
            self.t.setItem(i, 4, item(heights))
            self.t.setItem(i, 5, item(p.get("last_error") or "", tip=p.get("last_error")))
        self.t.resizeColumnsToContents()
        log = (p2p or {}).get("log")
        if log is not None:
            text = "\n".join(log)
            if text != self.log.toPlainText():
                self.log.setPlainText(text)
                self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        elif snap.get("errors", {}).get("p2p"):
            self.log.setPlainText(f"P2P status unavailable: {snap['errors']['p2p']}")

    def _selected(self) -> Optional[str]:
        r = self.t.currentRow()
        return self._peer_urls[r] if 0 <= r < len(self._peer_urls) else None

    def add_peer(self):
        u = self.new_url.text().strip().rstrip("/")
        if not u.startswith(("http://", "https://")):
            QtWidgets.QMessageBox.warning(self, "Add peer", "Enter the peer's P2P URL, starting with http:// or https://")
            return
        if u not in self.cfg.peers:
            self.cfg.peers.append(u)
        if self.new_trusted.isChecked() and u not in self.cfg.trusted_peers:
            self.cfg.trusted_peers.append(u)
        self.new_url.clear()
        self.changed.emit()

    def remove_peer(self):
        u = self._selected()
        if not u:
            return
        self.cfg.peers = [p for p in self.cfg.peers if p != u]
        self.cfg.trusted_peers = [p for p in self.cfg.trusted_peers if p != u]
        self.changed.emit()

    def toggle_trust(self):
        u = self._selected()
        if not u:
            return
        if u in self.cfg.trusted_peers:
            self.cfg.trusted_peers.remove(u)
        else:
            self.cfg.trusted_peers.append(u)
            if u not in self.cfg.peers:
                self.cfg.peers.append(u)
        self.changed.emit()


class BlocksTab(QtWidgets.QWidget):
    def __init__(self, get_api):
        super().__init__()
        self.get_api = get_api
        self.tasks: List[Task] = []
        lay = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        self.chain = QtWidgets.QComboBox(); self.chain.addItems([c.upper() for c in B.CHAINS])
        self.chain.currentIndexChanged.connect(lambda _: self.load())
        self.search = QtWidgets.QLineEdit(); self.search.setPlaceholderText("block number or hash")
        self.search.returnPressed.connect(self.lookup)
        refresh = QtWidgets.QPushButton("Refresh"); refresh.clicked.connect(self.load)
        self.older = QtWidgets.QPushButton("Older ›"); self.older.clicked.connect(self.load_older)
        for w in (QtWidgets.QLabel("Chain"), self.chain, self.search, refresh, self.older):
            top.addWidget(w)
        top.addStretch(1)
        lay.addLayout(top)
        split = QtWidgets.QSplitter(Qt.Vertical)
        self.t = table(["#", "Hash", "Age", "Action", "Proof", "Txs", "Size", "Node"])
        self.t.itemSelectionChanged.connect(self.show_selected)
        split.addWidget(self.t)
        self.detail = QtWidgets.QPlainTextEdit(); self.detail.setReadOnly(True)
        self.detail.setFont(QtGui.QFont("monospace", 10))
        split.addWidget(self.detail)
        split.setSizes([380, 260])
        lay.addWidget(split)
        self.rows: List[Dict[str, Any]] = []
        self.next_before: Optional[int] = None

    @property
    def chain_name(self) -> str:
        return B.CHAINS[self.chain.currentIndex()]

    def _run(self, fn, cb):
        t = Task(fn, self)
        t.done.connect(cb)
        t.finished.connect(lambda: self.tasks.remove(t) if t in self.tasks else None)
        self.tasks.append(t)
        t.start()

    def load(self, before: Optional[int] = None):
        chain = self.chain_name
        self._run(lambda: self.get_api().blocks(chain, before=before), lambda r, e: self._loaded(r, e, append=before is not None))

    def load_older(self):
        if self.next_before is not None:
            self.load(self.next_before)

    def _loaded(self, res, err, append=False):
        if err:
            self.detail.setPlainText(f"Couldn't load blocks: {err}")
            return
        self.rows = (self.rows if append else []) + res["blocks"]
        self.next_before = res.get("next_before")
        self.older.setEnabled(self.next_before is not None)
        self.t.setRowCount(len(self.rows))
        for i, b in enumerate(self.rows):
            mm = b.get("merge_mined")
            proof = f"WATTx {mm['algo']} ({mm['mode']})" if mm else ("X25X" if b.get("algorithms") else ("fixed" if b["index"] <= 1 else "—"))
            self.t.setItem(i, 0, item(b["index"], align_right=True))
            self.t.setItem(i, 1, item(short(b["hash"], 16), tip=b["hash"]))
            self.t.setItem(i, 2, item(ago(b["timestamp"]), tip=b["timestamp"]))
            self.t.setItem(i, 3, item(b.get("action")))
            self.t.setItem(i, 4, item(proof, color="#00f5ff" if mm else None))
            self.t.setItem(i, 5, item(b.get("tx_count"), align_right=True))
            self.t.setItem(i, 6, item(fmt_num(b.get("size_bytes")), align_right=True))
            self.t.setItem(i, 7, item(b.get("node_id")))
        self.t.resizeColumnsToContents()

    def show_selected(self):
        r = self.t.currentRow()
        if 0 <= r < len(self.rows):
            self._fetch(str(self.rows[r]["index"]))

    def lookup(self):
        ref = self.search.text().strip()
        if ref:
            self._fetch(ref)

    def _fetch(self, ref: str):
        chain = self.chain_name
        self._run(lambda: self.get_api().block(chain, ref), self._show_block)

    def _show_block(self, res, err):
        if err:
            self.detail.setPlainText(f"Block not found or node unreachable: {err}")
            return
        v = res.get("verification") or {}
        head = f"{'VALID' if v.get('valid') else 'INVALID'} — {v.get('message', '')}\n\n"
        self.detail.setPlainText(head + json.dumps(res, indent=2))


class MergeMiningTab(QtWidgets.QWidget):
    def __init__(self, cfg: B.Config):
        super().__init__()
        self.cfg = cfg
        lay = QtWidgets.QVBoxLayout(self)
        self.mode = QtWidgets.QLabel("—")
        lay.addWidget(self.mode)
        self.t = table(["Chain", "WATTx algorithm", "Difficulty", "Target", "Queued records", "native", "wattx-chain", "attested"])
        self.t.horizontalHeader().setStretchLastSection(False)
        self.t.horizontalHeader().setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        lay.addWidget(self.t, 2)
        box = QtWidgets.QGroupBox("Connect your WATTx stratum (wattxd on this machine)")
        b = QtWidgets.QVBoxLayout(box)
        self.conf = QtWidgets.QPlainTextEdit(); self.conf.setReadOnly(True); self.conf.setMaximumHeight(80)
        self.conf.setFont(QtGui.QFont("monospace", 10))
        copy = QtWidgets.QPushButton("Copy"); copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.conf.toPlainText()))
        hint = QtWidgets.QLabel("The secret lets the stratum submit shares only it can verify (RandomX, kHeavyHash, Ethash, "
                                "Equihash, X11). It stays on localhost. Your stratum's chain config also needs chain_id 22356 "
                                "for WATTx blocks to land.")
        hint.setObjectName("muted"); hint.setWordWrap(True)
        b.addWidget(self.conf); b.addWidget(copy, 0, Qt.AlignLeft); b.addWidget(hint)
        lay.addWidget(box)
        self.refresh_conf()

    def refresh_conf(self):
        if self.cfg.mode == "local":
            self.conf.setPlainText(B.wattxd_conf_lines(self.cfg))
        else:
            self.conf.setPlainText("# Connected to a remote node: use the genesisaux settings on that machine.")

    def update_snapshot(self, snap: Dict[str, Any]):
        aux = snap.get("aux")
        if aux is None:
            self.mode.setText(f"Merged mining unavailable: {snap.get('errors', {}).get('aux', 'node offline')}")
            self.t.setRowCount(0)
            return
        self.mode.setText(f"Mode <b>{aux.get('mode')}</b> · WATTx node verification "
                          f"{'on' if aux.get('rpc') else 'off'} · target block time {aux.get('block_seconds')}s")
        chains = aux.get("chains", {})
        self.t.setRowCount(len(B.CHAINS))
        for i, c in enumerate(B.CHAINS):
            a = chains.get(c, {})
            mm = a.get("merge_mined") or {}
            self.t.setItem(i, 0, item(c.upper()))
            self.t.setItem(i, 1, item(B.CHAIN_ALGO[c]))
            self.t.setItem(i, 2, item(fmt_num(a.get("difficulty"), 1), align_right=True))
            self.t.setItem(i, 3, item(short(a.get("target"), 14), tip=a.get("target")))
            self.t.setItem(i, 4, item(a.get("mempool"), align_right=True))
            for j, m in enumerate(("native", "wattx-chain", "attested")):
                self.t.setItem(i, 5 + j, item(mm.get(m, 0), align_right=True))
        for col in (0, 1, 2, 4, 5, 6, 7):
            self.t.resizeColumnToContents(col)


class WalletsTab(QtWidgets.QWidget):
    def __init__(self, cfg: B.Config):
        super().__init__()
        self.cfg = cfg
        self.tasks: List[Task] = []
        lay = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel("Read-only. Balances come from your own nodes and RPC endpoints; no keys are stored here. "
                                "Set the endpoints in Settings.")
        note.setObjectName("muted"); note.setWordWrap(True)
        lay.addWidget(note)
        wtx = QtWidgets.QGroupBox("WTX (WATTx)")
        w = QtWidgets.QVBoxLayout(wtx)
        self.wtx_bal = QtWidgets.QLabel("—"); self.wtx_bal.setObjectName("big")
        self.wtx_detail = QtWidgets.QLabel("—"); self.wtx_detail.setObjectName("muted"); self.wtx_detail.setWordWrap(True)
        w.addWidget(self.wtx_bal); w.addWidget(self.wtx_detail)
        lay.addWidget(wtx)
        evm = QtWidgets.QGroupBox("EVM accounts")
        e = QtWidgets.QVBoxLayout(evm)
        self.evm_head = QtWidgets.QLabel("—"); self.evm_head.setObjectName("muted")
        self.evm_t = table(["Label", "Address", "Balance"])
        e.addWidget(self.evm_head); e.addWidget(self.evm_t)
        lay.addWidget(evm, 1)
        refresh = QtWidgets.QPushButton("Refresh balances"); refresh.clicked.connect(self.refresh)
        lay.addWidget(refresh, 0, Qt.AlignLeft)

    def _run(self, fn, cb):
        t = Task(fn, self)
        t.done.connect(cb)
        t.finished.connect(lambda: self.tasks.remove(t) if t in self.tasks else None)
        self.tasks.append(t)
        t.start()

    def refresh(self):
        cfg = self.cfg
        self._run(lambda: B.wtx_wallet(cfg), self._wtx)
        self._run(lambda: B.evm_balances(cfg), self._evm)

    def _wtx(self, res, err):
        res = res or {"error": str(err)}
        if res.get("trusted") is not None:
            self.wtx_bal.setText(f"{res['trusted']:,.8f} WTX" if isinstance(res["trusted"], (int, float)) else str(res["trusted"]))
        else:
            self.wtx_bal.setText("—")
        parts = []
        for k, label in (("pending", "pending"), ("immature", "immature"), ("staked", "staking")):
            if isinstance(res.get(k), (int, float)) and res[k]:
                parts.append(f"{label} {res[k]:,.8f}")
        ch = res.get("chain")
        if ch:
            parts.append(f"node {ch.get('network')} at block {fmt_num(ch.get('blocks'))}/{fmt_num(ch.get('headers'))}")
        if res.get("error"):
            parts.append(f"<span style='color:#ff4d6d'>{res['error']}</span>")
        self.wtx_detail.setText(" · ".join(parts) or "—")

    def _evm(self, res, err):
        res = res or {"error": str(err)}
        if res.get("error"):
            self.evm_head.setText(res["error"])
            self.evm_t.setRowCount(0)
            return
        self.evm_head.setText(f"chain id {res['chain_id']}")
        accts = res["accounts"]
        self.evm_t.setRowCount(len(accts))
        for i, a in enumerate(accts):
            self.evm_t.setItem(i, 0, item(a.get("label")))
            self.evm_t.setItem(i, 1, item(a["address"]))
            bal = f"{a['balance']:,.6f} {res['symbol']}" if "balance" in a else a.get("error")
            self.evm_t.setItem(i, 2, item(bal, align_right=True, color=None if "balance" in a else "#ff4d6d"))
        self.evm_t.resizeColumnsToContents()


class SettingsTab(QtWidgets.QWidget):
    saved = Signal()

    def __init__(self, cfg: B.Config):
        super().__init__()
        self.cfg = cfg
        outer = QtWidgets.QVBoxLayout(self)
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        inner = QtWidgets.QWidget(); scroll.setWidget(inner)
        lay = QtWidgets.QVBoxLayout(inner)
        outer.addWidget(scroll)

        node = QtWidgets.QGroupBox("Node")
        f = QtWidgets.QFormLayout(node)
        self.mode = QtWidgets.QComboBox(); self.mode.addItems(["Run a node on this computer", "Connect to a running node"])
        self.remote = QtWidgets.QLineEdit()
        self.remote.setToolTip("Main API of a running node. For a VPS, tunnel it: ssh -L 8000:127.0.0.1:8000 your-vps")
        self.data_dir = QtWidgets.QLineEdit()
        self.port = QtWidgets.QSpinBox(); self.port.setRange(1024, 65535)
        self.python = QtWidgets.QLineEdit()
        f.addRow("Mode", self.mode)
        f.addRow("Node API (connect mode)", self.remote)
        f.addRow("Chain data folder", self.data_dir)
        f.addRow("API port (localhost only)", self.port)
        f.addRow("Python", self.python)
        lay.addWidget(node)

        mm = QtWidgets.QGroupBox("Merged mining with WATTx")
        f = QtWidgets.QFormLayout(mm)
        self.mm_mode = QtWidgets.QComboBox(); self.mm_mode.addItems(["on", "enforce", "off"])
        self.mm_mode.setToolTip("on: merge-mined + self-mined blocks · enforce: only merge-mined (self-mining queues data) · off")
        self.block_s = QtWidgets.QSpinBox(); self.block_s.setRange(5, 3600)
        self.block_s.setToolTip("Network-wide consensus value: every peer must use the same")
        self.secret = QtWidgets.QLineEdit(); self.secret.setEchoMode(QtWidgets.QLineEdit.Password)
        self.vrpc = QtWidgets.QLineEdit(); self.vrpc.setPlaceholderText("http://127.0.0.1:3889 (optional)")
        self.vuser = QtWidgets.QLineEdit(); self.vpass = QtWidgets.QLineEdit(); self.vpass.setEchoMode(QtWidgets.QLineEdit.Password)
        f.addRow("Mode", self.mm_mode)
        f.addRow("Target block time (s)", self.block_s)
        f.addRow("Stratum secret", self.secret)
        f.addRow("WATTx RPC for verification", self.vrpc)
        f.addRow("  user", self.vuser)
        f.addRow("  password", self.vpass)
        lay.addWidget(mm)

        p2p = QtWidgets.QGroupBox("Peer-to-peer sync")
        f = QtWidgets.QFormLayout(p2p)
        self.p2p_on = QtWidgets.QCheckBox("Sync with peers")
        self.p2p_listen = QtWidgets.QLineEdit()
        self.p2p_listen.setToolTip("Serves only /p2p/*. Point a tunnel hostname at this, never at the API port.")
        self.p2p_url = QtWidgets.QLineEdit(); self.p2p_url.setPlaceholderText("https://genesis-p2p.example.com (empty = don't announce)")
        self.p2p_key = QtWidgets.QLineEdit(); self.p2p_key.setEchoMode(QtWidgets.QLineEdit.Password)
        self.p2p_open = QtWidgets.QCheckBox("Learn new peers from the network")
        f.addRow(self.p2p_on)
        f.addRow("P2P listener (host:port)", self.p2p_listen)
        f.addRow("This node's public P2P URL", self.p2p_url)
        f.addRow("Network key (optional)", self.p2p_key)
        f.addRow(self.p2p_open)
        lay.addWidget(p2p)

        wal = QtWidgets.QGroupBox("Wallets (read-only)")
        f = QtWidgets.QFormLayout(wal)
        self.wrpc = QtWidgets.QLineEdit(); self.wuser = QtWidgets.QLineEdit()
        self.wpass = QtWidgets.QLineEdit(); self.wpass.setEchoMode(QtWidgets.QLineEdit.Password)
        self.wwallet = QtWidgets.QLineEdit(); self.wwallet.setPlaceholderText("wallet name (blank = default)")
        self.erpc = QtWidgets.QLineEdit(); self.erpc.setPlaceholderText("https://… JSON-RPC")
        self.esym = QtWidgets.QLineEdit()
        self.eaccts = QtWidgets.QPlainTextEdit(); self.eaccts.setMaximumHeight(90)
        self.eaccts.setPlaceholderText("one per line:  label, 0xADDRESS")
        f.addRow("WATTx wallet RPC", self.wrpc)
        f.addRow("  user", self.wuser)
        f.addRow("  password", self.wpass)
        f.addRow("  wallet", self.wwallet)
        f.addRow("EVM RPC", self.erpc)
        f.addRow("  native symbol", self.esym)
        f.addRow("  accounts", self.eaccts)
        lay.addWidget(wal)

        btns = QtWidgets.QHBoxLayout()
        save = QtWidgets.QPushButton("Save"); save.setObjectName("primary"); save.clicked.connect(self.save)
        revert = QtWidgets.QPushButton("Revert"); revert.clicked.connect(self.load)
        path = QtWidgets.QLabel(f"Saved to {B.CONFIG_PATH} (owner-only)"); path.setObjectName("muted")
        btns.addWidget(save); btns.addWidget(revert); btns.addWidget(path); btns.addStretch(1)
        outer.addLayout(btns)
        self.load()

    def load(self):
        c = self.cfg
        self.mode.setCurrentIndex(0 if c.mode == "local" else 1)
        self.remote.setText(c.remote_url); self.data_dir.setText(c.data_dir); self.port.setValue(c.api_port)
        self.python.setText(c.python)
        self.mm_mode.setCurrentText(c.merge_mining); self.block_s.setValue(c.aux_block_seconds); self.secret.setText(c.aux_secret)
        self.vrpc.setText(c.wattx_verify_rpc_url); self.vuser.setText(c.wattx_verify_rpc_user); self.vpass.setText(c.wattx_verify_rpc_password)
        self.p2p_on.setChecked(c.p2p_enabled); self.p2p_listen.setText(c.p2p_listen); self.p2p_url.setText(c.p2p_url)
        self.p2p_key.setText(c.p2p_key); self.p2p_open.setChecked(c.p2p_open)
        self.wrpc.setText(c.wtx_rpc_url); self.wuser.setText(c.wtx_rpc_user); self.wpass.setText(c.wtx_rpc_password)
        self.wwallet.setText(c.wtx_wallet); self.erpc.setText(c.evm_rpc_url); self.esym.setText(c.evm_symbol)
        self.eaccts.setPlainText("\n".join(f"{a.label}, {a.address}" for a in c.evm_accounts))

    def save(self):
        c = self.cfg
        accts = []
        for line in self.eaccts.toPlainText().splitlines():
            if not line.strip():
                continue
            label, _, addr = line.rpartition(",")
            addr = addr.strip()
            if not (addr.startswith("0x") and len(addr) == 42):
                QtWidgets.QMessageBox.warning(self, "Settings", f"Not an EVM address: {addr}")
                return
            accts.append(B.EvmAccount(label=label.strip(), address=addr))
        c.mode = "local" if self.mode.currentIndex() == 0 else "remote"
        c.remote_url = self.remote.text().strip() or "http://127.0.0.1:8000"
        c.data_dir = self.data_dir.text().strip() or c.data_dir
        c.api_port = self.port.value()
        c.python = self.python.text().strip() or sys.executable
        c.merge_mining = self.mm_mode.currentText(); c.aux_block_seconds = self.block_s.value()
        c.aux_secret = self.secret.text().strip() or c.aux_secret
        c.wattx_verify_rpc_url = self.vrpc.text().strip(); c.wattx_verify_rpc_user = self.vuser.text().strip()
        c.wattx_verify_rpc_password = self.vpass.text()
        c.p2p_enabled = self.p2p_on.isChecked(); c.p2p_listen = self.p2p_listen.text().strip()
        c.p2p_url = self.p2p_url.text().strip(); c.p2p_key = self.p2p_key.text(); c.p2p_open = self.p2p_open.isChecked()
        c.wtx_rpc_url = self.wrpc.text().strip(); c.wtx_rpc_user = self.wuser.text().strip(); c.wtx_rpc_password = self.wpass.text()
        c.wtx_wallet = self.wwallet.text().strip(); c.evm_rpc_url = self.erpc.text().strip()
        c.evm_symbol = self.esym.text().strip() or "ETH"; c.evm_accounts = accts
        c.save()
        self.saved.emit()


# ── main window ──────────────────────────────────────────────────────────────

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, cfg: B.Config):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle("GH0ST_B0Y Node Manager")
        self.resize(1180, 760)
        self.bridge = LogBridge()
        self.node = B.NodeProcess(on_line=self.bridge.line.emit)

        central = QtWidgets.QWidget(); self.setCentralWidget(central)
        lay = QtWidgets.QVBoxLayout(central)
        bar = QtWidgets.QHBoxLayout()
        self.status = QtWidgets.QLabel("●"); self.status.setTextFormat(Qt.RichText)
        self.start_btn = QtWidgets.QPushButton("Start node"); self.start_btn.setObjectName("primary")
        self.stop_btn = QtWidgets.QPushButton("Stop node"); self.stop_btn.setObjectName("danger")
        self.restart_btn = QtWidgets.QPushButton("Restart")
        self.start_btn.clicked.connect(self.start_node)
        self.stop_btn.clicked.connect(self.stop_node)
        self.restart_btn.clicked.connect(self.restart_node)
        bar.addWidget(self.status, 1)
        for b in (self.start_btn, self.stop_btn, self.restart_btn):
            bar.addWidget(b)
        lay.addLayout(bar)

        self.tabs = QtWidgets.QTabWidget()
        self.overview = OverviewTab()
        self.peers = PeersTab(cfg); self.peers.changed.connect(self.peers_changed)
        self.blocks = BlocksTab(lambda: B.NodeApi(self.cfg.api_url))
        self.mm = MergeMiningTab(cfg)
        self.wallets = WalletsTab(cfg)
        self.settings = SettingsTab(cfg); self.settings.saved.connect(self.settings_saved)
        self.log = QtWidgets.QPlainTextEdit(); self.log.setReadOnly(True); self.log.setFont(QtGui.QFont("monospace", 9))
        self.log.setMaximumBlockCount(5000)
        for w, name in ((self.overview, "Overview"), (self.peers, "Peers"), (self.blocks, "Blocks"),
                        (self.mm, "Merge mining"), (self.wallets, "Wallets"), (self.settings, "Settings"), (self.log, "Node log")):
            self.tabs.addTab(w, name)
        lay.addWidget(self.tabs)
        self.bridge.line.connect(self.log.appendPlainText)

        self.last_snap: Dict[str, Any] = {}
        self.poller = Poller(lambda: self.cfg.api_url)
        self.poller.snapshot.connect(self.on_snapshot)
        self.poller.start()
        self.blocks_loaded = False
        self.wallet_timer = QtCore.QTimer(self); self.wallet_timer.timeout.connect(self.wallets.refresh)
        self.wallet_timer.start(int(WALLET_POLL_S * 1000))
        QtCore.QTimer.singleShot(500, self.wallets.refresh)
        self.update_buttons()

    # node control
    def start_node(self):
        try:
            self.node.start(self.cfg)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Start node", str(e))
        self.update_buttons()
        self.poller.poke()

    def stop_node(self):
        self.status.setText("<span style='color:#e0b000'>● stopping…</span>")
        QtWidgets.QApplication.processEvents()
        self.node.stop()
        self.update_buttons()
        self.poller.poke()

    def restart_node(self):
        if self.node.running:
            self.node.stop()
        self.start_node()

    def peers_changed(self):
        self.cfg.save()
        self.settings.load()
        self.peers.update_snapshot(self.last_snap)
        if self.node.running and QtWidgets.QMessageBox.question(
                self, "Peers changed", "Restart the node now so the peer change takes effect?") == QtWidgets.QMessageBox.Yes:
            self.restart_node()

    def settings_saved(self):
        self.mm.refresh_conf()
        self.update_buttons()
        self.poller.poke()
        self.wallets.refresh()
        if self.node.running and QtWidgets.QMessageBox.question(
                self, "Settings saved", "Restart the node to apply the new settings?") == QtWidgets.QMessageBox.Yes:
            self.restart_node()

    def update_buttons(self):
        local = self.cfg.mode == "local"
        running = self.node.running
        self.start_btn.setVisible(local); self.stop_btn.setVisible(local); self.restart_btn.setVisible(local)
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        self.restart_btn.setEnabled(running)

    def on_snapshot(self, snap: Dict[str, Any]):
        self.last_snap = snap
        self.update_buttons()
        where = self.cfg.api_url
        if snap.get("ok"):
            who = "this computer" if self.node.running else ("remote node" if self.cfg.mode == "remote" else "already-running node")
            up = f" · up {int(time.time() - self.node.started_at)}s" if self.node.running and self.node.started_at else ""
            self.status.setText(f"<span style='color:#3ddc84'>● online</span> &nbsp;{who} · {where}{up}")
            if not self.blocks_loaded:
                self.blocks_loaded = True
                self.blocks.load()
        elif self.node.running:
            self.status.setText(f"<span style='color:#e0b000'>● starting…</span> &nbsp;{where}")
        else:
            err = snap.get("errors", {}).get("explorer", "")
            self.status.setText(f"<span style='color:#ff4d6d'>● offline</span> &nbsp;{where} <span style='color:#8888a6'>{err}</span>")
            self.blocks_loaded = False
        self.overview.update_snapshot(snap)
        self.peers.update_snapshot(snap)
        self.mm.update_snapshot(snap)

    def closeEvent(self, ev):
        if self.node.running:
            r = QtWidgets.QMessageBox.question(
                self, "Quit", "Stop the node before quitting?\n\nYes stops it. No leaves it running in the background.",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
            if r == QtWidgets.QMessageBox.Cancel:
                ev.ignore()
                return
            if r == QtWidgets.QMessageBox.Yes:
                self.node.stop()
        self.poller.stop()
        ev.accept()


def apply_palette(app) -> None:
    """Text colors via the palette, not the stylesheet: a stylesheet color would also paint placeholders."""
    pal = app.palette()
    for role in ("WindowText", "Text", "ButtonText"):
        pal.setColor(getattr(QtGui.QPalette, role), QtGui.QColor("#d8d8e6"))
    if hasattr(QtGui.QPalette, "PlaceholderText"):
        pal.setColor(QtGui.QPalette.PlaceholderText, QtGui.QColor("#5c5c78"))
    app.setPalette(pal)


def main() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("GH0ST_B0Y Node Manager")
    app.setStyleSheet(STYLE)
    apply_palette(app)
    cfg = B.Config.load()
    cfg.save()                       # persists the generated stratum secret on first run
    win = MainWindow(cfg)
    win.show()
    return exec_app(app)


if __name__ == "__main__":
    sys.exit(main())
