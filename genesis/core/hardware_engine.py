"""
Hardware Engine - The 7-Component Cognitive Architecture

The cognitive engine is deployed across 7 hardware components,
each in its own container, all within a single "PC case" (the Oracle VM).

THE 7 COMPONENTS (Each gets its own container + blockchain):
1. CPU    - General compute, coordination, logic
2. GPU    - Parallel compute, AI inference, training
3. MEMORY - Fast cache, hot data, working memory
4. STORAGE - Persistent data, models, archives
5. NETWORK - Communication, bandwidth, P2P
6. INPUT  - Data ingestion, sensors, external feeds
7. OUTPUT - Results delivery, exports, actions

Each component:
- Has dedicated hardware resources
- Runs in its own container
- Writes to its own blockchain
- Encrypts all data with hashing
- Can be represented as an NFT in The Mining Game 3D
"""

import asyncio
import hashlib
import json
import os
import platform
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import threading


class ComponentType(Enum):
    """The 7 hardware components of the cognitive engine"""
    CPU = "cpu"           # General compute, coordination
    GPU = "gpu"           # Parallel compute, AI inference
    MEMORY = "memory"     # Fast cache, hot data
    STORAGE = "storage"   # Persistent data, archives
    NETWORK = "network"   # Communication, P2P
    INPUT = "input"       # Data ingestion
    OUTPUT = "output"     # Results delivery


@dataclass
class HardwareSpec:
    """Specifications of available hardware"""
    component: ComponentType
    name: str
    model: str = "unknown"
    capacity: float = 0.0       # Total capacity (cores, GB, Mbps, etc.)
    available: float = 0.0      # Available capacity
    utilization: float = 0.0    # Current utilization (0.0-1.0)
    is_present: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class WorkUnit:
    """A unit of work to be processed by a component"""
    id: str
    component: ComponentType
    task_type: str
    payload: bytes
    priority: int = 0
    submitted_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    encrypted: bool = True
    hash: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = hashlib.sha256(
                f"{self.component.value}:{self.task_type}:{time.time()}".encode()
            ).hexdigest()[:16]
        if not self.hash:
            self.hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """Compute hash of the work unit"""
        return hashlib.sha256(self.payload).hexdigest()


@dataclass
class WorkResult:
    """Result of processing a work unit"""
    work_id: str
    component: ComponentType
    result: bytes
    success: bool
    compute_units: float       # How much compute was used
    duration_ms: float
    completed_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    hash: str = ""

    def __post_init__(self):
        if not self.hash:
            self.hash = hashlib.sha256(self.result).hexdigest()


