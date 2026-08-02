"""
GH0ST_B0Y Response Generator
============================
Generates responses with persona and knowledge context

Integrates:
- Persona prompts for consistent voice
- Knowledge base for context injection
- Local LLM or API backends
"""

import asyncio
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
import logging

from ..prompts.ghost_boy import (
    GHOST_BOY_PERSONA_PROMPT,
    GHOST_BOY_CODING_PROMPT,
    GHOST_BOY_RESEARCH_PROMPT
)
from .knowledge_base import get_knowledge_base, GhostBoyKnowledgeBase

logger = logging.getLogger("GH0ST_B0Y.ResponseGenerator")


class ResponseMode(Enum):
    """Response generation modes"""
    GENERAL = "general"       # General conversation
    CODING = "coding"         # Code generation focus
    RESEARCH = "research"     # Research and analysis


@dataclass
class Message:
    """Chat message"""
    role: str  # "user", "assistant", "system"
    content: str


@dataclass
class GenerationConfig:
    """Configuration for response generation"""
    temperature: float = 0.7
    max_tokens: int = 2048
    top_p: float = 0.9
    repeat_penalty: float = 1.1
    mode: ResponseMode = ResponseMode.GENERAL
    use_knowledge_base: bool = True
    knowledge_top_k: int = 5
    knowledge_min_score: float = 0.3


@dataclass
class GeneratedResponse:
    """Generated response with metadata"""
    text: str
    mode: ResponseMode
    knowledge_used: bool = False
    knowledge_sources: List[str] = None
    tokens_generated: int = 0
    generation_time: float = 0.0

    def __post_init__(self):
        if self.knowledge_sources is None:
            self.knowledge_sources = []


