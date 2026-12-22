"""
Oracle-signed records on the genesis chains.

The GH0ST_B0Y oracle writes host-network records (hosts coming online, finished jobs,
hourly payouts). Before this, anything that could reach a node's API, or any P2P peer,
could write a record that looked like the oracle's. Now the oracle signs each record
with an Ed25519 key, and nodes reject oracle-type records that aren't signed by it.

Signed record = block payload:
    { "source": "ghostboy-oracle", ...fields...,
      "sig": { "alg": "ed25519", "key": <key id>, "body": <JSON string>, "signature": <base64> } }
where body = JSON of {"chain", "action", "ts", "payload": {source + fields}}. The
signature covers body's exact bytes, and body must match the block: same chain, same
action, same fields. So a signed record can't be replayed onto another chain or as
another action, and its fields can't be edited. The genesis API adds api_timestamp and
x25x_version to payloads; those two keys are ignored.

Environment:
    GENESIS_ORACLE_PUBKEY     base64 raw 32-byte Ed25519 public key(s), comma-separated
    GENESIS_ORACLE_SIG_SINCE  ISO time; oracle-type blocks older than this are accepted
                              unsigned (records written before signing existed)
    GENESIS_ORACLE_MAX_AGE_S  freshness window for records submitted to /mine (default 600)
"""
import base64
import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

ORACLE_SOURCE = "ghostboy-oracle"
ORACLE_ACTIONS = {"host_online", "job_input", "job_output", "job_compute", "epoch_payout"}
ADDED_BY_NODE = {"api_timestamp", "x25x_version"}


def _keys():
    raw = os.environ.get("GENESIS_ORACLE_PUBKEY", "").strip()
    if not raw:
        return {}
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    out = {}
    for k in raw.split(","):
        k = k.strip()
        if not k:
            continue
        b = base64.b64decode(k)
        out[key_id(b)] = Ed25519PublicKey.from_public_bytes(b)
    return out


def key_id(pub: bytes) -> str:
    return hashlib.sha256(pub).hexdigest()[:16]


_KEYS = None


def keys():
    global _KEYS
    if _KEYS is None:
        _KEYS = _keys()
    return _KEYS


def enabled() -> bool:
    return bool(keys())


def _since() -> Optional[datetime]:
    s = os.environ.get("GENESIS_ORACLE_SIG_SINCE", "").strip()
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_oracle_record(action: str, payload: Any) -> bool:
    return action in ORACLE_ACTIONS or (isinstance(payload, dict) and payload.get("source") == ORACLE_SOURCE)


def verify(chain: str, action: str, payload: Dict[str, Any], *, check_age: bool = False) -> Tuple[bool, str]:
    """Check one oracle record's signature. Returns (ok, reason)."""
    sig = payload.get("sig") if isinstance(payload, dict) else None
    if not isinstance(sig, dict):
        return False, "oracle record is not signed"
    if sig.get("alg") != "ed25519":
        return False, "unsupported signature algorithm"
    key = keys().get(str(sig.get("key", "")))
    if key is None:
        return False, "signed with an unknown key"
    body = sig.get("body")
    if not isinstance(body, str):
        return False, "signature has no body"
    try:
        key.verify(base64.b64decode(str(sig.get("signature", ""))), body.encode("utf-8"))
    except Exception:
        return False, "bad signature"
    try:
        signed = json.loads(body)
    except ValueError:
        return False, "signature body is not JSON"
    if signed.get("chain") != chain:
        return False, "signed for another chain"
    if signed.get("action") != action:
        return False, "signed as another action"
    fields = {k: v for k, v in payload.items() if k != "sig" and k not in ADDED_BY_NODE}
    if signed.get("payload") != fields:
        return False, "record does not match what was signed"
    if check_age:
        try:
            ts = datetime.fromisoformat(str(signed.get("ts", "")).replace("Z", "+00:00"))
        except ValueError:
            return False, "signature has no valid timestamp"
        max_age = float(os.environ.get("GENESIS_ORACLE_MAX_AGE_S", "600"))
        if abs((datetime.now(timezone.utc) - ts).total_seconds()) > max_age:
            return False, "signed record is stale"
    return True, "ok"


def check_block(chain: str, action: str, payload: Any, block_timestamp: str) -> Tuple[bool, str]:
    """For P2P: oracle-type blocks must be signed, unless older than GENESIS_ORACLE_SIG_SINCE."""
    if not enabled() or not is_oracle_record(action, payload):
        return True, "ok"
    since = _since()
    if since is not None:
        try:
            ts = datetime.fromisoformat(block_timestamp.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < since:
                return True, "before signing began"
        except ValueError:
            pass
    if not isinstance(payload, dict):
        return False, "oracle record payload is not an object"
    return verify(chain, action, payload)
