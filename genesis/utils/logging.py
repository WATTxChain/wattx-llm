"""
Chain Call Logging Utility

Tracks and libraries call data across the 7 Genesis blockchains:
- CPU:     The Mind (processing, coordination)
- GPU:     The Parallel (parallel compute, inference)
- MEMORY:  The Living (hot data, cache)
- STORAGE: The Persistent (persistent data, archives)
- NETWORK: The Connected (communication, P2P)
- INPUT:   The Inward (data ingestion)
- OUTPUT:  The Multiplier (results delivery)

This utility creates libraries of call data for analysis, auditing, and optimization.
"""

import hashlib
import json
import logging
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from contextlib import contextmanager
import threading

logger = logging.getLogger(__name__)


class ChainType(Enum):
    """The 7 chain types corresponding to 7 hardware components"""
    CPU = "cpu"
    GPU = "gpu"
    MEMORY = "memory"
    STORAGE = "storage"
    NETWORK = "network"
    INPUT = "input"
    OUTPUT = "output"


class CallType(Enum):
    """Types of calls that can be made to a chain"""
    # CPU Chain calls
    COMPUTE = auto()
    HASH = auto()
    VERIFY = auto()
    COORDINATE = auto()

    # GPU Chain calls
    INFERENCE = auto()
    TRAIN = auto()
    PARALLEL_HASH = auto()
    EMBEDDING = auto()

    # Memory Chain calls
    CACHE = auto()
    EVICT = auto()
    PROMOTE = auto()
    DEMOTE = auto()

    # Storage Chain calls
    STORE = auto()
    RETRIEVE = auto()
    REPLICATE = auto()
    ARCHIVE = auto()

    # Network Chain calls
    TRANSFER = auto()
    ROUTE = auto()
    RELAY = auto()
    BROADCAST = auto()

    # Input Chain calls
    INGEST = auto()
    VALIDATE = auto()
    TRANSFORM = auto()
    SUBSCRIBE = auto()

    # Output Chain calls
    DELIVER = auto()
    EXPORT = auto()
    STREAM = auto()
    PUBLISH = auto()

    # Cross-chain calls
    CROSS_CHAIN = auto()
    GENESIS = auto()
    FORK = auto()


# Mapping of call types to their respective chains
CALL_TYPE_TO_CHAIN: Dict[CallType, ChainType] = {
    # CPU
    CallType.COMPUTE: ChainType.CPU,
    CallType.HASH: ChainType.CPU,
    CallType.VERIFY: ChainType.CPU,
    CallType.COORDINATE: ChainType.CPU,
    # GPU
    CallType.INFERENCE: ChainType.GPU,
    CallType.TRAIN: ChainType.GPU,
    CallType.PARALLEL_HASH: ChainType.GPU,
    CallType.EMBEDDING: ChainType.GPU,
    # Memory
    CallType.CACHE: ChainType.MEMORY,
    CallType.EVICT: ChainType.MEMORY,
    CallType.PROMOTE: ChainType.MEMORY,
    CallType.DEMOTE: ChainType.MEMORY,
    # Storage
    CallType.STORE: ChainType.STORAGE,
    CallType.RETRIEVE: ChainType.STORAGE,
    CallType.REPLICATE: ChainType.STORAGE,
    CallType.ARCHIVE: ChainType.STORAGE,
    # Network
    CallType.TRANSFER: ChainType.NETWORK,
    CallType.ROUTE: ChainType.NETWORK,
    CallType.RELAY: ChainType.NETWORK,
    CallType.BROADCAST: ChainType.NETWORK,
    # Input
    CallType.INGEST: ChainType.INPUT,
    CallType.VALIDATE: ChainType.INPUT,
    CallType.TRANSFORM: ChainType.INPUT,
    CallType.SUBSCRIBE: ChainType.INPUT,
    # Output
    CallType.DELIVER: ChainType.OUTPUT,
    CallType.EXPORT: ChainType.OUTPUT,
    CallType.STREAM: ChainType.OUTPUT,
    CallType.PUBLISH: ChainType.OUTPUT,
}


