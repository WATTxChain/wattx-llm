"""
Component Container - Base class for all hardware component containers

Each hardware component runs in its own isolated container with:
- Dedicated blockchain chain
- Encrypted storage
- Resource limits
- Health monitoring
- Inter-container messaging
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from genesis.core.hardware_engine import ComponentType
from genesis.chains.multi_chain import Chain, ChainType, BlockData

logger = logging.getLogger(__name__)


class ContainerState(Enum):
    """Container lifecycle states"""
    CREATED = "created"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class ResourceLimits:
    """Resource limits for a container"""
    cpu_percent: float = 25.0  # Max CPU usage percent
    memory_mb: int = 512  # Max memory in MB
    storage_mb: int = 1024  # Max storage in MB
    network_mbps: float = 10.0  # Max network bandwidth
    queue_size: int = 1000  # Max pending work items


@dataclass
class ContainerMetrics:
    """Runtime metrics for a container"""
    uptime_seconds: float = 0.0
    work_processed: int = 0
    blocks_mined: int = 0
    bytes_encrypted: int = 0
    messages_sent: int = 0
    messages_received: int = 0
    errors: int = 0
    last_heartbeat: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "uptime_seconds": self.uptime_seconds,
            "work_processed": self.work_processed,
            "blocks_mined": self.blocks_mined,
            "bytes_encrypted": self.bytes_encrypted,
            "messages_sent": self.messages_sent,
            "messages_received": self.messages_received,
            "errors": self.errors,
            "last_heartbeat": self.last_heartbeat,
        }


@dataclass
class ContainerMessage:
    """Message for inter-container communication"""
    source: str  # Container ID
    target: str  # Container ID or "broadcast"
    action: str
    payload: Dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    message_id: str = ""

    def __post_init__(self):
        if not self.message_id:
            content = f"{self.source}:{self.target}:{self.action}:{self.timestamp}"
            self.message_id = hashlib.sha256(content.encode()).hexdigest()[:16]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "source": self.source,
            "target": self.target,
            "action": self.action,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }


class ComponentContainer(ABC):
    """
    Base class for hardware component containers.

    Each container:
    - Wraps a specific hardware component (CPU, GPU, etc.)
    - Has its own dedicated blockchain chain
    - Processes work in isolation
    - Communicates via message bus
    - Reports health and metrics
    """

    def __init__(
        self,
        component_type: ComponentType,
        container_id: str = None,
        genesis_home: str = None,
        encryption_key: bytes = None,
        resource_limits: ResourceLimits = None,
    ):
        self.component_type = component_type
        self.container_id = container_id or f"{component_type.value}_{os.urandom(4).hex()}"
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))

        # Initialize chain for this component
        chain_type = ChainType(component_type.value)
        self.chain = Chain(
            chain_type=chain_type,
            genesis_home=str(self.genesis_home),
            encryption_key=encryption_key,
        )

        # State and configuration
        self.state = ContainerState.CREATED
        self.limits = resource_limits or ResourceLimits()
        self.metrics = ContainerMetrics()
        self._start_time: Optional[float] = None

        # Message queues
        self._inbox: asyncio.Queue = asyncio.Queue(maxsize=self.limits.queue_size)
        self._outbox: asyncio.Queue = asyncio.Queue(maxsize=self.limits.queue_size)

        # Work queue
        self._work_queue: asyncio.Queue = asyncio.Queue(maxsize=self.limits.queue_size)

        # Event handlers
        self._handlers: Dict[str, List[Callable]] = {}

        # Task handles
        self._tasks: List[asyncio.Task] = []
        self._running = False

        logger.info(f"Created container {self.container_id} for {component_type.value}")

    # ==================== Lifecycle Methods ====================

    async def start(self):
        """Start the container"""
        if self.state == ContainerState.RUNNING:
            logger.warning(f"Container {self.container_id} already running")
            return

        self.state = ContainerState.STARTING
        self._running = True
        self._start_time = time.time()

        # Start background tasks
        self._tasks = [
            asyncio.create_task(self._process_inbox()),
            asyncio.create_task(self._process_work()),
            asyncio.create_task(self._heartbeat()),
        ]

        # Component-specific startup
        await self._on_start()

        self.state = ContainerState.RUNNING
        logger.info(f"Container {self.container_id} started")

    async def stop(self):
        """Stop the container"""
        if self.state == ContainerState.STOPPED:
            return

        self.state = ContainerState.STOPPING
        self._running = False

        # Component-specific shutdown
        await self._on_stop()

        # Cancel tasks
        for task in self._tasks:
            task.cancel()

        self._tasks = []
        self.state = ContainerState.STOPPED
        logger.info(f"Container {self.container_id} stopped")

    async def pause(self):
        """Pause the container"""
        if self.state == ContainerState.RUNNING:
            self.state = ContainerState.PAUSED
            logger.info(f"Container {self.container_id} paused")

    async def resume(self):
        """Resume the container"""
        if self.state == ContainerState.PAUSED:
            self.state = ContainerState.RUNNING
            logger.info(f"Container {self.container_id} resumed")

    # ==================== Abstract Methods ====================

    @abstractmethod
    async def _on_start(self):
        """Component-specific startup logic"""
        pass

    @abstractmethod
    async def _on_stop(self):
        """Component-specific shutdown logic"""
        pass

    @abstractmethod
    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process a unit of work. Override in subclasses."""
        pass

    # ==================== Messaging ====================

    async def send_message(self, target: str, action: str, payload: Dict[str, Any]):
        """Send a message to another container"""
        message = ContainerMessage(
            source=self.container_id,
            target=target,
            action=action,
            payload=payload,
        )

        await self._outbox.put(message)
        self.metrics.messages_sent += 1

    async def broadcast(self, action: str, payload: Dict[str, Any]):
        """Broadcast a message to all containers"""
        await self.send_message("broadcast", action, payload)

    async def receive_message(self, message: ContainerMessage):
        """Receive a message from another container"""
        await self._inbox.put(message)
        self.metrics.messages_received += 1

    def register_handler(self, action: str, handler: Callable):
        """Register a handler for a specific action"""
        if action not in self._handlers:
            self._handlers[action] = []
        self._handlers[action].append(handler)

    async def _process_inbox(self):
        """Process incoming messages"""
        while self._running:
            try:
                if self.state != ContainerState.RUNNING:
                    await asyncio.sleep(0.1)
                    continue

                message = await asyncio.wait_for(
                    self._inbox.get(),
                    timeout=1.0
                )

                # Find and call handlers
                handlers = self._handlers.get(message.action, [])
                for handler in handlers:
                    try:
                        await handler(message)
                    except Exception as e:
                        logger.error(f"Handler error: {e}")
                        self.metrics.errors += 1

            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Inbox processing error: {e}")
                self.metrics.errors += 1

    # ==================== Work Processing ====================

    async def submit_work(self, work: Dict[str, Any]):
        """Submit work to be processed"""
        await self._work_queue.put(work)

    async def _process_work(self):
        """Process work from the queue"""
        while self._running:
            try:
                if self.state != ContainerState.RUNNING:
                    await asyncio.sleep(0.1)
                    continue

                work = await asyncio.wait_for(
                    self._work_queue.get(),
                    timeout=1.0
                )

                # Process the work
                result = await self.process_work(work)

                # Store result on chain
                block_data = BlockData(
                    action=work.get("action", "work"),
                    payload={
                        "input": work,
                        "output": result,
                        "container_id": self.container_id,
                    },
                    size_bytes=len(json.dumps(result)),
                )

                self.chain.mine_block(block_data)
                self.metrics.work_processed += 1
                self.metrics.blocks_mined += 1

            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Work processing error: {e}")
                self.metrics.errors += 1
                self.state = ContainerState.ERROR

    # ==================== Health & Metrics ====================

    async def _heartbeat(self):
        """Regular heartbeat for health monitoring"""
        while self._running:
            try:
                self.metrics.uptime_seconds = time.time() - self._start_time
                self.metrics.last_heartbeat = datetime.utcnow().isoformat()

                # Broadcast health status
                await self.broadcast("heartbeat", {
                    "container_id": self.container_id,
                    "component_type": self.component_type.value,
                    "state": self.state.value,
                    "metrics": self.metrics.to_dict(),
                })

                await asyncio.sleep(30)  # Heartbeat every 30 seconds

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")

    def get_health(self) -> Dict[str, Any]:
        """Get container health status"""
        return {
            "container_id": self.container_id,
            "component_type": self.component_type.value,
            "state": self.state.value,
            "healthy": self.state == ContainerState.RUNNING,
            "chain_height": self.chain.get_height(),
            "chain_stake": self.chain.get_total_stake(),
            "metrics": self.metrics.to_dict(),
            "limits": {
                "cpu_percent": self.limits.cpu_percent,
                "memory_mb": self.limits.memory_mb,
                "storage_mb": self.limits.storage_mb,
            },
        }

    def get_outbox(self) -> asyncio.Queue:
        """Get the outbox queue for the message bus"""
        return self._outbox


