"""
GH0ST_B0Y Persona Module
Personality, knowledge base, and response generation for the decentralized LLM oracle

In Memory of GHOST - April 7, 2025
"""

from .prompts.ghost_boy import (
    GHOST_BOY_PERSONA_PROMPT,
    GHOST_BOY_CODING_PROMPT,
    GHOST_BOY_RESEARCH_PROMPT
)

from .lib.knowledge_base import (
    GhostBoyKnowledgeBase,
    KnowledgeEntry,
    SearchResult,
    get_knowledge_base
)

from .lib.response_generator import (
    GhostBoyResponseGenerator,
    ResponseMode,
    Message,
    GenerationConfig,
    GeneratedResponse,
    create_response_generator
)

__all__ = [
    # Prompts
    'GHOST_BOY_PERSONA_PROMPT',
    'GHOST_BOY_CODING_PROMPT',
    'GHOST_BOY_RESEARCH_PROMPT',
    # Knowledge Base
    'GhostBoyKnowledgeBase',
    'KnowledgeEntry',
    'SearchResult',
    'get_knowledge_base',
    # Response Generator
    'GhostBoyResponseGenerator',
    'ResponseMode',
    'Message',
    'GenerationConfig',
    'GeneratedResponse',
    'create_response_generator'
]
