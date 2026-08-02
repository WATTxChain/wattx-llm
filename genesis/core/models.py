"""
Genesis Core Models - Fundamental data structures for the cognitive core

These models represent the atomic units of knowledge that GENESIS stores,
organizes, links, and learns from.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4


class KnowledgeType(Enum):
    """Types of knowledge entries in the library"""
    INSTRUCTION = "instruction"      # How to do things
    CODE = "code"                    # Reusable implementations
    FACT = "fact"                    # Verified factual knowledge
    EMBEDDING = "embedding"          # Vector representations
    PROCEDURE = "procedure"          # Step-by-step processes
    ENTITY = "entity"                # Named entities
    RELATION = "relation"            # Entity relationships
    PATTERN = "pattern"              # Recognized patterns
    REASONING = "reasoning"          # Reasoning chains


class LinkType(Enum):
    """Types of links in the knowledge graph"""
    IS_PART_OF = "is_part_of"        # Hierarchical containment
    USED_WITH = "used_with"          # Co-occurrence relationship
    SIMILAR_TO = "similar_to"        # Semantic similarity
    DEPENDS_ON = "depends_on"        # Dependency relationship
    IMPLEMENTS = "implements"         # Implementation relationship
    DERIVED_FROM = "derived_from"    # Source derivation
    CONTRADICTS = "contradicts"      # Conflicting information
    SUPPORTS = "supports"            # Supporting evidence
    PREREQUISITE = "prerequisite"    # Required before
    SUPERSEDES = "supersedes"        # Replaces older version
    RELATED_TO = "related_to"        # General relationship


class ConfidenceLevel(Enum):
    """Confidence levels for knowledge entries"""
    VERIFIED = 1.0          # Multiple sources confirm
    HIGH = 0.8              # Single reliable source
    MEDIUM = 0.6            # Inferred or derived
    LOW = 0.4               # Uncertain
    UNVERIFIED = 0.2        # Not yet verified


@dataclass
class KnowledgeLink:
    """A link between two knowledge entries in the graph"""
    source_id: str
    target_id: str
    link_type: LinkType
    strength: float = 0.5           # 0.0 to 1.0
    evidence: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def id(self) -> str:
        """Generate unique link ID"""
        return hashlib.sha256(
            f"{self.source_id}:{self.target_id}:{self.link_type.value}".encode()
        ).hexdigest()[:16]

    def strengthen(self, new_evidence: str, amount: float = 0.1):
        """Strengthen the link with new evidence"""
        self.evidence.append(new_evidence)
        self.strength = min(1.0, self.strength + amount)
        self.updated_at = datetime.utcnow().isoformat()

    def weaken(self, reason: str, amount: float = 0.1):
        """Weaken the link"""
        self.evidence.append(f"[WEAKENED] {reason}")
        self.strength = max(0.0, self.strength - amount)
        self.updated_at = datetime.utcnow().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "link_type": self.link_type.value,
            "strength": self.strength,
            "evidence": self.evidence,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeLink":
        return cls(
            source_id=data["source_id"],
            target_id=data["target_id"],
            link_type=LinkType(data["link_type"]),
            strength=data.get("strength", 0.5),
            evidence=data.get("evidence", []),
            created_at=data.get("created_at", datetime.utcnow().isoformat()),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat()),
        )


@dataclass
class Knowledge:
    """
    Base knowledge entry - the atomic unit of the GENESIS library.

    Every piece of knowledge has:
    - Unique ID (content-addressable hash)
    - Type classification
    - Content (the actual knowledge)
    - Metadata (source, confidence, timestamps)
    - Links to related knowledge
    """

    content: str
    knowledge_type: KnowledgeType
    title: str = ""
    description: str = ""
    source: str = "unknown"               # Where did this come from?
    confidence: float = 0.5               # How confident are we?
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    version: int = 1
    is_archived: bool = False
    access_count: int = 0
    last_accessed: Optional[str] = None

    _id: Optional[str] = field(default=None, repr=False)

    @property
    def id(self) -> str:
        """Content-addressable ID based on hash of content"""
        if self._id is None:
            content_hash = hashlib.sha256(self.content.encode()).hexdigest()
            self._id = f"{self.knowledge_type.value[:4]}_{content_hash[:24]}"
        return self._id

    @property
    def content_hash(self) -> str:
        """SHA256 hash of the content"""
        return hashlib.sha256(self.content.encode()).hexdigest()

    @property
    def is_novel(self) -> bool:
        """Check if this knowledge is considered novel (not seen before)"""
        return self.version == 1 and self.access_count == 0

    def record_access(self):
        """Record that this knowledge was accessed"""
        self.access_count += 1
        self.last_accessed = datetime.utcnow().isoformat()

    def update_content(self, new_content: str):
        """Update content and increment version"""
        self.content = new_content
        self._id = None  # Reset ID to regenerate
        self.version += 1
        self.updated_at = datetime.utcnow().isoformat()

    def archive(self):
        """Mark as archived"""
        self.is_archived = True
        self.updated_at = datetime.utcnow().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "knowledge_type": self.knowledge_type.value,
            "title": self.title,
            "description": self.description,
            "source": self.source,
            "confidence": self.confidence,
            "tags": self.tags,
            "metadata": self.metadata,
            "embedding": self.embedding,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "version": self.version,
            "is_archived": self.is_archived,
            "access_count": self.access_count,
            "last_accessed": self.last_accessed,
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Knowledge":
        obj = cls(
            content=data["content"],
            knowledge_type=KnowledgeType(data["knowledge_type"]),
            title=data.get("title", ""),
            description=data.get("description", ""),
            source=data.get("source", "unknown"),
            confidence=data.get("confidence", 0.5),
            tags=data.get("tags", []),
            metadata=data.get("metadata", {}),
            embedding=data.get("embedding"),
            created_at=data.get("created_at", datetime.utcnow().isoformat()),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat()),
            version=data.get("version", 1),
            is_archived=data.get("is_archived", False),
            access_count=data.get("access_count", 0),
            last_accessed=data.get("last_accessed"),
        )
        if "id" in data:
            obj._id = data["id"]
        return obj


@dataclass
class Instruction(Knowledge):
    """
    Instruction entry - HOW to do things.

    Instructions are step-by-step guides, tutorials, and procedures
    that teach GENESIS how to accomplish tasks.
    """

    question: str = ""                    # What question does this answer?
    steps: List[str] = field(default_factory=list)
    prerequisites: List[str] = field(default_factory=list)
    edge_cases: List[str] = field(default_factory=list)
    common_mistakes: List[str] = field(default_factory=list)
    examples: List[Dict[str, str]] = field(default_factory=list)
    domain: str = "general"               # coding, reasoning, math, etc.
    difficulty: str = "intermediate"      # beginner, intermediate, advanced

    def __post_init__(self):
        self.knowledge_type = KnowledgeType.INSTRUCTION
        if not self.title and self.question:
            self.title = self.question

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base.update({
            "question": self.question,
            "steps": self.steps,
            "prerequisites": self.prerequisites,
            "edge_cases": self.edge_cases,
            "common_mistakes": self.common_mistakes,
            "examples": self.examples,
            "domain": self.domain,
            "difficulty": self.difficulty,
        })
        return base

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Instruction":
        return cls(
            content=data["content"],
            knowledge_type=KnowledgeType.INSTRUCTION,
            title=data.get("title", ""),
            description=data.get("description", ""),
            source=data.get("source", "unknown"),
            confidence=data.get("confidence", 0.5),
            tags=data.get("tags", []),
            metadata=data.get("metadata", {}),
            embedding=data.get("embedding"),
            created_at=data.get("created_at", datetime.utcnow().isoformat()),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat()),
            version=data.get("version", 1),
            is_archived=data.get("is_archived", False),
            access_count=data.get("access_count", 0),
            last_accessed=data.get("last_accessed"),
            question=data.get("question", ""),
            steps=data.get("steps", []),
            prerequisites=data.get("prerequisites", []),
            edge_cases=data.get("edge_cases", []),
            common_mistakes=data.get("common_mistakes", []),
            examples=data.get("examples", []),
            domain=data.get("domain", "general"),
            difficulty=data.get("difficulty", "intermediate"),
        )


@dataclass
class CodeEntry(Knowledge):
    """
    Code entry - Reusable code implementations.

    Code entries are verified, tested implementations that can be
    reused across the system.
    """

    language: str = "python"
    function_name: str = ""
    signature: str = ""
    docstring: str = ""
    imports: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    test_cases: List[Dict[str, Any]] = field(default_factory=list)
    is_verified: bool = False
    execution_count: int = 0
    success_rate: float = 0.0

    def __post_init__(self):
        self.knowledge_type = KnowledgeType.CODE
        if not self.title and self.function_name:
            self.title = self.function_name

    def record_execution(self, success: bool):
        """Record a code execution result"""
        self.execution_count += 1
        total_success = self.success_rate * (self.execution_count - 1)
        if success:
            total_success += 1
        self.success_rate = total_success / self.execution_count
        self.updated_at = datetime.utcnow().isoformat()

    def mark_verified(self):
        """Mark code as verified (passed tests)"""
        self.is_verified = True
        self.confidence = max(self.confidence, 0.8)
        self.updated_at = datetime.utcnow().isoformat()

    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base.update({
            "language": self.language,
            "function_name": self.function_name,
            "signature": self.signature,
            "docstring": self.docstring,
            "imports": self.imports,
            "dependencies": self.dependencies,
            "test_cases": self.test_cases,
            "is_verified": self.is_verified,
            "execution_count": self.execution_count,
            "success_rate": self.success_rate,
        })
        return base

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CodeEntry":
        return cls(
            content=data["content"],
            knowledge_type=KnowledgeType.CODE,
            title=data.get("title", ""),
            description=data.get("description", ""),
            source=data.get("source", "unknown"),
            confidence=data.get("confidence", 0.5),
            tags=data.get("tags", []),
            metadata=data.get("metadata", {}),
            embedding=data.get("embedding"),
            created_at=data.get("created_at", datetime.utcnow().isoformat()),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat()),
            version=data.get("version", 1),
            is_archived=data.get("is_archived", False),
            access_count=data.get("access_count", 0),
            last_accessed=data.get("last_accessed"),
            language=data.get("language", "python"),
            function_name=data.get("function_name", ""),
            signature=data.get("signature", ""),
            docstring=data.get("docstring", ""),
            imports=data.get("imports", []),
            dependencies=data.get("dependencies", []),
            test_cases=data.get("test_cases", []),
            is_verified=data.get("is_verified", False),
            execution_count=data.get("execution_count", 0),
            success_rate=data.get("success_rate", 0.0),
        )


@dataclass
class Artifact:
    """
    An artifact created by an instinctive operation.

    Artifacts are the outputs of BUILD instinct - reusable pieces
    that can be stored, organized, linked, and shared.
    """

    id: str = field(default_factory=lambda: str(uuid4())[:12])
    operation_name: str = ""
    input_summary: str = ""
    output_summary: str = ""
    knowledge_entries: List[str] = field(default_factory=list)  # IDs
    value_score: float = 0.0             # How valuable is this artifact?
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    def calculate_value(self, access_count: int, success_rate: float, novelty: float):
        """Calculate the value score of this artifact"""
        # Value based on: usefulness (access), reliability (success), uniqueness (novelty)
        self.value_score = (
            0.4 * min(access_count / 100, 1.0) +  # Cap at 100 accesses
            0.3 * success_rate +
            0.3 * novelty
        )
        return self.value_score

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "operation_name": self.operation_name,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "knowledge_entries": self.knowledge_entries,
            "value_score": self.value_score,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }
