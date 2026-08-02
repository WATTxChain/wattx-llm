"""
The Seven Instincts - Core Cognitive Behaviors

Every operation in GENESIS implements these seven instinctive behaviors:

1. BUILD    - Create reusable artifacts from every interaction
2. STORE    - Persist all computed data
3. ORGANIZE - Categorize and classify everything
4. LINK     - Connect related knowledge
5. BACKUP   - Ensure redundancy (3+ locations)
6. ARCHIVE  - Preserve versions, never delete
7. SHARE    - Propagate valuable knowledge

These are not features - they are INSTINCTS.
Every cycle, every operation must ask:
  - What did I learn?
  - Where should I store it?
  - What does it connect to?
  - Is it backed up?
  - Can it be retrieved?
"""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from enum import Enum, auto

logger = logging.getLogger(__name__)


class Instinct(Enum):
    """The seven fundamental instincts"""
    BUILD = auto()
    STORE = auto()
    ORGANIZE = auto()
    LINK = auto()
    BACKUP = auto()
    ARCHIVE = auto()
    SHARE = auto()


@dataclass
class Artifact:
    """
    An artifact created by the BUILD instinct.

    Artifacts are reusable pieces of knowledge or computation
    that emerge from operations.
    """
    id: str = ""
    operation_name: str = ""
    input_summary: str = ""
    output_summary: str = ""
    content: Any = None
    content_type: str = "unknown"
    knowledge_ids: List[str] = field(default_factory=list)
    value_score: float = 0.0
    novelty_score: float = 0.0
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.id:
            self.id = self._generate_id()

    def _generate_id(self) -> str:
        content_str = str(self.content) if self.content else ""
        return hashlib.sha256(
            f"{self.operation_name}:{content_str}:{self.created_at}".encode()
        ).hexdigest()[:16]

    def calculate_value(self, access_count: int = 0, success_rate: float = 1.0):
        """Calculate artifact value based on usefulness metrics"""
        # Value = usefulness (access) + reliability (success) + uniqueness (novelty)
        self.value_score = (
            0.4 * min(access_count / 100, 1.0) +
            0.3 * success_rate +
            0.3 * self.novelty_score
        )
        return self.value_score

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "operation_name": self.operation_name,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "content_type": self.content_type,
            "knowledge_ids": self.knowledge_ids,
            "value_score": self.value_score,
            "novelty_score": self.novelty_score,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }


# Threshold for sharing artifacts to the network
SHARE_THRESHOLD = 0.6

# Minimum replicas for backup
MIN_BACKUP_REPLICAS = 3


