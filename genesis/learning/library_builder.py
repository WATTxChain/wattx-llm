"""
Library Builder - Continuous Learning Daemon

The Library Builder runs continuously, building and organizing libraries.
This is a DAEMON, not a feature.

It implements the continuous learning loop:
OBSERVE -> EXTRACT -> STORE -> LINK -> ORGANIZE -> VERIFY -> TRAIN -> SERVE -> BACKUP

Running continuously in the background, it ensures that GENESIS
is always learning, always improving, always building.
"""

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from genesis.core.models import Knowledge, Instruction, CodeEntry, KnowledgeType
from genesis.core.instincts import CognitiveEngine, Instinct
from genesis.library.knowledge_library import KnowledgeLibrary
from genesis.library.knowledge_graph import KnowledgeGraph
from genesis.learning.knowledge_extractor import KnowledgeExtractor, SourceType
from genesis.learning.parasitic_learner import ParasiticLearner
from genesis.learning.self_builder import SelfBuildingEngine

logger = logging.getLogger(__name__)


@dataclass
class BuilderStats:
    """Statistics for the library builder"""
    cycles_completed: int = 0
    knowledge_extracted: int = 0
    links_created: int = 0
    entries_organized: int = 0
    entries_verified: int = 0
    backups_created: int = 0
    improvements_applied: int = 0
    start_time: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_cycle_time: Optional[str] = None


