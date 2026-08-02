"""
Knowledge Graph - The LINK instinct implementation

The Knowledge Graph connects all knowledge entries through typed relationships,
enabling traversal, discovery, and reasoning across the knowledge base.
"""

import logging
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
import heapq

from genesis.core.models import (
    Knowledge,
    KnowledgeType,
    KnowledgeLink,
    LinkType,
)
from genesis.library.storage_backend import StorageBackend, SQLiteBackend

logger = logging.getLogger(__name__)


class KnowledgeGraph:
    """
    Knowledge Graph - implements the LINK instinct.

    Provides:
    - Link creation and management
    - Graph traversal and querying
    - Relationship discovery
    - Path finding between concepts
    - Clustering and community detection
    """

    # Minimum strength for a link to be considered valid
    MIN_LINK_STRENGTH = 0.1

    # Maximum hops for traversal queries
    MAX_TRAVERSAL_HOPS = 5

    def __init__(self, storage: Optional[StorageBackend] = None, genesis_home: str = None):
        self.storage = storage or SQLiteBackend(genesis_home=genesis_home)

        # In-memory cache for fast traversal
        self._adjacency_cache: Dict[str, List[KnowledgeLink]] = {}
        self._reverse_adjacency_cache: Dict[str, List[KnowledgeLink]] = {}
        self._cache_valid = False

    # ==================== LINK Creation ====================

    def link(
        self,
        source_id: str,
        target_id: str,
        link_type: LinkType,
        strength: float = 0.5,
        evidence: List[str] = None,
    ) -> str:
        """
        Create a link between two knowledge entries (LINK instinct).

        Args:
            source_id: ID of the source entry
            target_id: ID of the target entry
            link_type: Type of relationship
            strength: Strength of the link (0.0 to 1.0)
            evidence: Supporting evidence for the link

        Returns:
            The link ID
        """
        link = KnowledgeLink(
            source_id=source_id,
            target_id=target_id,
            link_type=link_type,
            strength=strength,
            evidence=evidence or [],
        )

        link_id = self.storage.store_link(link)
        self._invalidate_cache()

        logger.debug(f"Created link: {source_id} --[{link_type.value}]--> {target_id}")

        return link_id

    def link_bidirectional(
        self,
        id1: str,
        id2: str,
        link_type: LinkType,
        strength: float = 0.5,
        evidence: List[str] = None,
    ) -> Tuple[str, str]:
        """Create bidirectional link between two entries"""
        link1_id = self.link(id1, id2, link_type, strength, evidence)
        link2_id = self.link(id2, id1, link_type, strength, evidence)
        return link1_id, link2_id

    def auto_link(self, entry: Knowledge, library) -> List[str]:
        """
        Automatically discover and create links for an entry.

        Uses content analysis and semantic similarity to find
        related entries and create appropriate links.
        """
        created_links = []

        # Get all entries of the same type
        same_type_entries = library.list_by_type(entry.knowledge_type, limit=500)

        for other in same_type_entries:
            if other.id == entry.id:
                continue

            # Check for various relationships
            relationships = self._analyze_relationship(entry, other)

            for link_type, strength, evidence in relationships:
                if strength >= self.MIN_LINK_STRENGTH:
                    link_id = self.link(
                        entry.id,
                        other.id,
                        link_type,
                        strength,
                        [evidence],
                    )
                    created_links.append(link_id)

        # Link to entries that share tags
        for tag in entry.tags:
            tagged_entries = library.search(tag, limit=50)
            for other in tagged_entries:
                if other.id != entry.id:
                    # Check if link already exists
                    existing = self.get_link(entry.id, other.id)
                    if not existing:
                        link_id = self.link(
                            entry.id,
                            other.id,
                            LinkType.RELATED_TO,
                            0.3,
                            [f"Shared tag: {tag}"],
                        )
                        created_links.append(link_id)

        logger.info(f"Auto-linked entry {entry.id}: created {len(created_links)} links")
        return created_links

    def _analyze_relationship(
        self,
        entry1: Knowledge,
        entry2: Knowledge,
    ) -> List[Tuple[LinkType, float, str]]:
        """
        Analyze the relationship between two entries.

        Returns list of (link_type, strength, evidence) tuples.
        """
        relationships = []

        # Check for shared words (simple similarity)
        words1 = set(entry1.content.lower().split())
        words2 = set(entry2.content.lower().split())
        overlap = len(words1 & words2)
        union = len(words1 | words2)

        if union > 0:
            jaccard = overlap / union
            if jaccard > 0.3:
                relationships.append((
                    LinkType.SIMILAR_TO,
                    jaccard,
                    f"Content similarity: {jaccard:.2f}",
                ))

        # Check for dependency patterns in code
        if entry1.knowledge_type == KnowledgeType.CODE:
            if entry2.title and entry2.title in entry1.content:
                relationships.append((
                    LinkType.DEPENDS_ON,
                    0.8,
                    f"Uses {entry2.title}",
                ))

        # Check for hierarchical relationships via tags
        if any(tag.startswith("domain:") for tag in entry1.tags):
            for tag in entry1.tags:
                if tag.startswith("domain:") and tag in entry2.tags:
                    relationships.append((
                        LinkType.RELATED_TO,
                        0.5,
                        f"Same domain: {tag}",
                    ))

        return relationships

    # ==================== Link Retrieval ====================

    def get_links(
        self,
        entry_id: str,
        direction: str = "both",
        link_type: Optional[LinkType] = None,
        min_strength: float = 0.0,
    ) -> List[KnowledgeLink]:
        """Get all links for an entry"""
        links = self.storage.get_links(entry_id, direction, link_type)
        return [l for l in links if l.strength >= min_strength]

    def get_link(self, source_id: str, target_id: str) -> Optional[KnowledgeLink]:
        """Get a specific link between two entries"""
        links = self.storage.get_links(source_id, direction="outgoing")
        for link in links:
            if link.target_id == target_id:
                return link
        return None

    def get_neighbors(
        self,
        entry_id: str,
        link_type: Optional[LinkType] = None,
        min_strength: float = 0.0,
    ) -> List[str]:
        """Get IDs of neighboring entries"""
        links = self.get_links(entry_id, "both", link_type, min_strength)
        neighbors = set()

        for link in links:
            if link.source_id == entry_id:
                neighbors.add(link.target_id)
            else:
                neighbors.add(link.source_id)

        return list(neighbors)

    # ==================== Link Modification ====================

    def strengthen(self, source_id: str, target_id: str, evidence: str, amount: float = 0.1):
        """Strengthen a link with new evidence"""
        link = self.get_link(source_id, target_id)
        if link:
            link.strengthen(evidence, amount)
            self.storage.store_link(link)
            self._invalidate_cache()

    def weaken(self, source_id: str, target_id: str, reason: str, amount: float = 0.1):
        """Weaken a link"""
        link = self.get_link(source_id, target_id)
        if link:
            link.weaken(reason, amount)
            if link.strength < self.MIN_LINK_STRENGTH:
                self.storage.delete_link(link.id)
            else:
                self.storage.store_link(link)
            self._invalidate_cache()

    def delete_link(self, source_id: str, target_id: str) -> bool:
        """Delete a link between two entries"""
        link = self.get_link(source_id, target_id)
        if link:
            self.storage.delete_link(link.id)
            self._invalidate_cache()
            return True
        return False

    # ==================== Graph Traversal ====================

    def traverse(
        self,
        start_id: str,
        max_hops: int = 3,
        link_type: Optional[LinkType] = None,
        min_strength: float = 0.3,
        direction: str = "both",
    ) -> Dict[str, Tuple[int, float]]:
        """
        Traverse the graph from a starting node.

        Returns dict mapping node_id -> (hop_count, cumulative_strength)
        """
        if max_hops > self.MAX_TRAVERSAL_HOPS:
            max_hops = self.MAX_TRAVERSAL_HOPS

        visited = {start_id: (0, 1.0)}
        frontier = [(start_id, 0, 1.0)]  # (node_id, hops, strength)

        while frontier:
            current_id, hops, strength = frontier.pop(0)

            if hops >= max_hops:
                continue

            links = self.get_links(current_id, direction, link_type, min_strength)

            for link in links:
                # Get the other node
                next_id = link.target_id if link.source_id == current_id else link.source_id

                if next_id not in visited:
                    cumulative_strength = strength * link.strength
                    visited[next_id] = (hops + 1, cumulative_strength)
                    frontier.append((next_id, hops + 1, cumulative_strength))

        return visited

    def find_path(
        self,
        start_id: str,
        end_id: str,
        max_hops: int = 5,
        link_type: Optional[LinkType] = None,
    ) -> Optional[List[str]]:
        """
        Find the shortest path between two nodes.

        Returns list of node IDs forming the path, or None if no path exists.
        """
        if start_id == end_id:
            return [start_id]

        # BFS for shortest path
        visited = {start_id}
        queue = [(start_id, [start_id])]

        while queue:
            current_id, path = queue.pop(0)

            if len(path) > max_hops:
                continue

            neighbors = self.get_neighbors(current_id, link_type)

            for neighbor_id in neighbors:
                if neighbor_id == end_id:
                    return path + [neighbor_id]

                if neighbor_id not in visited:
                    visited.add(neighbor_id)
                    queue.append((neighbor_id, path + [neighbor_id]))

        return None

    def find_common_neighbors(self, id1: str, id2: str) -> List[str]:
        """Find nodes that are neighbors of both entries"""
        neighbors1 = set(self.get_neighbors(id1))
        neighbors2 = set(self.get_neighbors(id2))
        return list(neighbors1 & neighbors2)

    # ==================== Graph Analysis ====================

    def get_most_connected(self, limit: int = 10) -> List[Tuple[str, int]]:
        """Get the most connected nodes (highest degree)"""
        degree_count = defaultdict(int)

        # Get all entries and count their links
        stats = self.storage.get_stats()
        all_entries = self.storage.list_all(limit=stats.get("total_entries", 1000))

        for entry in all_entries:
            links = self.get_links(entry.id)
            degree_count[entry.id] = len(links)

        # Sort by degree
        sorted_nodes = sorted(degree_count.items(), key=lambda x: x[1], reverse=True)
        return sorted_nodes[:limit]

    def get_isolated_nodes(self) -> List[str]:
        """Find nodes with no links"""
        isolated = []
        stats = self.storage.get_stats()
        all_entries = self.storage.list_all(limit=stats.get("total_entries", 1000))

        for entry in all_entries:
            links = self.get_links(entry.id)
            if not links:
                isolated.append(entry.id)

        return isolated

    def find_weak_links(self, threshold: float = 0.3) -> List[KnowledgeLink]:
        """Find links below strength threshold"""
        weak_links = []
        stats = self.storage.get_stats()
        all_entries = self.storage.list_all(limit=stats.get("total_entries", 1000))

        seen_links = set()
        for entry in all_entries:
            links = self.get_links(entry.id)
            for link in links:
                if link.id not in seen_links and link.strength < threshold:
                    weak_links.append(link)
                    seen_links.add(link.id)

        return weak_links

    def get_clusters(self, min_strength: float = 0.5) -> List[Set[str]]:
        """
        Find clusters of strongly connected nodes.

        Uses simple connected component analysis on strong links.
        """
        stats = self.storage.get_stats()
        all_entries = self.storage.list_all(limit=stats.get("total_entries", 1000))

        # Build adjacency list with strong links only
        adjacency = defaultdict(set)
        for entry in all_entries:
            links = self.get_links(entry.id, min_strength=min_strength)
            for link in links:
                other_id = link.target_id if link.source_id == entry.id else link.source_id
                adjacency[entry.id].add(other_id)
                adjacency[other_id].add(entry.id)

        # Find connected components
        visited = set()
        clusters = []

        def dfs(node_id, cluster):
            if node_id in visited:
                return
            visited.add(node_id)
            cluster.add(node_id)
            for neighbor in adjacency[node_id]:
                dfs(neighbor, cluster)

        for entry in all_entries:
            if entry.id not in visited:
                cluster = set()
                dfs(entry.id, cluster)
                if len(cluster) > 1:  # Only include non-singleton clusters
                    clusters.append(cluster)

        return clusters

    # ==================== Semantic Queries ====================

    def find_related(
        self,
        query: str,
        library,
        max_results: int = 10,
    ) -> List[Knowledge]:
        """
        Find entries related to a query string.

        Combines text search with graph traversal.
        """
        # First, find entries matching the query
        matches = library.search(query, limit=5)

        if not matches:
            return []

        # Traverse from each match
        related_scores = defaultdict(float)

        for match in matches:
            traversal = self.traverse(match.id, max_hops=2)
            for node_id, (hops, strength) in traversal.items():
                if node_id != match.id:
                    # Score based on proximity and connection strength
                    score = strength / (hops + 1)
                    related_scores[node_id] = max(related_scores[node_id], score)

        # Get top related entries
        sorted_related = sorted(related_scores.items(), key=lambda x: x[1], reverse=True)
        result = []

        for node_id, score in sorted_related[:max_results]:
            entry = library.retrieve(node_id)
            if entry:
                result.append(entry)

        return result

    # ==================== Maintenance ====================

    def prune_weak_links(self, threshold: float = 0.1) -> int:
        """Remove links below strength threshold"""
        weak_links = self.find_weak_links(threshold)
        for link in weak_links:
            self.storage.delete_link(link.id)
        self._invalidate_cache()
        return len(weak_links)

    def _invalidate_cache(self):
        """Invalidate the in-memory cache"""
        self._cache_valid = False
        self._adjacency_cache.clear()
        self._reverse_adjacency_cache.clear()

    def _build_cache(self):
        """Build in-memory cache for fast traversal"""
        if self._cache_valid:
            return

        self._adjacency_cache.clear()
        self._reverse_adjacency_cache.clear()

        stats = self.storage.get_stats()
        all_entries = self.storage.list_all(limit=stats.get("total_entries", 10000))

        for entry in all_entries:
            links = self.get_links(entry.id, direction="outgoing")
            self._adjacency_cache[entry.id] = links

            for link in links:
                if link.target_id not in self._reverse_adjacency_cache:
                    self._reverse_adjacency_cache[link.target_id] = []
                self._reverse_adjacency_cache[link.target_id].append(link)

        self._cache_valid = True

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get graph statistics"""
        storage_stats = self.storage.get_stats()
        clusters = self.get_clusters()

        return {
            "total_nodes": storage_stats["total_entries"],
            "total_links": storage_stats["total_links"],
            "cluster_count": len(clusters),
            "largest_cluster_size": max(len(c) for c in clusters) if clusters else 0,
            "isolated_nodes": len(self.get_isolated_nodes()),
            "avg_links_per_node": (
                storage_stats["total_links"] / storage_stats["total_entries"]
                if storage_stats["total_entries"] > 0
                else 0
            ),
        }