class InstinctiveOperation:
    """
    Wrapper that applies the seven instincts to any operation.

    This is the cognitive core - every operation runs through this,
    ensuring we BUILD, STORE, ORGANIZE, LINK, BACKUP, ARCHIVE, and SHARE.
    """

    def __init__(
        self,
        library=None,
        graph=None,
        backup_handler=None,
        network_handler=None,
    ):
        """
        Initialize the instinctive operation wrapper.

        Args:
            library: KnowledgeLibrary instance for storage
            graph: KnowledgeGraph instance for linking
            backup_handler: Handler for backup operations
            network_handler: Handler for network sharing
        """
        self.library = library
        self.graph = graph
        self.backup_handler = backup_handler
        self.network_handler = network_handler

        # Track instinct execution
        self._instinct_stats = {i: 0 for i in Instinct}

        # Artifact cache
        self._recent_artifacts: List[Artifact] = []
        self._max_cache_size = 1000

    async def execute(
        self,
        operation: Callable,
        *args,
        operation_name: str = "unknown",
        **kwargs,
    ) -> Tuple[Any, Artifact]:
        """
        Execute an operation with all seven instincts applied.

        Args:
            operation: The operation to execute
            *args: Arguments for the operation
            operation_name: Name of the operation for tracking
            **kwargs: Keyword arguments for the operation

        Returns:
            Tuple of (operation result, artifact created)
        """
        # PRE-EXECUTION: Identify learning opportunity
        input_summary = self._summarize_inputs(args, kwargs)
        learning_context = self._identify_learning_opportunity(operation_name, args, kwargs)

        # EXECUTE the operation
        try:
            if asyncio.iscoroutinefunction(operation):
                result = await operation(*args, **kwargs)
            else:
                result = operation(*args, **kwargs)
        except Exception as e:
            # Even failures can teach us something
            result = None
            learning_context["error"] = str(e)
            logger.error(f"Operation {operation_name} failed: {e}")

        # POST-EXECUTION: Apply all seven instincts
        artifact = await self._apply_all_instincts(
            operation_name=operation_name,
            input_summary=input_summary,
            result=result,
            learning_context=learning_context,
        )

        return result, artifact

    def execute_sync(
        self,
        operation: Callable,
        *args,
        operation_name: str = "unknown",
        **kwargs,
    ) -> Tuple[Any, Artifact]:
        """Synchronous version of execute"""
        return asyncio.get_event_loop().run_until_complete(
            self.execute(operation, *args, operation_name=operation_name, **kwargs)
        )

    async def _apply_all_instincts(
        self,
        operation_name: str,
        input_summary: str,
        result: Any,
        learning_context: Dict[str, Any],
    ) -> Artifact:
        """Apply all seven instincts to the operation result"""

        # 1. BUILD - Create reusable artifact
        artifact = await self._instinct_build(
            operation_name, input_summary, result, learning_context
        )

        # 2. STORE - Persist to distributed storage
        storage_ids = await self._instinct_store(artifact)
        artifact.knowledge_ids.extend(storage_ids)

        # 3. ORGANIZE - Classify and categorize
        categories = await self._instinct_organize(artifact)

        # 4. LINK - Connect to related knowledge
        links = await self._instinct_link(artifact, categories)

        # 5. BACKUP - Replicate to multiple locations
        backup_count = await self._instinct_backup(artifact)

        # 6. ARCHIVE - Version and preserve
        await self._instinct_archive(artifact)

        # 7. SHARE - Propagate if valuable
        if artifact.value_score >= SHARE_THRESHOLD:
            await self._instinct_share(artifact)

        # Cache the artifact
        self._cache_artifact(artifact)

        return artifact

    # ==================== INSTINCT 1: BUILD ====================

    async def _instinct_build(
        self,
        operation_name: str,
        input_summary: str,
        result: Any,
        learning_context: Dict[str, Any],
    ) -> Artifact:
        """
        BUILD instinct: Create reusable artifact from the operation.

        Every interaction creates something reusable.
        """
        self._instinct_stats[Instinct.BUILD] += 1

        # Analyze the result to determine content type
        content_type = self._classify_content(result)

        # Calculate novelty
        novelty_score = self._calculate_novelty(result, learning_context)

        artifact = Artifact(
            operation_name=operation_name,
            input_summary=input_summary,
            output_summary=self._summarize_output(result),
            content=result,
            content_type=content_type,
            novelty_score=novelty_score,
            metadata=learning_context,
        )

        # Calculate value
        artifact.calculate_value(success_rate=1.0 if result is not None else 0.0)

        logger.debug(f"BUILD: Created artifact {artifact.id} from {operation_name}")
        return artifact

    # ==================== INSTINCT 2: STORE ====================

    async def _instinct_store(self, artifact: Artifact) -> List[str]:
        """
        STORE instinct: Persist the artifact to storage.

        Nothing computed is ever lost.
        """
        self._instinct_stats[Instinct.STORE] += 1

        storage_ids = []

        if self.library is None:
            logger.warning("STORE: No library available")
            return storage_ids

        # Determine what knowledge to extract and store
        knowledge_entries = self._extract_knowledge_from_artifact(artifact)

        for entry in knowledge_entries:
            try:
                entry_id = self.library.store(entry)
                storage_ids.append(entry_id)
                logger.debug(f"STORE: Stored knowledge {entry_id}")
            except Exception as e:
                logger.error(f"STORE: Failed to store knowledge: {e}")

        return storage_ids

    # ==================== INSTINCT 3: ORGANIZE ====================

    async def _instinct_organize(self, artifact: Artifact) -> List[str]:
        """
        ORGANIZE instinct: Classify and categorize the artifact.

        Everything has a place in the knowledge graph.
        """
        self._instinct_stats[Instinct.ORGANIZE] += 1

        categories = []

        # Auto-categorize based on content type
        if artifact.content_type:
            categories.append(f"type:{artifact.content_type}")

        # Categorize by operation
        categories.append(f"op:{artifact.operation_name}")

        # Categorize by value
        if artifact.value_score >= 0.8:
            categories.append("quality:high")
        elif artifact.value_score >= 0.5:
            categories.append("quality:medium")
        else:
            categories.append("quality:low")

        # Categorize by novelty
        if artifact.novelty_score >= 0.7:
            categories.append("novelty:high")

        # Apply categories to stored knowledge
        if self.library:
            for knowledge_id in artifact.knowledge_ids:
                self.library.organize(knowledge_id, categories)

        logger.debug(f"ORGANIZE: Categorized artifact with {categories}")
        return categories

    # ==================== INSTINCT 4: LINK ====================

    async def _instinct_link(self, artifact: Artifact, categories: List[str]) -> int:
        """
        LINK instinct: Connect to related knowledge.

        Every piece connects to related pieces.
        """
        self._instinct_stats[Instinct.LINK] += 1

        links_created = 0

        if self.graph is None or self.library is None:
            logger.warning("LINK: No graph/library available")
            return links_created

        # Auto-link each knowledge entry
        for knowledge_id in artifact.knowledge_ids:
            entry = self.library.retrieve(knowledge_id)
            if entry:
                created = self.graph.auto_link(entry, self.library)
                links_created += len(created)

        logger.debug(f"LINK: Created {links_created} links")
        return links_created

    # ==================== INSTINCT 5: BACKUP ====================

    async def _instinct_backup(self, artifact: Artifact) -> int:
        """
        BACKUP instinct: Replicate to multiple locations.

        Critical data exists in 3+ locations.
        """
        self._instinct_stats[Instinct.BACKUP] += 1

        if self.backup_handler is None:
            logger.debug("BACKUP: No backup handler available (local only)")
            return 1  # Local copy counts as 1

        # Determine backup priority based on value
        if artifact.value_score >= 0.8:
            target_replicas = MIN_BACKUP_REPLICAS + 2  # High value = more replicas
        elif artifact.value_score >= 0.5:
            target_replicas = MIN_BACKUP_REPLICAS
        else:
            target_replicas = 2

        try:
            replica_count = await self.backup_handler.replicate(
                artifact,
                target_replicas=target_replicas,
            )
            logger.debug(f"BACKUP: Replicated to {replica_count} locations")
            return replica_count
        except Exception as e:
            logger.error(f"BACKUP: Replication failed: {e}")
            return 1

    # ==================== INSTINCT 6: ARCHIVE ====================

    async def _instinct_archive(self, artifact: Artifact):
        """
        ARCHIVE instinct: Version and preserve.

        Old versions are preserved, not deleted.
        """
        self._instinct_stats[Instinct.ARCHIVE] += 1

        if self.library is None:
            return

        # Archive each knowledge entry (creates versioned backup)
        for knowledge_id in artifact.knowledge_ids:
            try:
                self.library.archive(knowledge_id)
                logger.debug(f"ARCHIVE: Archived {knowledge_id}")
            except Exception as e:
                logger.error(f"ARCHIVE: Failed to archive {knowledge_id}: {e}")

    # ==================== INSTINCT 7: SHARE ====================

    async def _instinct_share(self, artifact: Artifact):
        """
        SHARE instinct: Propagate valuable knowledge.

        Knowledge flows to where it's needed.
        """
        self._instinct_stats[Instinct.SHARE] += 1

        if self.network_handler is None:
            logger.debug("SHARE: No network handler (local only)")
            return

        if artifact.value_score < SHARE_THRESHOLD:
            logger.debug(f"SHARE: Artifact {artifact.id} below share threshold")
            return

        try:
            await self.network_handler.broadcast(artifact)
            logger.debug(f"SHARE: Broadcast artifact {artifact.id} to network")
        except Exception as e:
            logger.error(f"SHARE: Failed to broadcast: {e}")

    # ==================== Helper Methods ====================

    def _summarize_inputs(self, args: tuple, kwargs: dict) -> str:
        """Create a summary of operation inputs"""
        parts = []
        for i, arg in enumerate(args[:3]):  # Limit to first 3 args
            parts.append(f"arg{i}:{type(arg).__name__}")
        for key in list(kwargs.keys())[:3]:  # Limit to first 3 kwargs
            parts.append(f"{key}:{type(kwargs[key]).__name__}")
        return ", ".join(parts)

    def _summarize_output(self, result: Any) -> str:
        """Create a summary of operation output"""
        if result is None:
            return "None"
        result_type = type(result).__name__
        if isinstance(result, str):
            return f"str[{len(result)}]"
        elif isinstance(result, (list, tuple)):
            return f"{result_type}[{len(result)}]"
        elif isinstance(result, dict):
            return f"dict[{len(result)} keys]"
        else:
            return result_type

    def _classify_content(self, content: Any) -> str:
        """Classify the content type"""
        if content is None:
            return "none"
        if isinstance(content, str):
            if "def " in content or "class " in content or "import " in content:
                return "code"
            elif "?" in content:
                return "instruction"
            else:
                return "text"
        elif isinstance(content, dict):
            return "structured"
        elif isinstance(content, (list, tuple)):
            return "collection"
        else:
            return type(content).__name__

    def _calculate_novelty(self, result: Any, context: Dict[str, Any]) -> float:
        """Calculate how novel the result is"""
        # Simple novelty calculation - can be enhanced with embeddings
        if result is None:
            return 0.0

        # Check if similar results exist in recent artifacts
        result_str = str(result)[:1000]
        result_hash = hashlib.sha256(result_str.encode()).hexdigest()

        for artifact in self._recent_artifacts[-100:]:
            if artifact.content:
                existing_hash = hashlib.sha256(str(artifact.content)[:1000].encode()).hexdigest()
                if result_hash == existing_hash:
                    return 0.0  # Exact duplicate
                # TODO: Add fuzzy matching for partial novelty

        return 0.7  # Assume moderately novel if no duplicate found

    def _identify_learning_opportunity(
        self,
        operation_name: str,
        args: tuple,
        kwargs: dict,
    ) -> Dict[str, Any]:
        """Identify what we might learn from this operation"""
        return {
            "operation": operation_name,
            "arg_count": len(args),
            "kwarg_keys": list(kwargs.keys()),
            "timestamp": datetime.utcnow().isoformat(),
        }

    def _extract_knowledge_from_artifact(self, artifact: Artifact) -> List:
        """Extract storable knowledge entries from an artifact"""
        from genesis.core.models import Knowledge, KnowledgeType

        entries = []

        if artifact.content is None:
            return entries

        content_str = str(artifact.content)

        # Create a knowledge entry based on content type
        if artifact.content_type == "code":
            from genesis.core.models import CodeEntry
            entries.append(CodeEntry(
                content=content_str,
                source=f"operation:{artifact.operation_name}",
                confidence=artifact.value_score,
                tags=[f"op:{artifact.operation_name}"],
            ))
        elif artifact.content_type == "instruction":
            from genesis.core.models import Instruction
            entries.append(Instruction(
                content=content_str,
                source=f"operation:{artifact.operation_name}",
                confidence=artifact.value_score,
                tags=[f"op:{artifact.operation_name}"],
            ))
        elif artifact.content_type in ("text", "structured", "collection"):
            entries.append(Knowledge(
                content=content_str,
                knowledge_type=KnowledgeType.FACT,
                source=f"operation:{artifact.operation_name}",
                confidence=artifact.value_score,
                tags=[f"op:{artifact.operation_name}"],
            ))

        return entries

    def _cache_artifact(self, artifact: Artifact):
        """Cache artifact for novelty checking"""
        self._recent_artifacts.append(artifact)
        if len(self._recent_artifacts) > self._max_cache_size:
            self._recent_artifacts = self._recent_artifacts[-self._max_cache_size:]

    def get_instinct_stats(self) -> Dict[str, int]:
        """Get statistics on instinct execution"""
        return {i.name: count for i, count in self._instinct_stats.items()}

    def reset_stats(self):
        """Reset instinct statistics"""
        self._instinct_stats = {i: 0 for i in Instinct}


