"""
Knowledge Library - The central repository for all GENESIS knowledge

The Knowledge Library implements the STORE, ORGANIZE, and ARCHIVE instincts.
It provides a unified interface for storing, retrieving, and managing
all types of knowledge entries.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import hashlib

from genesis.core.models import (
    Knowledge,
    Instruction,
    CodeEntry,
    KnowledgeType,
    KnowledgeLink,
    LinkType,
    Artifact,
)
from genesis.library.storage_backend import StorageBackend, SQLiteBackend

logger = logging.getLogger(__name__)


class KnowledgeLibrary:
    """
    The central Knowledge Library - implements STORE, ORGANIZE, ARCHIVE instincts.

    The library provides:
    - Unified storage for all knowledge types
    - Automatic categorization and tagging
    - Deduplication and merging
    - Version control and archiving
    - Full-text and semantic search
    """

    def __init__(
        self,
        storage: Optional[StorageBackend] = None,
        genesis_home: Optional[str] = None,
    ):
        self.storage = storage or SQLiteBackend(genesis_home=genesis_home)
        self._hooks: Dict[str, List[Callable]] = {
            "pre_store": [],
            "post_store": [],
            "pre_retrieve": [],
            "post_retrieve": [],
        }

    # ==================== STORE Instinct ====================

    def store(self, entry: Knowledge, check_duplicate: bool = True) -> str:
        """
        Store a knowledge entry (STORE instinct).

        Args:
            entry: The knowledge entry to store
            check_duplicate: Whether to check for duplicates first

        Returns:
            The ID of the stored entry
        """
        # Run pre-store hooks
        for hook in self._hooks["pre_store"]:
            entry = hook(entry)

        # Check for duplicates
        if check_duplicate:
            existing = self.find_duplicate(entry)
            if existing:
                # Merge with existing
                merged = self._merge_entries(existing, entry)
                entry_id = self.storage.store(merged)
                logger.info(f"Merged with existing entry: {entry_id}")
            else:
                entry_id = self.storage.store(entry)
                logger.info(f"Stored new entry: {entry_id}")
        else:
            entry_id = self.storage.store(entry)

        # Run post-store hooks
        for hook in self._hooks["post_store"]:
            hook(entry_id, entry)

        return entry_id

    def store_instruction(
        self,
        content: str,
        question: str = "",
        steps: List[str] = None,
        source: str = "unknown",
        confidence: float = 0.5,
        tags: List[str] = None,
        **kwargs,
    ) -> str:
        """Convenience method to store an instruction"""
        instruction = Instruction(
            content=content,
            question=question,
            steps=steps or [],
            source=source,
            confidence=confidence,
            tags=tags or [],
            **kwargs,
        )
        return self.store(instruction)

    def store_code(
        self,
        content: str,
        language: str = "python",
        function_name: str = "",
        source: str = "unknown",
        confidence: float = 0.5,
        tags: List[str] = None,
        **kwargs,
    ) -> str:
        """Convenience method to store a code entry"""
        code = CodeEntry(
            content=content,
            language=language,
            function_name=function_name,
            source=source,
            confidence=confidence,
            tags=tags or [],
            **kwargs,
        )
        return self.store(code)

    def store_fact(
        self,
        content: str,
        title: str = "",
        source: str = "unknown",
        confidence: float = 0.5,
        tags: List[str] = None,
        **kwargs,
    ) -> str:
        """Convenience method to store a factual knowledge entry"""
        fact = Knowledge(
            content=content,
            knowledge_type=KnowledgeType.FACT,
            title=title,
            source=source,
            confidence=confidence,
            tags=tags or [],
            **kwargs,
        )
        return self.store(fact)

    def bulk_store(self, entries: List[Knowledge]) -> List[str]:
        """Store multiple entries at once"""
        return [self.store(entry) for entry in entries]

    # ==================== RETRIEVE ====================

    def retrieve(self, entry_id: str) -> Optional[Knowledge]:
        """Retrieve a knowledge entry by ID"""
        # Run pre-retrieve hooks
        for hook in self._hooks["pre_retrieve"]:
            hook(entry_id)

        entry = self.storage.retrieve(entry_id)

        # Run post-retrieve hooks
        if entry:
            for hook in self._hooks["post_retrieve"]:
                hook(entry)

        return entry

    def search(
        self,
        query: str,
        knowledge_type: Optional[KnowledgeType] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[Knowledge]:
        """Search the library"""
        return self.storage.search(query, knowledge_type, tags, limit)

    def list_by_type(
        self,
        knowledge_type: KnowledgeType,
        limit: int = 100,
    ) -> List[Knowledge]:
        """List entries by type"""
        return self.storage.list_all(knowledge_type, limit)

    def list_instructions(self, limit: int = 100) -> List[Instruction]:
        """List all instructions"""
        return self.storage.list_all(KnowledgeType.INSTRUCTION, limit)

    def list_code(self, limit: int = 100) -> List[CodeEntry]:
        """List all code entries"""
        return self.storage.list_all(KnowledgeType.CODE, limit)

    def get_high_quality(
        self,
        knowledge_type: Optional[KnowledgeType] = None,
        min_confidence: float = 0.7,
        limit: int = 100,
    ) -> List[Knowledge]:
        """Get high-quality entries (for training)"""
        all_entries = self.storage.list_all(knowledge_type, limit * 2)
        return [e for e in all_entries if e.confidence >= min_confidence][:limit]

    def get_verified_code(self, limit: int = 100) -> List[CodeEntry]:
        """Get verified code entries"""
        all_code = self.list_code(limit * 2)
        return [c for c in all_code if c.is_verified][:limit]

    # ==================== ORGANIZE Instinct ====================

    def organize(self, entry_id: str, categories: List[str]) -> bool:
        """
        Organize an entry with categories (ORGANIZE instinct).

        Adds tags/categories to an entry for better organization.
        """
        entry = self.retrieve(entry_id)
        if not entry:
            return False

        # Add categories as tags
        for cat in categories:
            if cat not in entry.tags:
                entry.tags.append(cat)

        entry.updated_at = datetime.utcnow().isoformat()
        self.storage.store(entry)

        return True

    def categorize(self, entry: Knowledge) -> List[str]:
        """
        Automatically categorize an entry based on content.

        Returns a list of suggested categories/tags.
        """
        categories = []

        # Basic content-based categorization
        content_lower = entry.content.lower()

        # Programming language detection
        lang_keywords = {
            "python": ["def ", "import ", "class ", "async def", "asyncio", "numpy", "pandas"],
            "javascript": ["function ", "const ", "let ", "var ", "=>", "require(", "import {"],
            "rust": ["fn ", "impl ", "pub ", "mut ", "let ", "struct ", "enum "],
            "go": ["func ", "package ", "import (", "type ", "interface {"],
            "sql": ["SELECT ", "FROM ", "WHERE ", "JOIN ", "INSERT ", "UPDATE "],
        }

        for lang, keywords in lang_keywords.items():
            if any(kw in entry.content for kw in keywords):
                categories.append(f"lang:{lang}")

        # Domain detection
        domain_keywords = {
            "ai/ml": ["model", "training", "inference", "neural", "embedding", "transformer"],
            "web": ["http", "api", "endpoint", "request", "response", "server"],
            "database": ["query", "table", "index", "schema", "migration"],
            "security": ["encrypt", "decrypt", "hash", "token", "auth"],
            "networking": ["tcp", "udp", "socket", "port", "connection"],
        }

        for domain, keywords in domain_keywords.items():
            if any(kw in content_lower for kw in keywords):
                categories.append(f"domain:{domain}")

        # Type-specific categories
        if entry.knowledge_type == KnowledgeType.INSTRUCTION:
            categories.append("type:instruction")
            if "step" in content_lower or "1." in entry.content:
                categories.append("format:step-by-step")
        elif entry.knowledge_type == KnowledgeType.CODE:
            categories.append("type:code")
            if isinstance(entry, CodeEntry) and entry.is_verified:
                categories.append("quality:verified")

        return categories

    def find_duplicate(self, entry: Knowledge) -> Optional[Knowledge]:
        """Find a duplicate entry if one exists"""
        # Check by content hash first (exact match)
        existing = self.storage.list_all(entry.knowledge_type, limit=1000)
        for e in existing:
            if e.content_hash == entry.content_hash:
                return e

        # TODO: Add semantic similarity check with embeddings

        return None

    def _merge_entries(self, existing: Knowledge, new: Knowledge) -> Knowledge:
        """Merge two entries, keeping the best information from both"""
        # Update confidence (max of both)
        existing.confidence = max(existing.confidence, new.confidence)

        # Merge tags
        for tag in new.tags:
            if tag not in existing.tags:
                existing.tags.append(tag)

        # Update version
        existing.version += 1
        existing.updated_at = datetime.utcnow().isoformat()

        # If new content is more detailed, use it
        if len(new.content) > len(existing.content) * 1.2:
            existing.update_content(new.content)

        # Merge metadata
        existing.metadata.update(new.metadata)

        return existing

    def deduplicate(self) -> int:
        """Find and merge duplicate entries"""
        all_entries = self.storage.list_all()
        seen_hashes = {}
        duplicates_merged = 0

        for entry in all_entries:
            if entry.content_hash in seen_hashes:
                # Found duplicate
                original_id = seen_hashes[entry.content_hash]
                original = self.retrieve(original_id)
                if original:
                    merged = self._merge_entries(original, entry)
                    self.storage.store(merged)
                    self.storage.delete(entry.id)
                    duplicates_merged += 1
            else:
                seen_hashes[entry.content_hash] = entry.id

        logger.info(f"Deduplicated {duplicates_merged} entries")
        return duplicates_merged

    # ==================== ARCHIVE Instinct ====================

    def archive(self, entry_id: str) -> bool:
        """
        Archive an entry (ARCHIVE instinct).

        Preserves the entry in the archive for historical reference.
        """
        return self.storage.archive(entry_id)

    def archive_old(self, days: int = 90) -> int:
        """Archive entries older than specified days"""
        cutoff = datetime.utcnow().timestamp() - (days * 86400)
        all_entries = self.storage.list_all()
        archived = 0

        for entry in all_entries:
            entry_time = datetime.fromisoformat(entry.updated_at).timestamp()
            if entry_time < cutoff and entry.access_count < 5:
                if self.archive(entry.id):
                    archived += 1

        logger.info(f"Archived {archived} old entries")
        return archived

    # ==================== BUILD Instinct Support ====================

    def build(
        self,
        knowledge_type: str,
        content: str,
        metadata: Dict[str, Any] = None,
    ) -> str:
        """
        Build a new knowledge entry (BUILD instinct).

        Creates and stores a new entry from raw content.
        """
        ktype = KnowledgeType(knowledge_type) if isinstance(knowledge_type, str) else knowledge_type

        entry = Knowledge(
            content=content,
            knowledge_type=ktype,
            metadata=metadata or {},
        )

        # Auto-categorize
        categories = self.categorize(entry)
        entry.tags.extend(categories)

        return self.store(entry)

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get library statistics"""
        return self.storage.get_stats()

    def instruction_count(self) -> int:
        """Count of instruction entries"""
        stats = self.get_stats()
        return stats["by_type"].get(KnowledgeType.INSTRUCTION.value, 0)

    def code_count(self) -> int:
        """Count of code entries"""
        stats = self.get_stats()
        return stats["by_type"].get(KnowledgeType.CODE.value, 0)

    def knowledge_count(self) -> int:
        """Total count of knowledge entries"""
        stats = self.get_stats()
        return stats["total_entries"]

    # ==================== Hooks ====================

    def add_hook(self, event: str, callback: Callable):
        """Add a hook for an event"""
        if event in self._hooks:
            self._hooks[event].append(callback)

    def remove_hook(self, event: str, callback: Callable):
        """Remove a hook"""
        if event in self._hooks and callback in self._hooks[event]:
            self._hooks[event].remove(callback)

    # ==================== Export/Import ====================

    def export_to_json(self, path: str, knowledge_type: Optional[KnowledgeType] = None):
        """Export library to JSON file"""
        entries = self.storage.list_all(knowledge_type)
        data = [e.to_dict() for e in entries]

        with open(path, "w") as f:
            json.dump(data, f, indent=2)

        logger.info(f"Exported {len(data)} entries to {path}")

    def import_from_json(self, path: str) -> int:
        """Import entries from JSON file"""
        with open(path, "r") as f:
            data = json.load(f)

        imported = 0
        for item in data:
            ktype = KnowledgeType(item["knowledge_type"])

            if ktype == KnowledgeType.INSTRUCTION:
                entry = Instruction.from_dict(item)
            elif ktype == KnowledgeType.CODE:
                entry = CodeEntry.from_dict(item)
            else:
                entry = Knowledge.from_dict(item)

            self.store(entry)
            imported += 1

        logger.info(f"Imported {imported} entries from {path}")
        return imported