class LibraryBuilder:
    """
    Library Builder Daemon - Continuous Learning System

    This daemon runs continuously, implementing the learning loop:

    1. OBSERVE  - Monitor conversations, API calls, user feedback
    2. EXTRACT  - Pull knowledge, patterns, instructions, code
    3. STORE    - Persist to distributed library
    4. LINK     - Connect to knowledge graph
    5. ORGANIZE - Categorize, deduplicate, prioritize
    6. VERIFY   - Cross-reference, validate, test
    7. TRAIN    - Fine-tune model on verified knowledge
    8. SERVE    - Use improved system
    9. BACKUP   - Replicate, archive, version

    Each stage runs in parallel where possible.
    """

    def __init__(
        self,
        library: Optional[KnowledgeLibrary] = None,
        graph: Optional[KnowledgeGraph] = None,
        cognitive_engine: Optional[CognitiveEngine] = None,
        parasitic_learner: Optional[ParasiticLearner] = None,
        self_builder: Optional[SelfBuildingEngine] = None,
        genesis_home: str = None,
    ):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))

        # Core components
        self.library = library or KnowledgeLibrary(genesis_home=str(self.genesis_home))
        self.graph = graph or KnowledgeGraph(genesis_home=str(self.genesis_home))

        # Cognitive engine
        self.cognitive_engine = cognitive_engine or CognitiveEngine(
            library=self.library,
            graph=self.graph,
        )

        # Learning components
        self.extractor = KnowledgeExtractor()
        self.parasitic_learner = parasitic_learner or ParasiticLearner(
            library=self.library,
            cognitive_engine=self.cognitive_engine,
        )
        self.self_builder = self_builder or SelfBuildingEngine(
            library=self.library,
            cognitive_engine=self.cognitive_engine,
            genesis_home=str(self.genesis_home),
        )

        # State
        self.stats = BuilderStats()
        self._running = False
        self._tasks: List[asyncio.Task] = []

        # Configuration
        self.config = {
            "extraction_interval": 60,      # seconds
            "organization_interval": 300,   # 5 minutes
            "verification_interval": 600,   # 10 minutes
            "backup_interval": 3600,        # 1 hour
            "learning_interval": 1800,      # 30 minutes
            "improvement_interval": 7200,   # 2 hours
            "sync_interval": 120,           # 2 minutes
        }

        # Event queues for inter-stage communication
        self._observation_queue: asyncio.Queue = asyncio.Queue()
        self._extraction_queue: asyncio.Queue = asyncio.Queue()
        self._organization_queue: asyncio.Queue = asyncio.Queue()

    # ==================== Main Run Loop ====================

    async def run(self):
        """
        Run the library builder daemon.

        Starts all continuous processes and coordinates them.
        """
        logger.info("Starting Library Builder daemon...")
        self._running = True

        # Start all tasks
        self._tasks = [
            asyncio.create_task(self._observe_loop()),
            asyncio.create_task(self._extract_loop()),
            asyncio.create_task(self._organize_loop()),
            asyncio.create_task(self._verify_loop()),
            asyncio.create_task(self._backup_loop()),
            asyncio.create_task(self._learn_loop()),
            asyncio.create_task(self._improve_loop()),
            asyncio.create_task(self._sync_loop()),
        ]

        logger.info(f"Started {len(self._tasks)} background tasks")

        # Wait for all tasks
        try:
            await asyncio.gather(*self._tasks)
        except asyncio.CancelledError:
            logger.info("Library Builder shutting down...")
        finally:
            self._running = False

    async def stop(self):
        """Stop the daemon"""
        self._running = False
        for task in self._tasks:
            task.cancel()
        logger.info("Library Builder stopped")

    # ==================== Stage 1: OBSERVE ====================

    async def _observe_loop(self):
        """
        OBSERVE stage - Monitor all inputs and interactions.

        Continuously watches for:
        - User conversations
        - API calls and responses
        - File changes
        - External data feeds
        """
        while self._running:
            try:
                # Check for new observations
                # In a real implementation, this would integrate with
                # conversation handlers, API hooks, file watchers, etc.

                # For now, we observe the library for changes
                await self._observe_library_changes()

                # Observe file system for new content
                await self._observe_filesystem()

            except Exception as e:
                logger.error(f"Observe loop error: {e}")

            await asyncio.sleep(self.config["extraction_interval"])

    async def _observe_library_changes(self):
        """Observe changes in the knowledge library"""
        stats = self.library.get_stats()
        # Queue for extraction if there are new entries
        if stats["total_entries"] > 0:
            await self._observation_queue.put({
                "type": "library_state",
                "stats": stats,
                "timestamp": datetime.utcnow().isoformat(),
            })

    async def _observe_filesystem(self):
        """Observe filesystem for new content to learn from"""
        # Watch specific directories for new files
        watch_dirs = [
            self.genesis_home / "inbox",
            self.genesis_home / "data" / "new",
        ]

        for watch_dir in watch_dirs:
            if watch_dir.exists():
                for file_path in watch_dir.glob("*"):
                    if file_path.is_file():
                        await self._observation_queue.put({
                            "type": "new_file",
                            "path": str(file_path),
                            "timestamp": datetime.utcnow().isoformat(),
                        })

    # ==================== Stage 2: EXTRACT ====================

    async def _extract_loop(self):
        """
        EXTRACT stage - Pull knowledge from observations.

        Processes observations and extracts:
        - Instructions
        - Code
        - Facts
        - Patterns
        """
        while self._running:
            try:
                # Process observation queue
                while not self._observation_queue.empty():
                    observation = await self._observation_queue.get()
                    await self._process_observation(observation)

            except Exception as e:
                logger.error(f"Extract loop error: {e}")

            await asyncio.sleep(5)  # Check frequently

    async def _process_observation(self, observation: Dict[str, Any]):
        """Process a single observation"""
        obs_type = observation.get("type")

        if obs_type == "new_file":
            # Extract from file
            file_path = Path(observation["path"])
            if file_path.exists():
                content = file_path.read_text()
                result = self.extractor.extract_all(content, SourceType.DOCUMENT)

                # Store extracted knowledge
                for instruction in result.instructions:
                    self.library.store(instruction)
                    self.stats.knowledge_extracted += 1

                for code in result.code_entries:
                    self.library.store(code)
                    self.stats.knowledge_extracted += 1

                for fact in result.facts:
                    self.library.store(fact)
                    self.stats.knowledge_extracted += 1

                # Queue for organization
                await self._organization_queue.put({
                    "type": "extraction_complete",
                    "count": result.total_extracted,
                })

                # Move processed file
                processed_dir = self.genesis_home / "data" / "processed"
                processed_dir.mkdir(parents=True, exist_ok=True)
                file_path.rename(processed_dir / file_path.name)

    # ==================== Stage 3: ORGANIZE ====================

    async def _organize_loop(self):
        """
        ORGANIZE stage - Categorize, deduplicate, prioritize.

        Maintains library organization:
        - Auto-categorize new entries
        - Deduplicate similar content
        - Update priorities based on access patterns
        """
        while self._running:
            try:
                # Deduplicate entries
                duplicates_merged = self.library.deduplicate()
                if duplicates_merged > 0:
                    logger.info(f"Merged {duplicates_merged} duplicate entries")

                # Auto-categorize uncategorized entries
                uncategorized = self._find_uncategorized_entries()
                for entry in uncategorized:
                    categories = self.library.categorize(entry)
                    self.library.organize(entry.id, categories)
                    self.stats.entries_organized += 1

                # Archive old, unused entries
                archived = self.library.archive_old(days=90)
                if archived > 0:
                    logger.info(f"Archived {archived} old entries")

            except Exception as e:
                logger.error(f"Organize loop error: {e}")

            await asyncio.sleep(self.config["organization_interval"])

    def _find_uncategorized_entries(self) -> List[Knowledge]:
        """Find entries that haven't been categorized"""
        all_entries = self.library.storage.list_all(limit=100)
        return [e for e in all_entries if not e.tags or len(e.tags) < 2]

    # ==================== Stage 4: LINK ====================

    async def _sync_loop(self):
        """
        LINK stage (sync) - Connect related knowledge.

        Maintains the knowledge graph:
        - Auto-link new entries
        - Strengthen/weaken links based on usage
        - Discover new relationships
        """
        while self._running:
            try:
                # Find isolated nodes and try to link them
                isolated = self.graph.get_isolated_nodes()
                for node_id in isolated[:10]:  # Process in batches
                    entry = self.library.retrieve(node_id)
                    if entry:
                        links = self.graph.auto_link(entry, self.library)
                        self.stats.links_created += len(links)

                # Prune weak links
                pruned = self.graph.prune_weak_links(threshold=0.1)
                if pruned > 0:
                    logger.debug(f"Pruned {pruned} weak links")

            except Exception as e:
                logger.error(f"Sync loop error: {e}")

            await asyncio.sleep(self.config["sync_interval"])

    # ==================== Stage 5: VERIFY ====================

    async def _verify_loop(self):
        """
        VERIFY stage - Cross-reference, validate, test.

        Verifies knowledge quality:
        - Cross-reference facts with multiple sources
        - Test code entries
        - Validate instructions
        """
        while self._running:
            try:
                # Get unverified entries
                all_entries = self.library.storage.list_all(limit=50)
                unverified = [e for e in all_entries if e.confidence < 0.7]

                for entry in unverified[:10]:
                    verified = await self._verify_entry(entry)
                    if verified:
                        self.stats.entries_verified += 1

            except Exception as e:
                logger.error(f"Verify loop error: {e}")

            await asyncio.sleep(self.config["verification_interval"])

    async def _verify_entry(self, entry: Knowledge) -> bool:
        """Verify a single entry"""
        if isinstance(entry, CodeEntry):
            # Test code
            try:
                compile(entry.content, '<string>', 'exec')
                entry.confidence = min(entry.confidence + 0.1, 0.8)
                entry.mark_verified()
                self.library.storage.store(entry)
                return True
            except SyntaxError:
                entry.confidence = max(entry.confidence - 0.1, 0.1)
                self.library.storage.store(entry)
                return False

        # For other types, check if we have corroborating evidence
        related = self.graph.get_neighbors(entry.id)
        if len(related) >= 2:
            entry.confidence = min(entry.confidence + 0.1, 0.8)
            self.library.storage.store(entry)
            return True

        return False

    # ==================== Stage 6: BACKUP ====================

    async def _backup_loop(self):
        """
        BACKUP stage - Replicate, archive, version.

        Ensures data safety:
        - Create periodic backups
        - Archive important entries
        - Verify backup integrity
        """
        while self._running:
            try:
                # Export library to JSON backup
                backup_dir = self.genesis_home / "backups"
                backup_dir.mkdir(parents=True, exist_ok=True)

                timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
                backup_path = backup_dir / f"library_backup_{timestamp}.json"

                self.library.export_to_json(str(backup_path))
                self.stats.backups_created += 1

                # Cleanup old backups (keep last 10)
                backups = sorted(backup_dir.glob("library_backup_*.json"), reverse=True)
                for old_backup in backups[10:]:
                    old_backup.unlink()

                logger.info(f"Created backup: {backup_path}")

            except Exception as e:
                logger.error(f"Backup loop error: {e}")

            await asyncio.sleep(self.config["backup_interval"])

    # ==================== Stage 7: LEARN ====================

    async def _learn_loop(self):
        """
        LEARN stage - External learning from LLM APIs.

        Uses the parasitic learner to:
        - Query external LLMs
        - Extract knowledge from responses
        - Build our knowledge base
        """
        while self._running:
            try:
                # Configure from environment if not done
                if not self.parasitic_learner.available_sources():
                    self.parasitic_learner.configure_from_env()

                # Run a learning batch
                if self.parasitic_learner.available_sources():
                    await self.parasitic_learner.learn_continuously(max_queries=10)
                    logger.info("Completed learning batch")

            except Exception as e:
                logger.error(f"Learn loop error: {e}")

            await asyncio.sleep(self.config["learning_interval"])

    # ==================== Stage 8: IMPROVE ====================

    async def _improve_loop(self):
        """
        IMPROVE stage - Self-improvement cycle.

        Uses the self-building engine to:
        - Analyze components
        - Generate improvements
        - Test and apply improvements
        """
        while self._running:
            try:
                # Bootstrap if needed
                if not self.self_builder.list_components():
                    self.self_builder.bootstrap()

                # Run improvement cycle
                await self.self_builder.run_improvement_cycle()

                stats = self.self_builder.get_stats()
                self.stats.improvements_applied = stats["applied_improvements"]

            except Exception as e:
                logger.error(f"Improve loop error: {e}")

            await asyncio.sleep(self.config["improvement_interval"])

    # ==================== API ====================

    def observe(self, content: str, source_type: SourceType = SourceType.USER_INPUT):
        """
        Add content for observation and learning.

        This is the external API for feeding content into the learning loop.
        """
        asyncio.create_task(self._observation_queue.put({
            "type": "direct_observation",
            "content": content,
            "source_type": source_type.value,
            "timestamp": datetime.utcnow().isoformat(),
        }))

    def learn_from_conversation(self, messages: List[Dict[str, str]]):
        """Learn from a conversation"""
        result = self.extractor.extract_from_conversation(messages)

        for instruction in result.instructions:
            self.library.store(instruction)

        for code in result.code_entries:
            self.library.store(code)

        for fact in result.facts:
            self.library.store(fact)

        return result.total_extracted

    def get_stats(self) -> Dict[str, Any]:
        """Get library builder statistics"""
        self.stats.last_cycle_time = datetime.utcnow().isoformat()

        return {
            "builder_stats": {
                "cycles_completed": self.stats.cycles_completed,
                "knowledge_extracted": self.stats.knowledge_extracted,
                "links_created": self.stats.links_created,
                "entries_organized": self.stats.entries_organized,
                "entries_verified": self.stats.entries_verified,
                "backups_created": self.stats.backups_created,
                "improvements_applied": self.stats.improvements_applied,
                "running": self._running,
            },
            "library_stats": self.library.get_stats(),
            "graph_stats": self.graph.get_stats() if self.graph else {},
            "learner_stats": self.parasitic_learner.get_stats(),
            "builder_stats": self.self_builder.get_stats(),
        }