@dataclass
class ChainCallData:
    """Data structure for a single chain call"""
    call_id: str
    chain_type: ChainType
    call_type: CallType
    timestamp: str
    caller_id: str
    payload: Dict[str, Any]
    result: Optional[Dict[str, Any]] = None
    success: bool = True
    duration_ms: float = 0.0
    error_message: Optional[str] = None
    block_index: Optional[int] = None
    block_hash: Optional[str] = None
    parent_call_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.call_id:
            self.call_id = self._generate_call_id()

    def _generate_call_id(self) -> str:
        """Generate a unique call ID"""
        content = f"{self.chain_type.value}:{self.call_type.name}:{self.timestamp}:{self.caller_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    @property
    def payload_hash(self) -> str:
        """Hash of the payload for verification"""
        return hashlib.sha256(
            json.dumps(self.payload, sort_keys=True).encode()
        ).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "call_id": self.call_id,
            "chain_type": self.chain_type.value,
            "call_type": self.call_type.name,
            "timestamp": self.timestamp,
            "caller_id": self.caller_id,
            "payload": self.payload,
            "payload_hash": self.payload_hash,
            "result": self.result,
            "success": self.success,
            "duration_ms": self.duration_ms,
            "error_message": self.error_message,
            "block_index": self.block_index,
            "block_hash": self.block_hash,
            "parent_call_id": self.parent_call_id,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChainCallData":
        return cls(
            call_id=data["call_id"],
            chain_type=ChainType(data["chain_type"]),
            call_type=CallType[data["call_type"]],
            timestamp=data["timestamp"],
            caller_id=data["caller_id"],
            payload=data["payload"],
            result=data.get("result"),
            success=data.get("success", True),
            duration_ms=data.get("duration_ms", 0.0),
            error_message=data.get("error_message"),
            block_index=data.get("block_index"),
            block_hash=data.get("block_hash"),
            parent_call_id=data.get("parent_call_id"),
            metadata=data.get("metadata", {}),
        )


