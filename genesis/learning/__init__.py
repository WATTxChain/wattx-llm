"""
Genesis Learning - Self-Building and Continuous Learning Systems

This module contains:
- SelfBuildingEngine: Autonomous code generation and improvement
- ParasiticLearner: Learning from external LLM APIs
- LibraryBuilder: Continuous library building daemon
- KnowledgeExtractor: Extract knowledge from various sources
"""

from genesis.learning.self_builder import SelfBuildingEngine
from genesis.learning.parasitic_learner import ParasiticLearner
from genesis.learning.knowledge_extractor import KnowledgeExtractor

__all__ = [
    "SelfBuildingEngine",
    "ParasiticLearner",
    "KnowledgeExtractor",
]