class CognitiveEngine:
    """
    The Cognitive Engine - orchestrates all cognitive operations.

    This is the brain of GENESIS. It:
    - Wraps all operations with instinctive behaviors
    - Manages the knowledge library and graph
    - Coordinates learning and self-improvement
    - Ensures nothing is lost, everything is connected
    """

    def __init__(
        self,
        library=None,
        graph=None,
        backup_handler=None,
        network_handler=None,
    ):
        self.library = library
        self.graph = graph

        self.instinctive_op = InstinctiveOperation(
            library=library,
            graph=graph,
            backup_handler=backup_handler,
            network_handler=network_handler,
        )

        # Track all operations
        self._operation_count = 0
        self._total_knowledge_created = 0

    async def think(
        self,
        operation: Callable,
        *args,
        name: str = None,
        **kwargs,
    ):
        """
        Think through an operation, applying all cognitive instincts.

        This is the primary interface - wrap any operation with this
        to ensure it follows the seven instincts.
        """
        operation_name = name or operation.__name__

        result, artifact = await self.instinctive_op.execute(
            operation,
            *args,
            operation_name=operation_name,
            **kwargs,
        )

        self._operation_count += 1
        self._total_knowledge_created += len(artifact.knowledge_ids)

        return result

    def think_sync(self, operation: Callable, *args, name: str = None, **kwargs):
        """Synchronous version of think"""
        return asyncio.get_event_loop().run_until_complete(
            self.think(operation, *args, name=name, **kwargs)
        )

    def observe(self, data: Any, source: str = "observation") -> str:
        """
        Observe and learn from raw data.

        OBSERVE is a key part of the learning loop.
        """
        from genesis.core.models import Knowledge, KnowledgeType

        knowledge = Knowledge(
            content=str(data),
            knowledge_type=KnowledgeType.FACT,
            source=source,
            tags=["observation"],
        )

        if self.library:
            return self.library.store(knowledge)
        return ""

    def recall(self, query: str, limit: int = 10):
        """
        Recall knowledge matching a query.

        Uses both library search and graph traversal.
        """
        if not self.library:
            return []

        results = self.library.search(query, limit=limit)

        # Enhance with graph traversal
        if self.graph and results:
            for result in results[:3]:
                related = self.graph.find_related(result.id, self.library, max_results=3)
                results.extend(related)

        # Deduplicate
        seen = set()
        unique = []
        for r in results:
            if r.id not in seen:
                seen.add(r.id)
                unique.append(r)

        return unique[:limit]

    def get_stats(self) -> Dict[str, Any]:
        """Get cognitive engine statistics"""
        return {
            "operation_count": self._operation_count,
            "total_knowledge_created": self._total_knowledge_created,
            "instinct_stats": self.instinctive_op.get_instinct_stats(),
            "library_stats": self.library.get_stats() if self.library else None,
            "graph_stats": self.graph.get_stats() if self.graph else None,
        }