class CallLibrary:
    """
    SQLite-backed library of chain call data.

    Stores and indexes call data across all 7 chains for:
    - Historical analysis
    - Auditing and compliance
    - Performance optimization
    - Pattern detection
    """

    def __init__(self, genesis_home: Optional[str] = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.db_path = self.genesis_home / "call_library" / "calls.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._lock = threading.Lock()
        logger.info(f"CallLibrary initialized at {self.db_path}")

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize the call library database"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Main calls table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calls (
                call_id TEXT PRIMARY KEY,
                chain_type TEXT NOT NULL,
                call_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                caller_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                result TEXT,
                success INTEGER DEFAULT 1,
                duration_ms REAL DEFAULT 0,
                error_message TEXT,
                block_index INTEGER,
                block_hash TEXT,
                parent_call_id TEXT,
                metadata TEXT DEFAULT '{}'
            )
        """)

        # Indexes for efficient querying
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_chain ON calls(chain_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_type ON calls(call_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_timestamp ON calls(timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_caller ON calls(caller_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_success ON calls(success)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_block ON calls(block_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_calls_parent ON calls(parent_call_id)")

        # Aggregation table for chain statistics
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chain_stats (
                chain_type TEXT PRIMARY KEY,
                total_calls INTEGER DEFAULT 0,
                successful_calls INTEGER DEFAULT 0,
                failed_calls INTEGER DEFAULT 0,
                total_duration_ms REAL DEFAULT 0,
                last_call_timestamp TEXT,
                last_updated TEXT
            )
        """)

        # Initialize stats for all chains
        for chain in ChainType:
            cursor.execute("""
                INSERT OR IGNORE INTO chain_stats (chain_type, last_updated)
                VALUES (?, ?)
            """, (chain.value, datetime.utcnow().isoformat() + "Z"))

        # Call patterns table for pattern detection
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS call_patterns (
                pattern_id TEXT PRIMARY KEY,
                pattern_name TEXT NOT NULL,
                chain_type TEXT NOT NULL,
                call_sequence TEXT NOT NULL,
                frequency INTEGER DEFAULT 1,
                avg_duration_ms REAL DEFAULT 0,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL
            )
        """)

        conn.commit()
        conn.close()

    def record_call(self, call_data: ChainCallData) -> str:
        """Record a call to the library"""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.cursor()

            cursor.execute("""
                INSERT OR REPLACE INTO calls
                (call_id, chain_type, call_type, timestamp, caller_id, payload,
                 payload_hash, result, success, duration_ms, error_message,
                 block_index, block_hash, parent_call_id, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                call_data.call_id,
                call_data.chain_type.value,
                call_data.call_type.name,
                call_data.timestamp,
                call_data.caller_id,
                json.dumps(call_data.payload),
                call_data.payload_hash,
                json.dumps(call_data.result) if call_data.result else None,
                1 if call_data.success else 0,
                call_data.duration_ms,
                call_data.error_message,
                call_data.block_index,
                call_data.block_hash,
                call_data.parent_call_id,
                json.dumps(call_data.metadata),
            ))

            # Update chain stats
            cursor.execute("""
                UPDATE chain_stats SET
                    total_calls = total_calls + 1,
                    successful_calls = successful_calls + ?,
                    failed_calls = failed_calls + ?,
                    total_duration_ms = total_duration_ms + ?,
                    last_call_timestamp = ?,
                    last_updated = ?
                WHERE chain_type = ?
            """, (
                1 if call_data.success else 0,
                0 if call_data.success else 1,
                call_data.duration_ms,
                call_data.timestamp,
                datetime.utcnow().isoformat() + "Z",
                call_data.chain_type.value,
            ))

            conn.commit()
            conn.close()

            logger.debug(f"Recorded call {call_data.call_id} on {call_data.chain_type.value}")
            return call_data.call_id

    def get_call(self, call_id: str) -> Optional[ChainCallData]:
        """Get a call by ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM calls WHERE call_id = ?", (call_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return self._row_to_call_data(row)
        return None

    def get_calls_by_chain(
        self,
        chain_type: ChainType,
        limit: int = 100,
        offset: int = 0,
        success_only: bool = False,
    ) -> List[ChainCallData]:
        """Get calls for a specific chain"""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM calls WHERE chain_type = ?"
        params: List[Any] = [chain_type.value]

        if success_only:
            query += " AND success = 1"

        query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_call_data(row) for row in rows]

    def get_calls_by_type(
        self,
        call_type: CallType,
        limit: int = 100,
    ) -> List[ChainCallData]:
        """Get calls by call type"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM calls WHERE call_type = ?
            ORDER BY timestamp DESC LIMIT ?
        """, (call_type.name, limit))
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_call_data(row) for row in rows]

    def get_calls_by_caller(
        self,
        caller_id: str,
        limit: int = 100,
    ) -> List[ChainCallData]:
        """Get calls by caller ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM calls WHERE caller_id = ?
            ORDER BY timestamp DESC LIMIT ?
        """, (caller_id, limit))
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_call_data(row) for row in rows]

    def get_calls_in_timerange(
        self,
        start_time: str,
        end_time: str,
        chain_type: Optional[ChainType] = None,
    ) -> List[ChainCallData]:
        """Get calls within a time range"""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM calls WHERE timestamp >= ? AND timestamp <= ?"
        params: List[Any] = [start_time, end_time]

        if chain_type:
            query += " AND chain_type = ?"
            params.append(chain_type.value)

        query += " ORDER BY timestamp DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_call_data(row) for row in rows]

    def get_chain_stats(self, chain_type: Optional[ChainType] = None) -> Dict[str, Any]:
        """Get statistics for chains"""
        conn = self._get_connection()
        cursor = conn.cursor()

        if chain_type:
            cursor.execute("SELECT * FROM chain_stats WHERE chain_type = ?", (chain_type.value,))
            row = cursor.fetchone()
            conn.close()

            if row:
                return dict(row)
            return {}

        cursor.execute("SELECT * FROM chain_stats")
        rows = cursor.fetchall()
        conn.close()

        return {row["chain_type"]: dict(row) for row in rows}

    def get_failed_calls(
        self,
        chain_type: Optional[ChainType] = None,
        limit: int = 100,
    ) -> List[ChainCallData]:
        """Get failed calls for debugging"""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM calls WHERE success = 0"
        params: List[Any] = []

        if chain_type:
            query += " AND chain_type = ?"
            params.append(chain_type.value)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_call_data(row) for row in rows]

    def get_call_tree(self, call_id: str) -> List[ChainCallData]:
        """Get a call and all its child calls"""
        result = []
        call = self.get_call(call_id)
        if call:
            result.append(call)
            result.extend(self._get_child_calls(call_id))
        return result

    def _get_child_calls(self, parent_id: str) -> List[ChainCallData]:
        """Recursively get child calls"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM calls WHERE parent_call_id = ?", (parent_id,))
        rows = cursor.fetchall()
        conn.close()

        result = []
        for row in rows:
            call = self._row_to_call_data(row)
            result.append(call)
            result.extend(self._get_child_calls(call.call_id))
        return result

    def get_total_calls(self) -> int:
        """Get total number of calls across all chains"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(total_calls) as total FROM chain_stats")
        result = cursor.fetchone()
        conn.close()
        return result["total"] or 0

    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of the call library"""
        stats = self.get_chain_stats()

        total_calls = sum(s.get("total_calls", 0) for s in stats.values())
        total_success = sum(s.get("successful_calls", 0) for s in stats.values())
        total_duration = sum(s.get("total_duration_ms", 0) for s in stats.values())

        return {
            "total_calls": total_calls,
            "total_successful": total_success,
            "total_failed": total_calls - total_success,
            "success_rate": total_success / total_calls if total_calls > 0 else 0,
            "total_duration_ms": total_duration,
            "avg_duration_ms": total_duration / total_calls if total_calls > 0 else 0,
            "chains": stats,
        }

    def _row_to_call_data(self, row: sqlite3.Row) -> ChainCallData:
        """Convert a database row to ChainCallData"""
        return ChainCallData(
            call_id=row["call_id"],
            chain_type=ChainType(row["chain_type"]),
            call_type=CallType[row["call_type"]],
            timestamp=row["timestamp"],
            caller_id=row["caller_id"],
            payload=json.loads(row["payload"]),
            result=json.loads(row["result"]) if row["result"] else None,
            success=bool(row["success"]),
            duration_ms=row["duration_ms"],
            error_message=row["error_message"],
            block_index=row["block_index"],
            block_hash=row["block_hash"],
            parent_call_id=row["parent_call_id"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )


class ChainCallLogger:
    """
    High-level logging interface for chain calls.

    Provides:
    - Automatic timing and duration tracking
    - Context manager for call scope
    - Integration with Python logging
    - Automatic chain type detection from call type
    """

    def __init__(
        self,
        genesis_home: Optional[str] = None,
        caller_id: Optional[str] = None,
        auto_log_to_file: bool = True,
    ):
        self.library = CallLibrary(genesis_home)
        self.caller_id = caller_id or self._generate_caller_id()
        self.auto_log = auto_log_to_file
        self._current_call: Optional[ChainCallData] = None
        self._call_stack: List[str] = []

        if self.auto_log:
            self._setup_file_logging()

        logger.info(f"ChainCallLogger initialized for caller: {self.caller_id}")

    def _generate_caller_id(self) -> str:
        """Generate a unique caller ID"""
        return hashlib.sha256(
            f"{os.getpid()}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:12]

    def _setup_file_logging(self):
        """Set up file-based logging"""
        log_dir = self.library.genesis_home / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        log_file = log_dir / f"chain_calls_{datetime.utcnow().strftime('%Y%m%d')}.log"

        handler = logging.FileHandler(log_file)
        handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    def log_call(
        self,
        call_type: CallType,
        payload: Dict[str, Any],
        chain_type: Optional[ChainType] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ChainCallData:
        """Log a chain call manually"""
        # Auto-detect chain type if not provided
        if chain_type is None:
            chain_type = CALL_TYPE_TO_CHAIN.get(call_type, ChainType.CPU)

        call_data = ChainCallData(
            call_id="",  # Will be auto-generated
            chain_type=chain_type,
            call_type=call_type,
            timestamp=datetime.utcnow().isoformat() + "Z",
            caller_id=self.caller_id,
            payload=payload,
            parent_call_id=self._call_stack[-1] if self._call_stack else None,
            metadata=metadata or {},
        )

        self.library.record_call(call_data)
        logger.info(f"[{chain_type.value}] {call_type.name}: {call_data.call_id}")

        return call_data

    def log_result(
        self,
        call_id: str,
        result: Dict[str, Any],
        success: bool = True,
        duration_ms: float = 0.0,
        error_message: Optional[str] = None,
        block_index: Optional[int] = None,
        block_hash: Optional[str] = None,
    ):
        """Update a call with its result"""
        call_data = self.library.get_call(call_id)
        if call_data:
            call_data.result = result
            call_data.success = success
            call_data.duration_ms = duration_ms
            call_data.error_message = error_message
            call_data.block_index = block_index
            call_data.block_hash = block_hash
            self.library.record_call(call_data)

            status = "SUCCESS" if success else "FAILED"
            logger.info(f"[{call_data.chain_type.value}] {call_id} {status} ({duration_ms:.2f}ms)")

    @contextmanager
    def call_context(
        self,
        call_type: CallType,
        payload: Dict[str, Any],
        chain_type: Optional[ChainType] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        Context manager for tracking a chain call.

        Usage:
            with logger.call_context(CallType.COMPUTE, {"task": "hash"}) as call:
                result = do_computation()
                call.result = {"hash": result}
        """
        call_data = self.log_call(call_type, payload, chain_type, metadata)
        self._call_stack.append(call_data.call_id)

        start_time = datetime.utcnow()

        try:
            yield call_data
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            self.log_result(
                call_data.call_id,
                result=call_data.result or {},
                success=True,
                duration_ms=duration,
                block_index=call_data.block_index,
                block_hash=call_data.block_hash,
            )
        except Exception as e:
            duration = (datetime.utcnow() - start_time).total_seconds() * 1000
            self.log_result(
                call_data.call_id,
                result={},
                success=False,
                duration_ms=duration,
                error_message=str(e),
            )
            raise
        finally:
            self._call_stack.pop()

    def get_my_calls(self, limit: int = 100) -> List[ChainCallData]:
        """Get calls made by this logger instance"""
        return self.library.get_calls_by_caller(self.caller_id, limit)

    def get_chain_calls(self, chain_type: ChainType, limit: int = 100) -> List[ChainCallData]:
        """Get calls for a specific chain"""
        return self.library.get_calls_by_chain(chain_type, limit)

    def get_stats(self) -> Dict[str, Any]:
        """Get call statistics"""
        return self.library.get_summary()

    def get_chain_health(self) -> Dict[str, Dict[str, Any]]:
        """Get health status for all 7 chains"""
        stats = self.library.get_chain_stats()

        health = {}
        for chain_type in ChainType:
            chain_stats = stats.get(chain_type.value, {})
            total = chain_stats.get("total_calls", 0)
            success = chain_stats.get("successful_calls", 0)

            health[chain_type.value] = {
                "total_calls": total,
                "success_rate": success / total if total > 0 else 1.0,
                "avg_duration_ms": (
                    chain_stats.get("total_duration_ms", 0) / total
                    if total > 0 else 0
                ),
                "last_call": chain_stats.get("last_call_timestamp"),
                "status": "healthy" if (success / total if total > 0 else 1.0) > 0.95 else "degraded",
            }

        return health


# Convenience function for quick logging
_default_logger: Optional[ChainCallLogger] = None


def get_chain_logger(genesis_home: Optional[str] = None) -> ChainCallLogger:
    """Get or create the default chain logger"""
    global _default_logger
    if _default_logger is None:
        _default_logger = ChainCallLogger(genesis_home)
    return _default_logger


def log_chain_call(
    call_type: CallType,
    payload: Dict[str, Any],
    chain_type: Optional[ChainType] = None,
) -> ChainCallData:
    """Quick logging function for chain calls"""
    return get_chain_logger().log_call(call_type, payload, chain_type)