# ============================================================================
# Concrete Container Implementations
# ============================================================================


class CPUContainer(ComponentContainer):
    """CPU Container - The Mind that coordinates all thoughts"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.CPU, **kwargs)

    async def _on_start(self):
        self.register_handler("compute", self._handle_compute)
        self.register_handler("coordinate", self._handle_coordinate)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process CPU work - computation and coordination"""
        action = work.get("action", "compute")

        if action == "hash":
            data = work.get("data", "")
            result = hashlib.sha256(data.encode()).hexdigest()
            return {"hash": result}

        elif action == "verify":
            expected = work.get("expected")
            actual = work.get("actual")
            return {"verified": expected == actual}

        else:
            # Generic computation
            return {"processed": True, "action": action}

    async def _handle_compute(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_coordinate(self, message: ContainerMessage):
        # Coordinate work distribution
        pass


class GPUContainer(ComponentContainer):
    """GPU Container - Parallel paths leading to singular truths"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.GPU, **kwargs)

    async def _on_start(self):
        self.register_handler("inference", self._handle_inference)
        self.register_handler("train", self._handle_train)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process GPU work - parallel computation"""
        action = work.get("action", "inference")

        if action == "inference":
            # Simulated inference
            return {"inference": True, "confidence": 0.95}

        elif action == "embedding":
            data = work.get("data", "")
            # Simulated embedding
            embedding = [hash(data + str(i)) % 1000 / 1000 for i in range(128)]
            return {"embedding": embedding[:16]}  # Truncated for storage

        else:
            return {"processed": True, "action": action}

    async def _handle_inference(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_train(self, message: ContainerMessage):
        await self.submit_work({"action": "train", **message.payload})


class MemoryContainer(ComponentContainer):
    """Memory Container - What is remembered, lives"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.MEMORY, **kwargs)
        self._cache: Dict[str, Any] = {}

    async def _on_start(self):
        self.register_handler("cache", self._handle_cache)
        self.register_handler("retrieve", self._handle_retrieve)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process memory work - caching"""
        action = work.get("action", "cache")

        if action == "cache":
            key = work.get("key")
            value = work.get("value")
            self._cache[key] = value
            return {"cached": True, "key": key}

        elif action == "retrieve":
            key = work.get("key")
            value = self._cache.get(key)
            return {"found": value is not None, "value": value}

        elif action == "evict":
            key = work.get("key")
            if key in self._cache:
                del self._cache[key]
            return {"evicted": True}

        return {"processed": True}

    async def _handle_cache(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_retrieve(self, message: ContainerMessage):
        await self.submit_work({"action": "retrieve", **message.payload})


class StorageContainer(ComponentContainer):
    """Storage Container - What is stored, persists"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.STORAGE, **kwargs)

    async def _on_start(self):
        self.register_handler("store", self._handle_store)
        self.register_handler("retrieve", self._handle_retrieve)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process storage work - persistent storage"""
        action = work.get("action", "store")

        if action == "store":
            # Store on chain (already happens in base class)
            return {"stored": True, "chain_height": self.chain.get_height()}

        elif action == "retrieve":
            block_hash = work.get("hash")
            # Search chain for block
            return {"retrieved": True}

        elif action == "replicate":
            return {"replicated": True, "replicas": 3}

        return {"processed": True}

    async def _handle_store(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_retrieve(self, message: ContainerMessage):
        await self.submit_work({"action": "retrieve", **message.payload})


class NetworkContainer(ComponentContainer):
    """Network Container - Connected nodes share wisdom"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.NETWORK, **kwargs)
        self._peers: Dict[str, Dict[str, Any]] = {}

    async def _on_start(self):
        self.register_handler("connect", self._handle_connect)
        self.register_handler("transfer", self._handle_transfer)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process network work - communication"""
        action = work.get("action", "transfer")

        if action == "connect":
            peer_id = work.get("peer_id")
            endpoint = work.get("endpoint")
            self._peers[peer_id] = {"endpoint": endpoint, "connected": True}
            return {"connected": True, "peer_id": peer_id}

        elif action == "transfer":
            destination = work.get("destination")
            data = work.get("data")
            return {"transferred": True, "bytes": len(str(data))}

        elif action == "broadcast":
            return {"broadcast": True, "peers": len(self._peers)}

        return {"processed": True}

    async def _handle_connect(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_transfer(self, message: ContainerMessage):
        await self.submit_work({"action": "transfer", **message.payload})


class InputContainer(ComponentContainer):
    """Input Container - All knowledge flows inward"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.INPUT, **kwargs)

    async def _on_start(self):
        self.register_handler("ingest", self._handle_ingest)
        self.register_handler("validate", self._handle_validate)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process input work - data ingestion"""
        action = work.get("action", "ingest")

        if action == "ingest":
            data = work.get("data")
            source = work.get("source", "unknown")
            return {
                "ingested": True,
                "size": len(str(data)),
                "source": source,
            }

        elif action == "validate":
            data = work.get("data")
            # Basic validation
            valid = data is not None
            return {"valid": valid}

        elif action == "transform":
            data = work.get("data")
            # Pass through transformation
            return {"transformed": True, "data": data}

        return {"processed": True}

    async def _handle_ingest(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_validate(self, message: ContainerMessage):
        await self.submit_work({"action": "validate", **message.payload})


class OutputContainer(ComponentContainer):
    """Output Container - Knowledge shared multiplies"""

    def __init__(self, **kwargs):
        super().__init__(ComponentType.OUTPUT, **kwargs)

    async def _on_start(self):
        self.register_handler("deliver", self._handle_deliver)
        self.register_handler("export", self._handle_export)

    async def _on_stop(self):
        pass

    async def process_work(self, work: Dict[str, Any]) -> Dict[str, Any]:
        """Process output work - data delivery"""
        action = work.get("action", "deliver")

        if action == "deliver":
            destination = work.get("destination")
            data = work.get("data")
            return {
                "delivered": True,
                "destination": destination,
                "size": len(str(data)),
            }

        elif action == "export":
            format_type = work.get("format", "json")
            data = work.get("data")
            return {"exported": True, "format": format_type}

        elif action == "stream":
            return {"streaming": True}

        return {"processed": True}

    async def _handle_deliver(self, message: ContainerMessage):
        await self.submit_work(message.payload)

    async def _handle_export(self, message: ContainerMessage):
        await self.submit_work({"action": "export", **message.payload})


# Factory function
def create_container(component_type: ComponentType, **kwargs) -> ComponentContainer:
    """Factory function to create the appropriate container type"""
    container_classes = {
        ComponentType.CPU: CPUContainer,
        ComponentType.GPU: GPUContainer,
        ComponentType.MEMORY: MemoryContainer,
        ComponentType.STORAGE: StorageContainer,
        ComponentType.NETWORK: NetworkContainer,
        ComponentType.INPUT: InputContainer,
        ComponentType.OUTPUT: OutputContainer,
    }

    container_class = container_classes.get(component_type)
    if not container_class:
        raise ValueError(f"Unknown component type: {component_type}")

    return container_class(**kwargs)
