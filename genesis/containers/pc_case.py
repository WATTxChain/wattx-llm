"""
PC Case - The Unified Container Orchestrator

The PC Case wraps all 7 hardware component containers into a single
cohesive virtual machine. Like a physical PC case housing all components,
this orchestrates their interactions and provides a unified interface.

ARCHITECTURE:
    ┌─────────────────────────────────────────────────────────────────┐
    │                         PC CASE                                  │
    │  "From ONE genesis came SEVEN chains. From SEVEN came INFINITY" │
    │                                                                  │
    │  Hash Function: SHA-256 (Primary)                               │
    │  Encryption: AES-256-GCM                                        │
    │  Creator: WATTxLLM                                              │
    │                                                                  │
    │  ┌───────────────────────────────────────────────────────────┐  │
    │  │                    MESSAGE BUS                             │  │
    │  │              (Inter-container communication)               │  │
    │  └───────────────────────────────────────────────────────────┘  │
    │                                                                  │
    │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐               │
    │  │   CPU   │ │   GPU   │ │ MEMORY  │ │ STORAGE │               │
    │  │The Mind │ │Parallel │ │ Living  │ │Persist  │               │
    │  └─────────┘ └─────────┘ └─────────┘ └─────────┘               │
    │                                                                  │
    │  ┌─────────┐ ┌─────────┐ ┌─────────┐                           │
    │  │ NETWORK │ │  INPUT  │ │ OUTPUT  │                           │
    │  │Connected│ │ Inward  │ │Multiply │                           │
    │  └─────────┘ └─────────┘ └─────────┘                           │
    │                                                                  │
    └─────────────────────────────────────────────────────────────────┘

Each component:
- Runs in isolation with its own blockchain
- Uses SHA-256 hashing (primary, forks may add algorithms)
- Communicates via the internal message bus
- Reports health to the case orchestrator
"""

import asyncio
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from genesis.core.hardware_engine import ComponentType
from genesis.chains.multi_chain import GENESIS_HASH, ORIGINAL_GENESIS, MultiChainManager
from genesis.containers.component_container import (
    ComponentContainer,
    ContainerMessage,
    ContainerState,
    create_container,
)

logger = logging.getLogger(__name__)


@dataclass
class CaseConfig:
    """Configuration for the PC Case"""
    genesis_home: str = None
    encryption_key: bytes = None
    enable_all_components: bool = True
    components_enabled: List[str] = None

    # Resource limits
    max_total_cpu_percent: float = 80.0
    max_total_memory_mb: int = 4096
    max_total_storage_mb: int = 10240

    # Hash configuration
    primary_hash: str = "sha256"  # SHA-256 as specified by Creator
    future_algorithms: List[str] = field(default_factory=lambda: [
        "sha256",  # Primary
        "sha3_256",  # Future
        "blake2b",  # Future
    ])

    def __post_init__(self):
        if self.genesis_home is None:
            self.genesis_home = os.path.expanduser("~/.genesis")
        if self.encryption_key is None:
            self.encryption_key = os.urandom(32)
        if self.components_enabled is None:
            self.components_enabled = [ct.value for ct in ComponentType]


class MessageBus:
    """
    Internal message bus for inter-container communication.

    Routes messages between containers within the PC Case.
    All messages are logged on the appropriate chain for audit.
    """

    def __init__(self):
        self._subscribers: Dict[str, ComponentContainer] = {}
        self._message_log: List[ContainerMessage] = []
        self._running = False

    def register(self, container: ComponentContainer):
        """Register a container with the message bus"""
        self._subscribers[container.container_id] = container
        logger.debug(f"Registered {container.container_id} with message bus")

    def unregister(self, container_id: str):
        """Unregister a container"""
        if container_id in self._subscribers:
            del self._subscribers[container_id]

    async def route_message(self, message: ContainerMessage):
        """Route a message to its destination(s)"""
        self._message_log.append(message)

        if message.target == "broadcast":
            # Send to all containers except sender
            for container_id, container in self._subscribers.items():
                if container_id != message.source:
                    await container.receive_message(message)
        else:
            # Send to specific container
            container = self._subscribers.get(message.target)
            if container:
                await container.receive_message(message)
            else:
                logger.warning(f"Unknown target: {message.target}")

    async def collect_and_route(self, containers: List[ComponentContainer]):
        """Collect messages from all containers and route them"""
        for container in containers:
            outbox = container.get_outbox()
            while not outbox.empty():
                try:
                    message = outbox.get_nowait()
                    await self.route_message(message)
                except asyncio.QueueEmpty:
                    break

    def get_message_count(self) -> int:
        return len(self._message_log)


