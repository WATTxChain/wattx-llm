"""
Parasitic Learner - Learning from External LLM APIs

GENESIS starts by learning everything it can from existing LLMs.
This is not theft - it's knowledge synthesis.

The Parasitic Learner systematically extracts knowledge from:
- Free tier APIs (OpenAI, Anthropic, Google, etc.)
- Open datasets (Wikipedia, arXiv, GitHub, etc.)
- Open model weights (Llama, Mistral, Qwen, etc.)

The goal: Achieve self-sufficiency by distilling knowledge from
every available source into our own library and model.
"""

import asyncio
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
import random

from genesis.core.models import Knowledge, Instruction, CodeEntry, KnowledgeType
from genesis.core.instincts import CognitiveEngine

logger = logging.getLogger(__name__)


class LLMSource(Enum):
    """Available LLM sources for learning"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    GROQ = "groq"
    TOGETHER = "together"
    HUGGINGFACE = "huggingface"
    MISTRAL = "mistral"
    COHERE = "cohere"
    REPLICATE = "replicate"
    LOCAL = "local"


@dataclass
class LLMConfig:
    """Configuration for an LLM source"""
    source: LLMSource
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: str = ""
    max_tokens: int = 2000
    rate_limit: float = 1.0  # requests per second
    is_available: bool = True


@dataclass
class LearnedKnowledge:
    """Knowledge extracted from an LLM interaction"""
    query: str
    response: str
    source: LLMSource
    knowledge_type: str
    extracted_items: List[Dict[str, Any]]
    is_novel: bool = True
    confidence: float = 0.5
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def id(self) -> str:
        return hashlib.sha256(
            f"{self.query}:{self.response[:100]}".encode()
        ).hexdigest()[:16]


class KnowledgeExtractor:
    """Extract different types of knowledge from LLM responses"""

    @staticmethod
    def extract_instructions(query: str, response: str) -> List[Instruction]:
        """Extract step-by-step instructions from a response"""
        instructions = []

        # Look for numbered lists or step patterns
        lines = response.split('\n')
        steps = []
        current_instruction = ""

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check for numbered steps
            if line[0].isdigit() and ('.' in line[:3] or ')' in line[:3]):
                if current_instruction:
                    steps.append(current_instruction)
                current_instruction = line.lstrip('0123456789.)').strip()
            elif line.startswith(('- ', '* ', '• ')):
                if current_instruction:
                    steps.append(current_instruction)
                current_instruction = line.lstrip('-*• ').strip()
            elif current_instruction:
                current_instruction += " " + line

        if current_instruction:
            steps.append(current_instruction)

        if steps:
            instruction = Instruction(
                content=response,
                question=query,
                steps=steps,
                source="parasitic_learning",
                confidence=0.6,
            )
            instructions.append(instruction)

        return instructions

    @staticmethod
    def extract_code(response: str) -> List[CodeEntry]:
        """Extract code blocks from a response"""
        code_entries = []

        # Find code blocks
        import re
        pattern = r'```(\w*)\n(.*?)```'
        matches = re.findall(pattern, response, re.DOTALL)

        for lang, code in matches:
            if not lang:
                lang = "python"  # Default

            code = code.strip()
            if len(code) > 20:  # Minimum meaningful code
                entry = CodeEntry(
                    content=code,
                    language=lang,
                    source="parasitic_learning",
                    confidence=0.5,
                )
                code_entries.append(entry)

        return code_entries

    @staticmethod
    def extract_facts(response: str) -> List[Knowledge]:
        """Extract factual statements from a response"""
        facts = []

        # Split into sentences and identify factual statements
        sentences = response.replace('\n', ' ').split('.')

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 20 or len(sentence) > 500:
                continue

            # Heuristic: factual statements often don't contain "I", "you", questions
            if '?' in sentence:
                continue
            if sentence.lower().startswith(('i ', 'you ')):
                continue

            # Look for indicators of factual content
            factual_indicators = ['is', 'are', 'was', 'were', 'has', 'have', 'means', 'defined']
            if any(ind in sentence.lower() for ind in factual_indicators):
                fact = Knowledge(
                    content=sentence + ".",
                    knowledge_type=KnowledgeType.FACT,
                    source="parasitic_learning",
                    confidence=0.4,
                )
                facts.append(fact)

        return facts

    @staticmethod
    def extract_reasoning(query: str, response: str) -> List[Knowledge]:
        """Extract reasoning patterns from a response"""
        reasoning = []

        # Look for reasoning indicators
        reasoning_patterns = [
            "because", "therefore", "thus", "hence",
            "since", "as a result", "consequently",
            "this means", "in other words"
        ]

        for pattern in reasoning_patterns:
            if pattern in response.lower():
                # Extract the sentence containing reasoning
                sentences = response.split('.')
                for sent in sentences:
                    if pattern in sent.lower():
                        reasoning_entry = Knowledge(
                            content=sent.strip() + ".",
                            knowledge_type=KnowledgeType.REASONING,
                            source="parasitic_learning",
                            confidence=0.5,
                            metadata={"query": query, "pattern": pattern},
                        )
                        reasoning.append(reasoning_entry)

        return reasoning


class ParasiticLearner:
    """
    Parasitic Learner - Systematically extract knowledge from external LLMs.

    This learner operates by:
    1. Generating learning queries across knowledge domains
    2. Querying available LLM sources
    3. Extracting and storing knowledge from responses
    4. Building our own knowledge base from what we learn

    The goal is SELF-SUFFICIENCY - learning enough to operate without
    external API dependency.
    """

    # Learning query templates
    LEARNING_QUERIES = {
        "instruction": [
            "Explain step-by-step how to {topic}",
            "What are the best practices for {topic}?",
            "What are common mistakes when {topic}?",
            "Give me a detailed tutorial on {topic}",
            "What prerequisites do I need for {topic}?",
        ],
        "code": [
            "Write production-quality Python code for {topic}",
            "Implement {topic} with full error handling",
            "Create a library function for {topic}",
            "Show me an example of {topic} with tests",
        ],
        "knowledge": [
            "What are the key principles of {topic}?",
            "Explain the concept of {topic}",
            "What is the history of {topic}?",
            "Compare and contrast {topic}",
        ],
        "reasoning": [
            "Think through {topic} step by step",
            "What are the edge cases for {topic}?",
            "How would you approach {topic} systematically?",
            "What are the tradeoffs involved in {topic}?",
        ],
    }

    # Topics to learn about
    LEARNING_TOPICS = [
        # Programming
        "async programming in Python",
        "error handling patterns",
        "database optimization",
        "API design",
        "caching strategies",
        "distributed systems",

        # AI/ML
        "transformer architecture",
        "fine-tuning language models",
        "embedding vectors",
        "neural network optimization",
        "attention mechanisms",

        # System Design
        "microservices architecture",
        "message queues",
        "load balancing",
        "consensus algorithms",
        "blockchain fundamentals",

        # Cryptography
        "encryption algorithms",
        "hash functions",
        "digital signatures",
        "zero-knowledge proofs",
    ]

    def __init__(
        self,
        library=None,
        cognitive_engine: Optional[CognitiveEngine] = None,
        configs: Optional[Dict[LLMSource, LLMConfig]] = None,
    ):
        self.library = library
        self.cognitive_engine = cognitive_engine
        self.configs = configs or {}
        self.extractor = KnowledgeExtractor()

        # Track learning progress
        self._queries_made = 0
        self._knowledge_extracted = 0
        self._novel_items = 0

        # Rate limiting
        self._last_request_time: Dict[LLMSource, float] = {}

        # Seen queries (avoid repetition)
        self._seen_queries: set = set()

    def configure_source(self, config: LLMConfig):
        """Configure an LLM source"""
        self.configs[config.source] = config
        logger.info(f"Configured source: {config.source.value}")

    def configure_from_env(self):
        """Configure sources from environment variables"""
        # OpenAI
        if os.getenv("OPENAI_API_KEY"):
            self.configure_source(LLMConfig(
                source=LLMSource.OPENAI,
                api_key=os.getenv("OPENAI_API_KEY"),
                model="gpt-3.5-turbo",
            ))

        # Anthropic
        if os.getenv("ANTHROPIC_API_KEY"):
            self.configure_source(LLMConfig(
                source=LLMSource.ANTHROPIC,
                api_key=os.getenv("ANTHROPIC_API_KEY"),
                model="claude-3-haiku-20240307",
            ))

        # Google (Gemini)
        if os.getenv("GOOGLE_API_KEY"):
            self.configure_source(LLMConfig(
                source=LLMSource.GOOGLE,
                api_key=os.getenv("GOOGLE_API_KEY"),
                model="gemini-pro",
            ))

        # Groq
        if os.getenv("GROQ_API_KEY"):
            self.configure_source(LLMConfig(
                source=LLMSource.GROQ,
                api_key=os.getenv("GROQ_API_KEY"),
                model="mixtral-8x7b-32768",
            ))

    def available_sources(self) -> List[LLMSource]:
        """Get list of available (configured) sources"""
        return [s for s, c in self.configs.items() if c.is_available and c.api_key]

    # ==================== Query Generation ====================

    def generate_learning_queries(self, count: int = 10) -> List[Tuple[str, str]]:
        """
        Generate learning queries.

        Returns list of (query_type, query) tuples.
        """
        queries = []

        for _ in range(count):
            # Pick random topic and query type
            topic = random.choice(self.LEARNING_TOPICS)
            query_type = random.choice(list(self.LEARNING_QUERIES.keys()))
            template = random.choice(self.LEARNING_QUERIES[query_type])

            query = template.format(topic=topic)

            # Skip if we've seen this query
            query_hash = hashlib.sha256(query.encode()).hexdigest()[:16]
            if query_hash in self._seen_queries:
                continue

            self._seen_queries.add(query_hash)
            queries.append((query_type, query))

        return queries

    # ==================== LLM Querying ====================

    async def query_source(self, source: LLMSource, query: str) -> Optional[str]:
        """Query an LLM source and return the response"""
        config = self.configs.get(source)
        if not config or not config.api_key:
            return None

        # Rate limiting
        import time
        now = time.time()
        last_time = self._last_request_time.get(source, 0)
        wait_time = (1 / config.rate_limit) - (now - last_time)
        if wait_time > 0:
            await asyncio.sleep(wait_time)

        self._last_request_time[source] = time.time()

        try:
            if source == LLMSource.OPENAI:
                return await self._query_openai(config, query)
            elif source == LLMSource.ANTHROPIC:
                return await self._query_anthropic(config, query)
            elif source == LLMSource.GOOGLE:
                return await self._query_google(config, query)
            elif source == LLMSource.GROQ:
                return await self._query_groq(config, query)
            else:
                logger.warning(f"Unsupported source: {source}")
                return None

        except Exception as e:
            logger.error(f"Query to {source.value} failed: {e}")
            return None

    async def _query_openai(self, config: LLMConfig, query: str) -> Optional[str]:
        """Query OpenAI API"""
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=config.api_key)

            response = await client.chat.completions.create(
                model=config.model,
                messages=[{"role": "user", "content": query}],
                max_tokens=config.max_tokens,
            )

            return response.choices[0].message.content

        except ImportError:
            logger.warning("openai package not installed")
            return None

    async def _query_anthropic(self, config: LLMConfig, query: str) -> Optional[str]:
        """Query Anthropic API"""
        try:
            import anthropic
            client = anthropic.AsyncAnthropic(api_key=config.api_key)

            response = await client.messages.create(
                model=config.model,
                max_tokens=config.max_tokens,
                messages=[{"role": "user", "content": query}],
            )

            return response.content[0].text

        except ImportError:
            logger.warning("anthropic package not installed")
            return None

    async def _query_google(self, config: LLMConfig, query: str) -> Optional[str]:
        """Query Google Gemini API"""
        try:
            import google.generativeai as genai
            genai.configure(api_key=config.api_key)

            model = genai.GenerativeModel(config.model)
            response = await model.generate_content_async(query)

            return response.text

        except ImportError:
            logger.warning("google-generativeai package not installed")
            return None

    async def _query_groq(self, config: LLMConfig, query: str) -> Optional[str]:
        """Query Groq API"""
        try:
            from groq import AsyncGroq
            client = AsyncGroq(api_key=config.api_key)

            response = await client.chat.completions.create(
                model=config.model,
                messages=[{"role": "user", "content": query}],
                max_tokens=config.max_tokens,
            )

            return response.choices[0].message.content

        except ImportError:
            logger.warning("groq package not installed")
            return None

    # ==================== Knowledge Extraction ====================

    def extract_knowledge(self, query: str, response: str, query_type: str) -> LearnedKnowledge:
        """Extract knowledge from an LLM response"""
        extracted_items = []

        # Extract based on query type
        if query_type == "instruction":
            instructions = self.extractor.extract_instructions(query, response)
            for inst in instructions:
                extracted_items.append({"type": "instruction", "entry": inst})

        elif query_type == "code":
            code_entries = self.extractor.extract_code(response)
            for code in code_entries:
                extracted_items.append({"type": "code", "entry": code})

        # Always try to extract facts and reasoning
        facts = self.extractor.extract_facts(response)
        for fact in facts:
            extracted_items.append({"type": "fact", "entry": fact})

        reasoning = self.extractor.extract_reasoning(query, response)
        for r in reasoning:
            extracted_items.append({"type": "reasoning", "entry": r})

        # Check novelty
        is_novel = self._check_novelty(response)

        return LearnedKnowledge(
            query=query,
            response=response,
            source=LLMSource.OPENAI,  # Will be set by caller
            knowledge_type=query_type,
            extracted_items=extracted_items,
            is_novel=is_novel,
            confidence=0.6 if is_novel else 0.3,
        )

    def _check_novelty(self, response: str) -> bool:
        """Check if response contains novel information"""
        if not self.library:
            return True

        # Search for similar content
        response_preview = response[:200]
        similar = self.library.search(response_preview, limit=5)

        if not similar:
            return True

        # Check content similarity (simple approach)
        response_hash = hashlib.sha256(response[:500].encode()).hexdigest()
        for entry in similar:
            entry_hash = hashlib.sha256(entry.content[:500].encode()).hexdigest()
            if response_hash == entry_hash:
                return False

        return True

    # ==================== Storage ====================

    async def store_knowledge(self, learned: LearnedKnowledge):
        """Store extracted knowledge in the library"""
        if not self.library:
            logger.warning("No library available for storage")
            return

        for item in learned.extracted_items:
            entry = item["entry"]
            entry.source = f"parasitic:{learned.source.value}"
            entry.confidence = learned.confidence

            # Use cognitive engine if available
            if self.cognitive_engine:
                await self.cognitive_engine.think(
                    lambda e=entry: self.library.store(e),
                    name="store_learned_knowledge",
                )
            else:
                self.library.store(entry)

            self._knowledge_extracted += 1

            if learned.is_novel:
                self._novel_items += 1

    # ==================== Learning Loop ====================

    async def learn_continuously(self, max_queries: int = 100):
        """
        Run the continuous learning loop.

        Every API call is a learning opportunity.
        Never just get an answer - extract the PATTERN.
        """
        logger.info("Starting parasitic learning loop...")

        sources = self.available_sources()
        if not sources:
            logger.warning("No LLM sources available. Configure API keys.")
            return

        queries_remaining = max_queries

        while queries_remaining > 0:
            # Generate learning queries
            queries = self.generate_learning_queries(min(10, queries_remaining))

            for query_type, query in queries:
                # Pick a source
                source = random.choice(sources)

                # Query the source
                logger.debug(f"Querying {source.value}: {query[:50]}...")
                response = await self.query_source(source, query)

                if not response:
                    continue

                self._queries_made += 1
                queries_remaining -= 1

                # Extract knowledge
                learned = self.extract_knowledge(query, response, query_type)
                learned.source = source

                # Store knowledge
                await self.store_knowledge(learned)

                # Log progress
                if self._queries_made % 10 == 0:
                    logger.info(
                        f"Learning progress: {self._queries_made} queries, "
                        f"{self._knowledge_extracted} items extracted, "
                        f"{self._novel_items} novel"
                    )

        logger.info(f"Learning complete. Total: {self._knowledge_extracted} items")

    async def learn_topic(self, topic: str, depth: str = "comprehensive"):
        """
        Learn everything about a specific topic.

        Args:
            topic: The topic to learn about
            depth: "quick", "comprehensive", or "exhaustive"
        """
        sources = self.available_sources()
        if not sources:
            return

        queries_per_type = {"quick": 1, "comprehensive": 3, "exhaustive": 5}
        count = queries_per_type.get(depth, 3)

        for query_type, templates in self.LEARNING_QUERIES.items():
            for template in templates[:count]:
                query = template.format(topic=topic)

                for source in sources[:2]:  # Query multiple sources
                    response = await self.query_source(source, query)
                    if response:
                        learned = self.extract_knowledge(query, response, query_type)
                        learned.source = source
                        await self.store_knowledge(learned)

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get learning statistics"""
        return {
            "queries_made": self._queries_made,
            "knowledge_extracted": self._knowledge_extracted,
            "novel_items": self._novel_items,
            "available_sources": [s.value for s in self.available_sources()],
            "configured_sources": [s.value for s in self.configs.keys()],
            "seen_queries": len(self._seen_queries),
        }
