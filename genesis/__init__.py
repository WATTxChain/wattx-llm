"""
GENESIS - Self-Sufficient LLM Cognitive Core
Decentralized Self-Building AI Infrastructure

The seven instincts:
1. BUILD    - Every interaction creates something reusable
2. STORE    - Nothing computed is ever lost
3. ORGANIZE - Everything has a place in the knowledge graph
4. LINK     - Every piece connects to related pieces
5. BACKUP   - Critical data exists in 3+ locations
6. ARCHIVE  - Old versions are preserved, not deleted
7. SHARE    - Knowledge flows to where it's needed
"""

__version__ = "0.1.0"
__author__ = "WATTxLLM"

from genesis.core.models import (
    Knowledge,
    Instruction,
    CodeEntry,
    KnowledgeType,
    LinkType,
)
from genesis.core.instincts import InstinctiveOperation
from genesis.library.knowledge_library import KnowledgeLibrary
from genesis.library.knowledge_graph import KnowledgeGraph

__all__ = [
    "Knowledge",
    "Instruction",
    "CodeEntry",
    "KnowledgeType",
    "LinkType",
    "InstinctiveOperation",
    "KnowledgeLibrary",
    "KnowledgeGraph",
]
