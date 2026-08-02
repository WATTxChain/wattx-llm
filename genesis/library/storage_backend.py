"""
Storage Backend - Persistent storage for the Knowledge Library

Provides SQLite-based storage with optional encryption and
support for future distributed storage backends.
"""

import json
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import hashlib
import os

from genesis.core.models import (
    Knowledge,
    Instruction,
    CodeEntry,
    KnowledgeType,
    KnowledgeLink,
    LinkType,
)


class StorageBackend(ABC):
    """Abstract base class for storage backends"""

    @abstractmethod
    def store(self, entry: Knowledge) -> str:
        """Store a knowledge entry, return ID"""
        pass

    @abstractmethod
    def retrieve(self, entry_id: str) -> Optional[Knowledge]:
        """Retrieve a knowledge entry by ID"""
        pass

    @abstractmethod
    def delete(self, entry_id: str) -> bool:
        """Delete a knowledge entry"""
        pass

    @abstractmethod
    def search(
        self,
        query: str,
        knowledge_type: Optional[KnowledgeType] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[Knowledge]:
        """Search for knowledge entries"""
        pass

    @abstractmethod
    def list_all(
        self,
        knowledge_type: Optional[KnowledgeType] = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> List[Knowledge]:
        """List all knowledge entries"""
        pass

    @abstractmethod
    def store_link(self, link: KnowledgeLink) -> str:
        """Store a knowledge link"""
        pass

    @abstractmethod
    def get_links(
        self,
        entry_id: str,
        direction: str = "both",
        link_type: Optional[LinkType] = None,
    ) -> List[KnowledgeLink]:
        """Get links for an entry"""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        pass


class SQLiteBackend(StorageBackend):
    """
    SQLite-based storage backend for the Knowledge Library.

    Stores knowledge entries, links, and metadata in a local SQLite database.
    Supports full-text search and efficient querying.
    """

    def __init__(self, db_path: str = None, genesis_home: str = None):
        if db_path:
            self.db_path = Path(db_path)
        else:
            genesis_home = genesis_home or os.path.expanduser("~/.genesis")
            self.db_path = Path(genesis_home) / "library" / "knowledge.db"

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    def _get_connection(self) -> sqlite3.Connection:
        """Get a database connection"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_database(self):
        """Initialize the database schema"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Knowledge entries table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                knowledge_type TEXT NOT NULL,
                title TEXT,
                description TEXT,
                source TEXT,
                confidence REAL DEFAULT 0.5,
                tags TEXT,
                metadata TEXT,
                embedding BLOB,
                created_at TEXT,
                updated_at TEXT,
                version INTEGER DEFAULT 1,
                is_archived INTEGER DEFAULT 0,
                access_count INTEGER DEFAULT 0,
                last_accessed TEXT,
                content_hash TEXT,
                extra_data TEXT
            )
        """)

        # Full-text search index
        cursor.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                id,
                content,
                title,
                description,
                tags,
                content='knowledge',
                content_rowid='rowid'
            )
        """)

        # Triggers for FTS sync
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge BEGIN
                INSERT INTO knowledge_fts(id, content, title, description, tags)
                VALUES (new.id, new.content, new.title, new.description, new.tags);
            END
        """)

        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge BEGIN
                DELETE FROM knowledge_fts WHERE id = old.id;
            END
        """)

        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE ON knowledge BEGIN
                DELETE FROM knowledge_fts WHERE id = old.id;
                INSERT INTO knowledge_fts(id, content, title, description, tags)
                VALUES (new.id, new.content, new.title, new.description, new.tags);
            END
        """)

        # Knowledge links table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS links (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                link_type TEXT NOT NULL,
                strength REAL DEFAULT 0.5,
                evidence TEXT,
                created_at TEXT,
                updated_at TEXT,
                FOREIGN KEY (source_id) REFERENCES knowledge(id),
                FOREIGN KEY (target_id) REFERENCES knowledge(id)
            )
        """)

        # Indexes for efficient querying
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_type ON knowledge(knowledge_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_source ON knowledge(source)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_archived ON knowledge(is_archived)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_links_source ON links(source_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_links_target ON links(target_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_links_type ON links(link_type)")

        # Archive table for versioning
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_archive (
                archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_id TEXT NOT NULL,
                content TEXT NOT NULL,
                knowledge_type TEXT NOT NULL,
                version INTEGER,
                archived_at TEXT,
                full_data TEXT
            )
        """)

        conn.commit()
        conn.close()

    def _serialize_knowledge(self, entry: Knowledge) -> Dict[str, Any]:
        """Serialize a knowledge entry for storage"""
        base_dict = entry.to_dict()

        # Handle subclass-specific fields
        extra_data = {}
        if isinstance(entry, Instruction):
            extra_data = {
                "question": entry.question,
                "steps": entry.steps,
                "prerequisites": entry.prerequisites,
                "edge_cases": entry.edge_cases,
                "common_mistakes": entry.common_mistakes,
                "examples": entry.examples,
                "domain": entry.domain,
                "difficulty": entry.difficulty,
            }
        elif isinstance(entry, CodeEntry):
            extra_data = {
                "language": entry.language,
                "function_name": entry.function_name,
                "signature": entry.signature,
                "docstring": entry.docstring,
                "imports": entry.imports,
                "dependencies": entry.dependencies,
                "test_cases": entry.test_cases,
                "is_verified": entry.is_verified,
                "execution_count": entry.execution_count,
                "success_rate": entry.success_rate,
            }

        return base_dict, extra_data

    def _deserialize_knowledge(self, row: sqlite3.Row) -> Knowledge:
        """Deserialize a database row to a Knowledge object"""
        data = dict(row)
        data["tags"] = json.loads(data["tags"]) if data["tags"] else []
        data["metadata"] = json.loads(data["metadata"]) if data["metadata"] else {}
        data["is_archived"] = bool(data["is_archived"])

        extra_data = json.loads(data["extra_data"]) if data.get("extra_data") else {}

        knowledge_type = KnowledgeType(data["knowledge_type"])

        if knowledge_type == KnowledgeType.INSTRUCTION:
            data.update(extra_data)
            return Instruction.from_dict(data)
        elif knowledge_type == KnowledgeType.CODE:
            data.update(extra_data)
            return CodeEntry.from_dict(data)
        else:
            return Knowledge.from_dict(data)

    def store(self, entry: Knowledge) -> str:
        """Store a knowledge entry"""
        conn = self._get_connection()
        cursor = conn.cursor()

        base_dict, extra_data = self._serialize_knowledge(entry)

        cursor.execute("""
            INSERT OR REPLACE INTO knowledge (
                id, content, knowledge_type, title, description, source,
                confidence, tags, metadata, embedding, created_at, updated_at,
                version, is_archived, access_count, last_accessed, content_hash, extra_data
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entry.id,
            entry.content,
            entry.knowledge_type.value,
            entry.title,
            entry.description,
            entry.source,
            entry.confidence,
            json.dumps(entry.tags),
            json.dumps(entry.metadata),
            json.dumps(entry.embedding) if entry.embedding else None,
            entry.created_at,
            entry.updated_at,
            entry.version,
            1 if entry.is_archived else 0,
            entry.access_count,
            entry.last_accessed,
            entry.content_hash,
            json.dumps(extra_data) if extra_data else None,
        ))

        conn.commit()
        conn.close()

        return entry.id

    def retrieve(self, entry_id: str) -> Optional[Knowledge]:
        """Retrieve a knowledge entry by ID"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM knowledge WHERE id = ?", (entry_id,))
        row = cursor.fetchone()

        conn.close()

        if row:
            entry = self._deserialize_knowledge(row)
            entry.record_access()
            # Update access count in DB
            self._update_access(entry_id)
            return entry
        return None

    def _update_access(self, entry_id: str):
        """Update access count and timestamp"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE knowledge
            SET access_count = access_count + 1, last_accessed = ?
            WHERE id = ?
        """, (datetime.utcnow().isoformat(), entry_id))
        conn.commit()
        conn.close()

    def delete(self, entry_id: str) -> bool:
        """Delete a knowledge entry"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM knowledge WHERE id = ?", (entry_id,))
        deleted = cursor.rowcount > 0

        # Also delete related links
        cursor.execute("DELETE FROM links WHERE source_id = ? OR target_id = ?",
                       (entry_id, entry_id))

        conn.commit()
        conn.close()

        return deleted

    def archive(self, entry_id: str) -> bool:
        """Archive a knowledge entry (preserve version)"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Get current entry
        cursor.execute("SELECT * FROM knowledge WHERE id = ?", (entry_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            return False

        # Store in archive
        cursor.execute("""
            INSERT INTO knowledge_archive (original_id, content, knowledge_type, version, archived_at, full_data)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            row["id"],
            row["content"],
            row["knowledge_type"],
            row["version"],
            datetime.utcnow().isoformat(),
            json.dumps(dict(row)),
        ))

        # Mark as archived
        cursor.execute("""
            UPDATE knowledge SET is_archived = 1, updated_at = ? WHERE id = ?
        """, (datetime.utcnow().isoformat(), entry_id))

        conn.commit()
        conn.close()

        return True

    def search(
        self,
        query: str,
        knowledge_type: Optional[KnowledgeType] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[Knowledge]:
        """Full-text search for knowledge entries"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Build query
        sql = """
            SELECT k.* FROM knowledge k
            JOIN knowledge_fts fts ON k.id = fts.id
            WHERE knowledge_fts MATCH ?
        """
        params = [query]

        if knowledge_type:
            sql += " AND k.knowledge_type = ?"
            params.append(knowledge_type.value)

        if tags:
            for tag in tags:
                sql += " AND k.tags LIKE ?"
                params.append(f'%"{tag}"%')

        sql += " AND k.is_archived = 0"
        sql += f" LIMIT {limit}"

        cursor.execute(sql, params)
        rows = cursor.fetchall()

        conn.close()

        return [self._deserialize_knowledge(row) for row in rows]

    def list_all(
        self,
        knowledge_type: Optional[KnowledgeType] = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> List[Knowledge]:
        """List all knowledge entries"""
        conn = self._get_connection()
        cursor = conn.cursor()

        sql = "SELECT * FROM knowledge WHERE is_archived = 0"
        params = []

        if knowledge_type:
            sql += " AND knowledge_type = ?"
            params.append(knowledge_type.value)

        sql += " ORDER BY updated_at DESC"
        sql += f" LIMIT {limit} OFFSET {offset}"

        cursor.execute(sql, params)
        rows = cursor.fetchall()

        conn.close()

        return [self._deserialize_knowledge(row) for row in rows]

    def store_link(self, link: KnowledgeLink) -> str:
        """Store a knowledge link"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO links (
                id, source_id, target_id, link_type, strength, evidence, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            link.id,
            link.source_id,
            link.target_id,
            link.link_type.value,
            link.strength,
            json.dumps(link.evidence),
            link.created_at,
            link.updated_at,
        ))

        conn.commit()
        conn.close()

        return link.id

    def get_links(
        self,
        entry_id: str,
        direction: str = "both",
        link_type: Optional[LinkType] = None,
    ) -> List[KnowledgeLink]:
        """Get links for an entry"""
        conn = self._get_connection()
        cursor = conn.cursor()

        if direction == "outgoing":
            sql = "SELECT * FROM links WHERE source_id = ?"
            params = [entry_id]
        elif direction == "incoming":
            sql = "SELECT * FROM links WHERE target_id = ?"
            params = [entry_id]
        else:  # both
            sql = "SELECT * FROM links WHERE source_id = ? OR target_id = ?"
            params = [entry_id, entry_id]

        if link_type:
            sql += " AND link_type = ?"
            params.append(link_type.value)

        cursor.execute(sql, params)
        rows = cursor.fetchall()

        conn.close()

        links = []
        for row in rows:
            links.append(KnowledgeLink(
                source_id=row["source_id"],
                target_id=row["target_id"],
                link_type=LinkType(row["link_type"]),
                strength=row["strength"],
                evidence=json.loads(row["evidence"]) if row["evidence"] else [],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            ))

        return links

    def delete_link(self, link_id: str) -> bool:
        """Delete a link"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM links WHERE id = ?", (link_id,))
        deleted = cursor.rowcount > 0

        conn.commit()
        conn.close()

        return deleted

    def update_link_strength(self, link_id: str, new_strength: float) -> bool:
        """Update link strength"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE links SET strength = ?, updated_at = ? WHERE id = ?
        """, (new_strength, datetime.utcnow().isoformat(), link_id))

        updated = cursor.rowcount > 0
        conn.commit()
        conn.close()

        return updated

    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Total entries by type
        cursor.execute("""
            SELECT knowledge_type, COUNT(*) as count
            FROM knowledge WHERE is_archived = 0
            GROUP BY knowledge_type
        """)
        by_type = {row["knowledge_type"]: row["count"] for row in cursor.fetchall()}

        # Total entries
        cursor.execute("SELECT COUNT(*) as total FROM knowledge WHERE is_archived = 0")
        total = cursor.fetchone()["total"]

        # Total links
        cursor.execute("SELECT COUNT(*) as total FROM links")
        total_links = cursor.fetchone()["total"]

        # Archived entries
        cursor.execute("SELECT COUNT(*) as total FROM knowledge WHERE is_archived = 1")
        archived = cursor.fetchone()["total"]

        # Archive versions
        cursor.execute("SELECT COUNT(*) as total FROM knowledge_archive")
        archive_versions = cursor.fetchone()["total"]

        conn.close()

        return {
            "total_entries": total,
            "by_type": by_type,
            "total_links": total_links,
            "archived_entries": archived,
            "archive_versions": archive_versions,
            "db_path": str(self.db_path),
        }