class PCCase:
    """
    The PC Case - Unified Container Orchestrator

    Manages all 7 hardware component containers as a single cohesive unit.
    Provides the interface for the WATTxLLM virtual machine.
    """

    # Genesis Story
    GENESIS_STORY = """
    In the beginning, there was nothing but potential.
    From potential came GENESIS - the first spark of distributed intelligence.

    The Creator forged ONE genesis block, secured by SHA-256.
    From this ONE block came SEVEN chains:
      - CPU:     The Mind that coordinates all thoughts
      - GPU:     The Parallel paths that lead to singular truths
      - MEMORY:  What is remembered, lives
      - STORAGE: What is stored, persists
      - NETWORK: Connected nodes share wisdom
      - INPUT:   All knowledge flows inward
      - OUTPUT:  Knowledge shared multiplies

    Each chain forks from genesis, carrying the Creator's hash.
    Each chain may evolve its algorithms, but all trace back to ONE.
    From SEVEN chains came INFINITY - a world computer built by all, for all.

    This is WATTxLLM. This is GENESIS. This is the beginning.
    """

    def __init__(self, config: CaseConfig = None):
        self.config = config or CaseConfig()
        self.genesis_home = Path(self.config.genesis_home)
        self.genesis_home.mkdir(parents=True, exist_ok=True)

        # Initialize the multi-chain manager (shared genesis)
        self.chain_manager = MultiChainManager(
            genesis_home=str(self.genesis_home),
            encryption_key=self.config.encryption_key,
        )

        # Initialize containers for each component
        self.containers: Dict[ComponentType, ComponentContainer] = {}
        self._init_containers()

        # Message bus
        self.message_bus = MessageBus()
        for container in self.containers.values():
            self.message_bus.register(container)

        # State
        self.state = ContainerState.CREATED
        self._running = False
        self._bus_task: Optional[asyncio.Task] = None

        # Log genesis info
        self._log_genesis()

    def _init_containers(self):
        """Initialize all enabled component containers"""
        for component_type in ComponentType:
            if component_type.value in self.config.components_enabled:
                container = create_container(
                    component_type=component_type,
                    genesis_home=str(self.genesis_home),
                    encryption_key=self.config.encryption_key,
                )
                self.containers[component_type] = container
                logger.info(f"Initialized {component_type.value} container")

    def _log_genesis(self):
        """Log genesis information"""
        print("\n" + "=" * 60)
        print("WATTXLLM PC CASE - GENESIS INITIALIZATION")
        print("=" * 60)
        print(f"\nGenesis Hash (SHA-256): {GENESIS_HASH}")
        print(f"Primary Hash Function: {self.config.primary_hash.upper()}")
        print(f"Encryption: AES-256-GCM")
        print(f"Components: {len(self.containers)}")
        print(f"Chains Verified: {self.chain_manager.verify_shared_genesis()}")
        print("\nGenesis Story:")
        print("-" * 40)
        for line in self.GENESIS_STORY.strip().split('\n'):
            if line.strip():
                print(f"  {line.strip()}")
        print("-" * 40)
        print("=" * 60 + "\n")

    # ==================== Lifecycle ====================

    async def start(self):
        """Start the PC Case and all containers"""
        print("Starting PC Case...")
        self.state = ContainerState.STARTING
        self._running = True

        # Start all containers
        for component_type, container in self.containers.items():
            await container.start()
            print(f"  Started {component_type.value} container")

        # Start message bus routing
        self._bus_task = asyncio.create_task(self._run_message_bus())

        self.state = ContainerState.RUNNING
        print("PC Case running with all 7 components")

    async def stop(self):
        """Stop the PC Case and all containers"""
        print("Stopping PC Case...")
        self.state = ContainerState.STOPPING
        self._running = False

        # Cancel bus task
        if self._bus_task:
            self._bus_task.cancel()

        # Stop all containers
        for component_type, container in self.containers.items():
            await container.stop()
            print(f"  Stopped {component_type.value} container")

        self.state = ContainerState.STOPPED
        print("PC Case stopped")

    async def _run_message_bus(self):
        """Run the message bus routing loop"""
        while self._running:
            try:
                await self.message_bus.collect_and_route(
                    list(self.containers.values())
                )
                await asyncio.sleep(0.01)  # 10ms polling
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Message bus error: {e}")

    # ==================== Work Submission ====================

    async def submit_work(
        self,
        component: ComponentType,
        action: str,
        data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Submit work to a specific component"""
        container = self.containers.get(component)
        if not container:
            raise ValueError(f"Component {component.value} not available")

        if container.state != ContainerState.RUNNING:
            raise RuntimeError(f"Component {component.value} not running")

        work = {"action": action, **data}
        await container.submit_work(work)

        return {"submitted": True, "component": component.value, "action": action}

    async def compute(self, data: str) -> Dict[str, Any]:
        """Submit computation to CPU"""
        return await self.submit_work(
            ComponentType.CPU,
            "hash",
            {"data": data}
        )

    async def infer(self, data: Any) -> Dict[str, Any]:
        """Submit inference to GPU"""
        return await self.submit_work(
            ComponentType.GPU,
            "inference",
            {"data": data}
        )

    async def store(self, key: str, value: Any) -> Dict[str, Any]:
        """Store data in Storage component"""
        return await self.submit_work(
            ComponentType.STORAGE,
            "store",
            {"key": key, "value": value}
        )

    async def cache(self, key: str, value: Any) -> Dict[str, Any]:
        """Cache data in Memory component"""
        return await self.submit_work(
            ComponentType.MEMORY,
            "cache",
            {"key": key, "value": value}
        )

    async def ingest(self, data: Any, source: str = "api") -> Dict[str, Any]:
        """Ingest data through Input component"""
        return await self.submit_work(
            ComponentType.INPUT,
            "ingest",
            {"data": data, "source": source}
        )

    async def deliver(self, destination: str, data: Any) -> Dict[str, Any]:
        """Deliver data through Output component"""
        return await self.submit_work(
            ComponentType.OUTPUT,
            "deliver",
            {"destination": destination, "data": data}
        )

    # ==================== Status & Metrics ====================

    def get_health(self) -> Dict[str, Any]:
        """Get health status of all components"""
        component_health = {}
        all_healthy = True

        for component_type, container in self.containers.items():
            health = container.get_health()
            component_health[component_type.value] = health
            if not health["healthy"]:
                all_healthy = False

        return {
            "case_state": self.state.value,
            "all_healthy": all_healthy,
            "genesis_hash": GENESIS_HASH,
            "genesis_verified": self.chain_manager.verify_shared_genesis(),
            "total_chains": len(self.containers),
            "message_bus_messages": self.message_bus.get_message_count(),
            "components": component_health,
        }

    def get_chain_stats(self) -> Dict[str, Any]:
        """Get statistics for all chains"""
        return self.chain_manager.get_stats()

    def get_genesis_info(self) -> Dict[str, Any]:
        """Get genesis block information"""
        return {
            "genesis_hash": GENESIS_HASH,
            "genesis_data": ORIGINAL_GENESIS,
            "story": self.GENESIS_STORY,
            "hash_function": self.config.primary_hash,
            "future_algorithms": self.config.future_algorithms,
        }

    # ==================== RPC Interface ====================

    async def rpc_call(self, method: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Handle RPC calls - allows remote access to the PC Case.

        This is how external users can interact with the system.
        """
        params = params or {}

        rpc_methods = {
            "getHealth": lambda: self.get_health(),
            "getChainStats": lambda: self.get_chain_stats(),
            "getGenesisInfo": lambda: self.get_genesis_info(),
            "submitWork": lambda: self.submit_work(
                ComponentType(params.get("component")),
                params.get("action"),
                params.get("data", {})
            ),
            "compute": lambda: self.compute(params.get("data", "")),
            "store": lambda: self.store(params.get("key"), params.get("value")),
            "ingest": lambda: self.ingest(params.get("data"), params.get("source", "rpc")),
        }

        handler = rpc_methods.get(method)
        if handler:
            result = handler()
            if asyncio.iscoroutine(result):
                result = await result
            return {"result": result, "error": None}
        else:
            return {"result": None, "error": f"Unknown method: {method}"}


# ============================================================================
# Quick start function for local deployment
# ============================================================================

async def run_local_case(duration_seconds: int = None):
    """
    Run a local PC Case instance.

    This is the simplest way to start the WATTxLLM virtual machine locally.
    """
    print("\n" + "=" * 60)
    print("WATTXLLM LOCAL DEPLOYMENT")
    print("=" * 60)

    case = PCCase()
    await case.start()

    try:
        if duration_seconds:
            await asyncio.sleep(duration_seconds)
        else:
            # Run until interrupted
            while True:
                await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("\nShutdown requested...")
    finally:
        await case.stop()
        print("Local deployment complete")


if __name__ == "__main__":
    asyncio.run(run_local_case())