class GhostBoyResponseGenerator:
    """
    Response generator with GH0ST_B0Y persona

    Features:
    - Consistent personality across responses
    - Knowledge base context injection
    - Multiple response modes (general, coding, research)
    - Flexible backend support (local LLM, API)
    """

    def __init__(
        self,
        llm_backend: Optional[Any] = None,
        knowledge_base: Optional[GhostBoyKnowledgeBase] = None
    ):
        """
        Initialize the response generator

        Args:
            llm_backend: LLM backend for generation (must have generate() method)
            knowledge_base: Optional custom knowledge base
        """
        self.llm_backend = llm_backend
        self.knowledge_base = knowledge_base or get_knowledge_base()
        self._system_prompt_cache = {}

    def _get_system_prompt(self, mode: ResponseMode) -> str:
        """Get the appropriate system prompt for the mode"""
        if mode in self._system_prompt_cache:
            return self._system_prompt_cache[mode]

        if mode == ResponseMode.CODING:
            prompt = f"{GHOST_BOY_PERSONA_PROMPT}\n\n{GHOST_BOY_CODING_PROMPT}"
        elif mode == ResponseMode.RESEARCH:
            prompt = f"{GHOST_BOY_PERSONA_PROMPT}\n\n{GHOST_BOY_RESEARCH_PROMPT}"
        else:
            prompt = GHOST_BOY_PERSONA_PROMPT

        self._system_prompt_cache[mode] = prompt
        return prompt

    async def generate(
        self,
        messages: List[Message],
        config: Optional[GenerationConfig] = None
    ) -> GeneratedResponse:
        """
        Generate a response with persona and context

        Args:
            messages: Conversation history
            config: Generation configuration

        Returns:
            GeneratedResponse with text and metadata
        """
        config = config or GenerationConfig()
        import time
        start_time = time.time()

        # Get the latest user message for context retrieval
        user_message = None
        for msg in reversed(messages):
            if msg.role == "user":
                user_message = msg.content
                break

        # Get knowledge context if enabled
        knowledge_context = ""
        knowledge_sources = []

        if config.use_knowledge_base and user_message:
            try:
                results = await self.knowledge_base.search(
                    user_message,
                    top_k=config.knowledge_top_k,
                    min_score=config.knowledge_min_score
                )

                if results:
                    knowledge_context = self.knowledge_base.format_context(results)
                    knowledge_sources = [r.entry.id for r in results]
                    logger.info(f"Found {len(results)} knowledge entries for context")

            except Exception as e:
                logger.warning(f"Knowledge base search failed: {e}")

        # Build the full prompt
        system_prompt = self._get_system_prompt(config.mode)

        if knowledge_context:
            system_prompt += f"\n\n**RELEVANT KNOWLEDGE:**\n{knowledge_context}"

        # Format messages for the LLM
        formatted_messages = [
            {"role": "system", "content": system_prompt}
        ]

        for msg in messages:
            formatted_messages.append({
                "role": msg.role,
                "content": msg.content
            })

        # Generate response
        if self.llm_backend:
            response_text = await self._generate_with_backend(
                formatted_messages,
                config
            )
        else:
            # Fallback: return a placeholder
            response_text = self._generate_placeholder(messages[-1].content if messages else "")

        generation_time = time.time() - start_time

        return GeneratedResponse(
            text=response_text,
            mode=config.mode,
            knowledge_used=bool(knowledge_context),
            knowledge_sources=knowledge_sources,
            generation_time=generation_time
        )

    async def _generate_with_backend(
        self,
        messages: List[Dict[str, str]],
        config: GenerationConfig
    ) -> str:
        """Generate response using the configured LLM backend"""
        try:
            # Build prompt from messages
            prompt = self._format_prompt(messages)

            # Call backend
            if hasattr(self.llm_backend, 'generate'):
                result = self.llm_backend.generate(
                    prompt=prompt,
                    max_tokens=config.max_tokens,
                    temperature=config.temperature,
                    top_p=config.top_p,
                    repeat_penalty=config.repeat_penalty
                )

                if isinstance(result, dict):
                    return result.get('text', result.get('response', str(result)))
                return str(result)

            elif hasattr(self.llm_backend, '__call__'):
                return await self.llm_backend(prompt, config)

            else:
                logger.error("LLM backend doesn't have generate() method")
                return "Error: LLM backend not properly configured"

        except Exception as e:
            logger.error(f"Generation failed: {e}")
            return f"Error generating response: {e}"

    def _format_prompt(self, messages: List[Dict[str, str]]) -> str:
        """Format messages into a prompt string for the LLM"""
        parts = []

        for msg in messages:
            role = msg["role"]
            content = msg["content"]

            if role == "system":
                parts.append(f"<|system|>\n{content}\n</s>")
            elif role == "user":
                parts.append(f"<|user|>\n{content}\n</s>")
            elif role == "assistant":
                parts.append(f"<|assistant|>\n{content}\n</s>")

        # Add prompt for assistant response
        parts.append("<|assistant|>\n")

        return "\n".join(parts)

    def _generate_placeholder(self, query: str) -> str:
        """Generate a placeholder response when no LLM is available"""
        return (
            "GH0ST_B0Y is running in placeholder mode (no LLM backend configured). "
            f"Your query: '{query[:100]}...' would be processed with the persona "
            "and knowledge base context. To enable full responses, configure an "
            "LLM backend (local llama.cpp model or API)."
        )

    async def generate_code(
        self,
        prompt: str,
        language: Optional[str] = None,
        context: Optional[str] = None
    ) -> GeneratedResponse:
        """
        Generate code with coding-focused persona

        Args:
            prompt: Code generation prompt
            language: Target programming language
            context: Additional context (existing code, requirements)

        Returns:
            GeneratedResponse with generated code
        """
        full_prompt = prompt
        if language:
            full_prompt = f"[Language: {language}]\n{prompt}"
        if context:
            full_prompt = f"Context:\n{context}\n\nRequest:\n{full_prompt}"

        messages = [Message(role="user", content=full_prompt)]
        config = GenerationConfig(
            mode=ResponseMode.CODING,
            temperature=0.3,  # Lower temp for more deterministic code
            max_tokens=4096   # Longer for code
        )

        return await self.generate(messages, config)

    async def chat(
        self,
        message: str,
        history: Optional[List[Message]] = None
    ) -> GeneratedResponse:
        """
        Simple chat interface

        Args:
            message: User message
            history: Optional conversation history

        Returns:
            GeneratedResponse
        """
        messages = list(history) if history else []
        messages.append(Message(role="user", content=message))

        return await self.generate(messages)


# Convenience function
def create_response_generator(
    llm_backend: Optional[Any] = None
) -> GhostBoyResponseGenerator:
    """Create a response generator with the global knowledge base"""
    return GhostBoyResponseGenerator(llm_backend=llm_backend)
