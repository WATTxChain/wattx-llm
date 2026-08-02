"""
GH0ST_B0Y Knowledge Base
Semantic search over curated knowledge for persona context injection
"""

import json
import os
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import numpy as np
from pathlib import Path


@dataclass
class KnowledgeEntry:
    """A single knowledge base entry with embedding"""
    id: str
    category: str
    content: str
    source: str
    source_type: str
    keywords: List[str]
    embedding: List[float]
    date: Optional[str] = None
    context: Optional[str] = None


@dataclass
class SearchResult:
    """Search result with similarity score"""
    entry: KnowledgeEntry
    score: float


class GhostBoyKnowledgeBase:
    """
    Knowledge base for GH0ST_B0Y persona context
    Uses vector embeddings for semantic search
    """

    def __init__(self, data_dir: Optional[str] = None):
        if data_dir is None:
            data_dir = Path(__file__).parent.parent / "knowledge"
        self.data_dir = Path(data_dir)
        self.entries: List[KnowledgeEntry] = []
        self._embedding_model = None

    def load(self) -> None:
        """Load all knowledge base JSON files"""
        self.entries = []

        knowledge_files = [
            "crypto_history.json",
            "privacy_tech.json",
            "blockchain_dev.json",
            "cypherpunk_philosophy.json",
            "ghost_memorial.json"
        ]

        for filename in knowledge_files:
            filepath = self.data_dir / filename
            if filepath.exists():
                try:
                    with open(filepath, 'r') as f:
                        data = json.load(f)

                    for entry_data in data.get('entries', []):
                        if entry_data.get('embedding'):
                            entry = KnowledgeEntry(
                                id=entry_data['id'],
                                category=entry_data['category'],
                                content=entry_data['content'],
                                source=entry_data['source'],
                                source_type=entry_data['sourceType'],
                                keywords=entry_data.get('keywords', []),
                                embedding=entry_data['embedding'],
                                date=entry_data.get('date'),
                                context=entry_data.get('context')
                            )
                            self.entries.append(entry)
                except Exception as e:
                    print(f"Failed to load {filename}: {e}")

        print(f"Loaded {len(self.entries)} knowledge entries")

    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """Calculate cosine similarity between two vectors"""
        a_arr = np.array(a)
        b_arr = np.array(b)

        dot_product = np.dot(a_arr, b_arr)
        norm_a = np.linalg.norm(a_arr)
        norm_b = np.linalg.norm(b_arr)

        if norm_a == 0 or norm_b == 0:
            return 0.0

        return float(dot_product / (norm_a * norm_b))

    async def get_embedding(self, text: str) -> List[float]:
        """
        Get embedding for text using local model or API
        Override this method for different embedding backends
        """
        # Default: use sentence-transformers if available
        try:
            from sentence_transformers import SentenceTransformer

            if self._embedding_model is None:
                self._embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

            embedding = self._embedding_model.encode(text)
            return embedding.tolist()
        except ImportError:
            # Fallback: simple TF-IDF-like approach
            return self._simple_embedding(text)

    def _simple_embedding(self, text: str) -> List[float]:
        """Simple fallback embedding using word hashing"""
        # This is a basic fallback - use real embeddings in production
        import hashlib

        words = text.lower().split()
        embedding = [0.0] * 384  # Match MiniLM dimension

        for word in words:
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            for i in range(384):
                embedding[i] += ((h >> i) & 1) * 0.1

        # Normalize
        norm = sum(x*x for x in embedding) ** 0.5
        if norm > 0:
            embedding = [x / norm for x in embedding]

        return embedding

    async def search(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.3,
        category_filter: Optional[str] = None
    ) -> List[SearchResult]:
        """
        Search knowledge base using semantic similarity

        Args:
            query: Search query text
            top_k: Maximum number of results
            min_score: Minimum similarity score threshold
            category_filter: Optional category to filter by

        Returns:
            List of SearchResult objects sorted by score
        """
        if not self.entries:
            self.load()

        if not self.entries:
            return []

        query_embedding = await self.get_embedding(query)

        results = []
        for entry in self.entries:
            if category_filter and entry.category != category_filter:
                continue

            score = self._cosine_similarity(query_embedding, entry.embedding)
            if score >= min_score:
                results.append(SearchResult(entry=entry, score=score))

        # Sort by score descending
        results.sort(key=lambda x: x.score, reverse=True)

        return results[:top_k]

    def format_context(self, results: List[SearchResult]) -> str:
        """Format search results as context for the persona prompt"""
        if not results:
            return ""

        formatted = []
        for result in results:
            entry = result.entry
            text = entry.content

            if entry.date:
                text += f" ({entry.date})"
            if entry.context:
                text += f" [{entry.context}]"

            formatted.append(text)

        return "\n\n".join(formatted)

    async def get_relevant_context(
        self,
        query: str,
        max_tokens: int = 2000
    ) -> str:
        """
        Get relevant knowledge context for a query, respecting token limits

        Args:
            query: User query
            max_tokens: Approximate max tokens (chars / 4)

        Returns:
            Formatted context string
        """
        results = await self.search(query, top_k=10, min_score=0.25)

        context_parts = []
        total_chars = 0
        max_chars = max_tokens * 4  # Rough char to token estimate

        for result in results:
            entry_text = result.entry.content
            if result.entry.date:
                entry_text += f" ({result.entry.date})"

            if total_chars + len(entry_text) > max_chars:
                break

            context_parts.append(entry_text)
            total_chars += len(entry_text)

        return "\n\n".join(context_parts)


# Global instance
_knowledge_base: Optional[GhostBoyKnowledgeBase] = None


def get_knowledge_base() -> GhostBoyKnowledgeBase:
    """Get or create the global knowledge base instance"""
    global _knowledge_base
    if _knowledge_base is None:
        _knowledge_base = GhostBoyKnowledgeBase()
        _knowledge_base.load()
    return _knowledge_base