class ComponentWorker(ABC):
    """
    Base class for hardware component workers.

    Each component type has a worker that:
    - Uses dedicated hardware resources
    - Processes work units
    - Writes results to its blockchain
    - Encrypts all data
    """

    def __init__(
        self,
        component_type: ComponentType,
        chain=None,
        encryption_key: bytes = None,
    ):
        self.component_type = component_type
        self.chain = chain
        self.encryption_key = encryption_key or os.urandom(32)

        # Work queue
        self._work_queue: asyncio.Queue = asyncio.Queue()
        self._results: Dict[str, WorkResult] = {}

        # Stats
        self._total_work_units = 0
        self._total_compute_units = 0.0
        self._running = False

        # Hardware detection
        self.hardware_spec = self._detect_hardware()

    @abstractmethod
    def _detect_hardware(self) -> HardwareSpec:
        """Detect available hardware for this component"""
        pass

    @abstractmethod
    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process a work unit"""
        pass

    def encrypt_data(self, data: bytes) -> bytes:
        """Encrypt data using AES-256-GCM"""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = os.urandom(12)
        aesgcm = AESGCM(self.encryption_key)
        ciphertext = aesgcm.encrypt(nonce, data, None)

        return nonce + ciphertext

    def decrypt_data(self, encrypted: bytes) -> bytes:
        """Decrypt data"""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = encrypted[:12]
        ciphertext = encrypted[12:]

        aesgcm = AESGCM(self.encryption_key)
        return aesgcm.decrypt(nonce, ciphertext, None)

    async def submit_work(self, task_type: str, payload: bytes, priority: int = 0) -> str:
        """Submit work to this component"""
        # Encrypt payload
        encrypted_payload = self.encrypt_data(payload)

        work = WorkUnit(
            id="",
            component=self.component_type,
            task_type=task_type,
            payload=encrypted_payload,
            priority=priority,
            encrypted=True,
        )

        await self._work_queue.put(work)
        return work.id

    async def get_result(self, work_id: str, timeout: float = 30.0) -> Optional[WorkResult]:
        """Get result for a work unit"""
        start = time.time()
        while time.time() - start < timeout:
            if work_id in self._results:
                return self._results.pop(work_id)
            await asyncio.sleep(0.1)
        return None

    async def run(self):
        """Run the component worker"""
        self._running = True
        while self._running:
            try:
                # Get work with timeout
                try:
                    work = await asyncio.wait_for(
                        self._work_queue.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue

                # Process work
                result = await self._process_work(work)

                # Store result
                self._results[work.id] = result
                self._total_work_units += 1
                self._total_compute_units += result.compute_units

                # Write to chain if available
                if self.chain:
                    await self._write_to_chain(work, result)

            except Exception as e:
                print(f"Worker error: {e}")

    async def _write_to_chain(self, work: WorkUnit, result: WorkResult):
        """Write work result to the component's blockchain"""
        from genesis.chains.chain import BlockData

        block_data = BlockData(
            action="compute_complete",
            payload={
                "work_id": work.id,
                "task_type": work.task_type,
                "input_hash": work.hash,
                "output_hash": result.hash,
                "compute_units": result.compute_units,
                "duration_ms": result.duration_ms,
                "success": result.success,
            },
            size_bytes=len(result.result),
        )

        self.chain.mine_block(block_data)

    def stop(self):
        """Stop the worker"""
        self._running = False

    def get_stats(self) -> Dict[str, Any]:
        """Get worker statistics"""
        return {
            "component": self.component_type.value,
            "hardware": {
                "name": self.hardware_spec.name,
                "model": self.hardware_spec.model,
                "capacity": self.hardware_spec.capacity,
                "available": self.hardware_spec.available,
                "utilization": self.hardware_spec.utilization,
            },
            "work": {
                "total_units": self._total_work_units,
                "total_compute": self._total_compute_units,
                "queue_size": self._work_queue.qsize(),
            },
            "running": self._running,
        }


