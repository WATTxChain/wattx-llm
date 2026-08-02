"""
Genesis Library System - The knowledge storage and organization layer

The Library system implements the core storage instincts:
- STORE: Persist all knowledge
- ORGANIZE: Categorize and classify
- LINK: Connect related knowledge
- BACKUP: Ensure redundancy
- ARCHIVE: Preserve versions
"""

from genesis.library.knowledge_library import KnowledgeLibrary
from genesis.library.knowledge_graph import KnowledgeGraph
from genesis.library.storage_backend import StorageBackend, SQLiteBackend

__all__ = [
    "KnowledgeLibrary",
    "KnowledgeGraph",
    "StorageBackend",
    "SQLiteBackend",
]