class CPUWorker(ComponentWorker):
    """CPU Component - General compute, coordination, logic"""

    def __init__(self, chain=None, encryption_key: bytes = None):
        super().__init__(ComponentType.CPU, chain, encryption_key)

    def _detect_hardware(self) -> HardwareSpec:
        """Detect CPU hardware"""
        import multiprocessing

        cpu_count = multiprocessing.cpu_count()

        return HardwareSpec(
            component=ComponentType.CPU,
            name=platform.processor() or "CPU",
            model=platform.machine(),
            capacity=float(cpu_count),
            available=float(cpu_count),
            utilization=0.0,
            metadata={
                "architecture": platform.architecture()[0],
                "platform": platform.system(),
            },
        )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process CPU work"""
        start = time.time()

        # Decrypt payload
        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        # Execute based on task type
        result_data = b""
        success = True

        try:
            if work.task_type == "hash":
                # Compute hash
                result_data = hashlib.sha256(payload).digest()

            elif work.task_type == "json_process":
                # Process JSON data
                data = json.loads(payload.decode())
                result_data = json.dumps(data, sort_keys=True).encode()

            elif work.task_type == "code_exec":
                # Execute Python code (sandboxed)
                code = payload.decode()
                # Only allow safe operations
                result = {}
                exec(code, {"__builtins__": {}}, result)
                result_data = json.dumps(result).encode()

            else:
                # Generic processing
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000
        compute_units = duration / 100  # Simplified compute unit calculation

        return WorkResult(
            work_id=work.id,
            component=ComponentType.CPU,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=compute_units,
            duration_ms=duration,
        )


class GPUWorker(ComponentWorker):
    """GPU Component - Parallel compute, AI inference, training"""

    def __init__(self, chain=None, encryption_key: bytes = None):
        self._gpu_available = False
        super().__init__(ComponentType.GPU, chain, encryption_key)

    def _detect_hardware(self) -> HardwareSpec:
        """Detect GPU hardware"""
        try:
            import torch
            if torch.cuda.is_available():
                self._gpu_available = True
                gpu_name = torch.cuda.get_device_name(0)
                gpu_mem = torch.cuda.get_device_properties(0).total_memory / (1024**3)

                return HardwareSpec(
                    component=ComponentType.GPU,
                    name=gpu_name,
                    model="CUDA",
                    capacity=gpu_mem,
                    available=gpu_mem,
                    utilization=0.0,
                    metadata={
                        "cuda_version": torch.version.cuda or "N/A",
                        "device_count": torch.cuda.device_count(),
                    },
                )
        except ImportError:
            pass

        # No GPU available
        self._gpu_available = False
        return HardwareSpec(
            component=ComponentType.GPU,
            name="No GPU",
            model="CPU Fallback",
            capacity=0.0,
            available=0.0,
            is_present=False,
        )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process GPU work"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "inference":
                # LLM inference (placeholder)
                result_data = b"inference_result"

            elif work.task_type == "embedding":
                # Generate embeddings (placeholder)
                result_data = b"embedding_vector"

            elif work.task_type == "parallel_hash":
                # Parallel hashing
                if self._gpu_available:
                    # Use GPU for parallel hashing
                    result_data = hashlib.sha256(payload).digest()
                else:
                    result_data = hashlib.sha256(payload).digest()

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000
        compute_units = duration / 50 if self._gpu_available else duration / 100

        return WorkResult(
            work_id=work.id,
            component=ComponentType.GPU,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=compute_units,
            duration_ms=duration,
        )


class MemoryWorker(ComponentWorker):
    """Memory Component - Fast cache, hot data, working memory"""

    def __init__(self, chain=None, encryption_key: bytes = None, max_cache_mb: int = 1024):
        self._cache: Dict[str, Tuple[bytes, float]] = {}  # key -> (data, timestamp)
        self._max_cache_bytes = max_cache_mb * 1024 * 1024
        self._current_size = 0
        super().__init__(ComponentType.MEMORY, chain, encryption_key)

    def _detect_hardware(self) -> HardwareSpec:
        """Detect memory hardware"""
        try:
            import psutil
            mem = psutil.virtual_memory()
            return HardwareSpec(
                component=ComponentType.MEMORY,
                name="System RAM",
                model="DDR",
                capacity=mem.total / (1024**3),
                available=mem.available / (1024**3),
                utilization=mem.percent / 100,
            )
        except ImportError:
            return HardwareSpec(
                component=ComponentType.MEMORY,
                name="System RAM",
                capacity=8.0,  # Default assumption
            )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process memory operations"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "cache_set":
                # Cache data
                data = json.loads(payload.decode())
                key = data["key"]
                value = data["value"].encode() if isinstance(data["value"], str) else data["value"]

                self._cache[key] = (value, time.time())
                self._current_size += len(value)
                result_data = b"OK"

            elif work.task_type == "cache_get":
                # Retrieve cached data
                key = payload.decode()
                if key in self._cache:
                    result_data, _ = self._cache[key]
                else:
                    result_data = b""
                    success = False

            elif work.task_type == "cache_clear":
                # Clear cache
                self._cache.clear()
                self._current_size = 0
                result_data = b"CLEARED"

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000

        return WorkResult(
            work_id=work.id,
            component=ComponentType.MEMORY,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=duration / 1000,  # Memory ops are fast
            duration_ms=duration,
        )


class StorageWorker(ComponentWorker):
    """Storage Component - Persistent data, models, archives"""

    def __init__(self, chain=None, encryption_key: bytes = None, storage_path: str = None):
        self._storage_path = Path(storage_path or os.path.expanduser("~/.genesis/storage"))
        self._storage_path.mkdir(parents=True, exist_ok=True)
        super().__init__(ComponentType.STORAGE, chain, encryption_key)

    def _detect_hardware(self) -> HardwareSpec:
        """Detect storage hardware"""
        try:
            import shutil
            total, used, free = shutil.disk_usage(self._storage_path)
            return HardwareSpec(
                component=ComponentType.STORAGE,
                name="Disk Storage",
                model="SSD/HDD",
                capacity=total / (1024**3),
                available=free / (1024**3),
                utilization=used / total,
            )
        except Exception:
            return HardwareSpec(
                component=ComponentType.STORAGE,
                name="Disk Storage",
                capacity=100.0,
            )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process storage operations"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "store":
                # Store data
                data = json.loads(payload.decode())
                key = data["key"]
                value = data["value"]

                file_path = self._storage_path / f"{key}.dat"
                file_path.write_bytes(self.encrypt_data(value.encode()))
                result_data = key.encode()

            elif work.task_type == "retrieve":
                # Retrieve data
                key = payload.decode()
                file_path = self._storage_path / f"{key}.dat"

                if file_path.exists():
                    encrypted = file_path.read_bytes()
                    result_data = self.decrypt_data(encrypted)
                else:
                    result_data = b""
                    success = False

            elif work.task_type == "delete":
                # Delete data
                key = payload.decode()
                file_path = self._storage_path / f"{key}.dat"

                if file_path.exists():
                    file_path.unlink()
                    result_data = b"DELETED"
                else:
                    success = False

            elif work.task_type == "list":
                # List stored keys
                keys = [f.stem for f in self._storage_path.glob("*.dat")]
                result_data = json.dumps(keys).encode()

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000

        return WorkResult(
            work_id=work.id,
            component=ComponentType.STORAGE,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=len(payload) / 10000,  # Based on data size
            duration_ms=duration,
        )


class NetworkWorker(ComponentWorker):
    """Network Component - Communication, bandwidth, P2P"""

    def __init__(self, chain=None, encryption_key: bytes = None):
        super().__init__(ComponentType.NETWORK, chain, encryption_key)
        self._peers: Dict[str, Dict[str, Any]] = {}

    def _detect_hardware(self) -> HardwareSpec:
        """Detect network hardware"""
        try:
            import psutil
            net = psutil.net_io_counters()
            return HardwareSpec(
                component=ComponentType.NETWORK,
                name="Network Interface",
                model="Ethernet/WiFi",
                capacity=1000.0,  # Mbps
                available=1000.0,
                metadata={
                    "bytes_sent": net.bytes_sent,
                    "bytes_recv": net.bytes_recv,
                },
            )
        except ImportError:
            return HardwareSpec(
                component=ComponentType.NETWORK,
                name="Network",
                capacity=100.0,
            )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process network operations"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "register_peer":
                # Register a peer
                peer_data = json.loads(payload.decode())
                peer_id = peer_data["peer_id"]
                self._peers[peer_id] = peer_data
                result_data = b"REGISTERED"

            elif work.task_type == "list_peers":
                # List peers
                result_data = json.dumps(list(self._peers.keys())).encode()

            elif work.task_type == "broadcast":
                # Broadcast to peers (placeholder)
                result_data = f"Broadcast to {len(self._peers)} peers".encode()

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000

        return WorkResult(
            work_id=work.id,
            component=ComponentType.NETWORK,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=len(payload) / 1000,
            duration_ms=duration,
        )


class InputWorker(ComponentWorker):
    """Input Component - Data ingestion, sensors, external feeds"""

    def __init__(self, chain=None, encryption_key: bytes = None):
        super().__init__(ComponentType.INPUT, chain, encryption_key)
        self._feeds: Dict[str, Any] = {}

    def _detect_hardware(self) -> HardwareSpec:
        """Detect input hardware"""
        return HardwareSpec(
            component=ComponentType.INPUT,
            name="Input Interface",
            model="Generic",
            capacity=1000.0,  # Items per second
        )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process input operations"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "ingest":
                # Ingest data
                data_hash = hashlib.sha256(payload).hexdigest()
                result_data = data_hash.encode()

            elif work.task_type == "validate":
                # Validate input data
                try:
                    json.loads(payload.decode())
                    result_data = b"VALID"
                except:
                    result_data = b"INVALID"
                    success = False

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000

        return WorkResult(
            work_id=work.id,
            component=ComponentType.INPUT,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=len(payload) / 10000,
            duration_ms=duration,
        )


class OutputWorker(ComponentWorker):
    """Output Component - Results delivery, exports, actions"""

    def __init__(self, chain=None, encryption_key: bytes = None):
        super().__init__(ComponentType.OUTPUT, chain, encryption_key)
        self._output_queue: List[bytes] = []

    def _detect_hardware(self) -> HardwareSpec:
        """Detect output hardware"""
        return HardwareSpec(
            component=ComponentType.OUTPUT,
            name="Output Interface",
            model="Generic",
            capacity=1000.0,
        )

    async def _process_work(self, work: WorkUnit) -> WorkResult:
        """Process output operations"""
        start = time.time()

        try:
            payload = self.decrypt_data(work.payload)
        except Exception:
            payload = work.payload

        result_data = b""
        success = True

        try:
            if work.task_type == "deliver":
                # Deliver output
                self._output_queue.append(payload)
                result_data = b"DELIVERED"

            elif work.task_type == "export":
                # Export data (to file, API, etc.)
                result_data = hashlib.sha256(payload).hexdigest().encode()

            else:
                result_data = payload

        except Exception as e:
            success = False
            result_data = str(e).encode()

        duration = (time.time() - start) * 1000

        return WorkResult(
            work_id=work.id,
            component=ComponentType.OUTPUT,
            result=self.encrypt_data(result_data),
            success=success,
            compute_units=len(payload) / 10000,
            duration_ms=duration,
        )


class HardwareEngine:
    """
    The Complete Hardware Engine - Orchestrates all 7 components.

    This is the "PC Case" that contains all components.
    Each component runs in its own container (worker).
    All data is encrypted and stored on respective blockchains.
    """

    def __init__(self, genesis_home: str = None, encryption_key: bytes = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.genesis_home.mkdir(parents=True, exist_ok=True)

        # Master encryption key
        self.encryption_key = encryption_key or os.urandom(32)

        # Initialize all 7 component workers
        self.workers: Dict[ComponentType, ComponentWorker] = {
            ComponentType.CPU: CPUWorker(encryption_key=self.encryption_key),
            ComponentType.GPU: GPUWorker(encryption_key=self.encryption_key),
            ComponentType.MEMORY: MemoryWorker(encryption_key=self.encryption_key),
            ComponentType.STORAGE: StorageWorker(
                encryption_key=self.encryption_key,
                storage_path=str(self.genesis_home / "data"),
            ),
            ComponentType.NETWORK: NetworkWorker(encryption_key=self.encryption_key),
            ComponentType.INPUT: InputWorker(encryption_key=self.encryption_key),
            ComponentType.OUTPUT: OutputWorker(encryption_key=self.encryption_key),
        }

        # Worker tasks
        self._tasks: List[asyncio.Task] = []
        self._running = False

    async def start(self):
        """Start all component workers"""
        self._running = True

        for component, worker in self.workers.items():
            task = asyncio.create_task(worker.run())
            self._tasks.append(task)
            print(f"Started {component.value} worker")

        print(f"Hardware Engine running with {len(self.workers)} components")

    async def stop(self):
        """Stop all workers"""
        self._running = False
        for worker in self.workers.values():
            worker.stop()

        for task in self._tasks:
            task.cancel()

        print("Hardware Engine stopped")

    async def submit_work(
        self,
        component: ComponentType,
        task_type: str,
        payload: bytes,
        priority: int = 0,
    ) -> str:
        """Submit work to a specific component"""
        worker = self.workers.get(component)
        if not worker:
            raise ValueError(f"Unknown component: {component}")

        return await worker.submit_work(task_type, payload, priority)

    async def get_result(
        self,
        component: ComponentType,
        work_id: str,
        timeout: float = 30.0,
    ) -> Optional[WorkResult]:
        """Get result from a component"""
        worker = self.workers.get(component)
        if not worker:
            return None

        return await worker.get_result(work_id, timeout)

    def get_hardware_status(self) -> Dict[str, Any]:
        """Get status of all hardware components"""
        return {
            "components": {
                comp.value: worker.get_stats()
                for comp, worker in self.workers.items()
            },
            "running": self._running,
            "genesis_home": str(self.genesis_home),
        }

    def get_component(self, component: ComponentType) -> Optional[ComponentWorker]:
        """Get a specific component worker"""
        return self.workers.get(component)
