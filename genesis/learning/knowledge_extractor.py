"""
Knowledge Extractor - Extract knowledge from various sources

This module provides extractors for different types of content:
- Conversations (chat logs, dialogues)
- Code (repositories, snippets)
- Documents (PDFs, text files)
- Web content (pages, APIs)
- API responses (LLM outputs)
"""

import re
import json
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum

from genesis.core.models import (
    Knowledge,
    Instruction,
    CodeEntry,
    KnowledgeType,
)


class SourceType(Enum):
    """Types of knowledge sources"""
    CONVERSATION = "conversation"
    CODE = "code"
    DOCUMENT = "document"
    WEB = "web"
    API = "api"
    USER_INPUT = "user_input"


@dataclass
class ExtractionResult:
    """Result of knowledge extraction"""
    source_type: SourceType
    raw_content: str
    instructions: List[Instruction] = field(default_factory=list)
    code_entries: List[CodeEntry] = field(default_factory=list)
    facts: List[Knowledge] = field(default_factory=list)
    patterns: List[Knowledge] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def total_extracted(self) -> int:
        return (
            len(self.instructions) +
            len(self.code_entries) +
            len(self.facts) +
            len(self.patterns)
        )


class KnowledgeExtractor:
    """
    Universal Knowledge Extractor

    Extracts structured knowledge from unstructured content.
    Implements the EXTRACT phase of the learning loop.
    """

    # Patterns for different content types
    CODE_BLOCK_PATTERN = re.compile(r'```(\w*)\n(.*?)```', re.DOTALL)
    STEP_PATTERN = re.compile(r'^\s*(\d+[\.\)]\s*|[-*•]\s*)', re.MULTILINE)
    ENTITY_PATTERN = re.compile(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b')
    URL_PATTERN = re.compile(r'https?://[^\s<>"{}|\\^`\[\]]+')

    def __init__(self):
        self._extraction_count = 0

    def extract_all(self, content: str, source_type: SourceType) -> ExtractionResult:
        """
        Extract all types of knowledge from content.

        This is the main entry point for extraction.
        """
        result = ExtractionResult(
            source_type=source_type,
            raw_content=content,
        )

        # Extract code
        result.code_entries = self.extract_code(content)

        # Extract instructions
        result.instructions = self.extract_instructions(content)

        # Extract facts
        result.facts = self.extract_facts(content)

        # Extract patterns
        result.patterns = self.extract_patterns(content)

        # Extract entities
        result.entities = self.extract_entities(content)

        self._extraction_count += result.total_extracted

        return result

    # ==================== Code Extraction ====================

    def extract_code(self, content: str) -> List[CodeEntry]:
        """Extract code blocks from content"""
        entries = []

        # Find markdown code blocks
        matches = self.CODE_BLOCK_PATTERN.findall(content)

        for lang, code in matches:
            code = code.strip()
            if len(code) < 20:  # Skip trivial snippets
                continue

            # Detect language if not specified
            if not lang:
                lang = self._detect_language(code)

            # Extract function/class names
            function_name = self._extract_function_name(code, lang)

            entry = CodeEntry(
                content=code,
                language=lang or "unknown",
                function_name=function_name,
                source="extraction",
                confidence=0.6,
                tags=self._generate_code_tags(code, lang),
            )

            entries.append(entry)

        # Also look for inline code patterns
        if not entries:
            entries.extend(self._extract_inline_code(content))

        return entries

    def _detect_language(self, code: str) -> str:
        """Detect programming language from code content"""
        indicators = {
            "python": ["def ", "import ", "class ", "if __name__", "async def"],
            "javascript": ["function ", "const ", "let ", "var ", "=>", "require("],
            "typescript": ["interface ", "type ", ": string", ": number"],
            "rust": ["fn ", "impl ", "pub ", "mut ", "let ", "&str"],
            "go": ["func ", "package ", "import (", "type ", "interface {"],
            "java": ["public class", "private ", "void ", "System.out"],
            "sql": ["SELECT ", "FROM ", "WHERE ", "INSERT ", "UPDATE "],
            "bash": ["#!/bin/bash", "echo ", "if [", "fi", "done"],
        }

        for lang, patterns in indicators.items():
            if any(p in code for p in patterns):
                return lang

        return "unknown"

    def _extract_function_name(self, code: str, lang: str) -> str:
        """Extract the main function/class name from code"""
        patterns = {
            "python": r'def\s+(\w+)|class\s+(\w+)',
            "javascript": r'function\s+(\w+)|class\s+(\w+)|const\s+(\w+)\s*=',
            "rust": r'fn\s+(\w+)|struct\s+(\w+)|impl\s+(\w+)',
            "go": r'func\s+(\w+)|type\s+(\w+)',
        }

        pattern = patterns.get(lang, patterns["python"])
        match = re.search(pattern, code)
        if match:
            return next((g for g in match.groups() if g), "")
        return ""

    def _generate_code_tags(self, code: str, lang: str) -> List[str]:
        """Generate tags for code entry"""
        tags = [f"lang:{lang}"]

        if "async" in code or "await" in code:
            tags.append("async")
        if "class " in code:
            tags.append("oop")
        if "test" in code.lower() or "assert" in code:
            tags.append("testing")
        if "http" in code.lower() or "api" in code.lower():
            tags.append("web")
        if "sql" in code.lower() or "database" in code.lower():
            tags.append("database")

        return tags

    def _extract_inline_code(self, content: str) -> List[CodeEntry]:
        """Extract inline code (not in code blocks)"""
        entries = []

        # Look for lines that look like code
        lines = content.split('\n')
        code_buffer = []
        in_code = False

        for line in lines:
            # Heuristics for code detection
            is_code = (
                line.strip().startswith(('def ', 'class ', 'import ', 'from ')) or
                '= ' in line and ('(' in line or '[' in line) or
                line.strip().startswith(('#', '//', '/*'))
            )

            if is_code:
                code_buffer.append(line)
                in_code = True
            elif in_code and line.strip():
                # Check if continuation
                if line.startswith((' ', '\t')) or line.strip().startswith((')', ']', '}')):
                    code_buffer.append(line)
                else:
                    # End of code block
                    if len(code_buffer) >= 3:
                        code = '\n'.join(code_buffer)
                        lang = self._detect_language(code)
                        entries.append(CodeEntry(
                            content=code,
                            language=lang,
                            source="extraction:inline",
                            confidence=0.4,
                        ))
                    code_buffer = []
                    in_code = False

        return entries

    # ==================== Instruction Extraction ====================

    def extract_instructions(self, content: str) -> List[Instruction]:
        """Extract step-by-step instructions from content"""
        instructions = []

        # Find sections that look like instructions
        # Look for numbered/bulleted lists
        steps = self._extract_steps(content)

        if steps:
            # Try to find a question this answers
            question = self._find_question(content)

            instruction = Instruction(
                content=content[:2000],  # Truncate for storage
                question=question,
                steps=steps,
                source="extraction",
                confidence=0.5,
                tags=["extracted"],
            )
            instructions.append(instruction)

        # Also look for "how to" patterns
        how_to_matches = re.findall(
            r'(?:how to|to\s+\w+,?\s+(?:you\s+)?(?:should|must|can|need\s+to))[^.!?]*[.!?]',
            content.lower()
        )
        for match in how_to_matches[:3]:
            instruction = Instruction(
                content=match,
                question=f"How to {match[7:]}" if match.startswith("how to") else match,
                source="extraction:howto",
                confidence=0.4,
            )
            instructions.append(instruction)

        return instructions

    def _extract_steps(self, content: str) -> List[str]:
        """Extract numbered or bulleted steps"""
        steps = []
        lines = content.split('\n')

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check for step patterns
            if re.match(r'^\d+[\.\)]\s+', line):
                step = re.sub(r'^\d+[\.\)]\s+', '', line)
                steps.append(step)
            elif re.match(r'^[-*•]\s+', line):
                step = re.sub(r'^[-*•]\s+', '', line)
                steps.append(step)

        return steps

    def _find_question(self, content: str) -> str:
        """Find a question that the content might be answering"""
        # Look for question patterns
        question_match = re.search(r'[^.!?]*\?', content[:500])
        if question_match:
            return question_match.group().strip()

        # Look for "how to" or "what is" patterns
        how_match = re.search(r'how\s+to\s+[^.!?]+', content.lower()[:500])
        if how_match:
            return "How to " + how_match.group()[7:]

        return ""

    # ==================== Fact Extraction ====================

    def extract_facts(self, content: str) -> List[Knowledge]:
        """Extract factual statements from content"""
        facts = []

        # Split into sentences
        sentences = re.split(r'[.!?]+', content)

        for sentence in sentences:
            sentence = sentence.strip()

            # Skip short or long sentences
            if len(sentence) < 20 or len(sentence) > 500:
                continue

            # Skip questions
            if '?' in sentence:
                continue

            # Skip first-person statements
            if re.match(r'^(I|We|You)\s', sentence, re.IGNORECASE):
                continue

            # Look for factual indicators
            factual_patterns = [
                r'\b(is|are|was|were)\s+(?:a|an|the)?\s*\w+',
                r'\b(means|refers\s+to|defined\s+as)',
                r'\b(consists?\s+of|contains?|includes?)',
                r'\b(in\s+\d{4})',  # Year references
                r'\b(\d+%|\d+\s+percent)',  # Statistics
            ]

            for pattern in factual_patterns:
                if re.search(pattern, sentence, re.IGNORECASE):
                    fact = Knowledge(
                        content=sentence + ".",
                        knowledge_type=KnowledgeType.FACT,
                        source="extraction",
                        confidence=0.4,
                        tags=["extracted", "fact"],
                    )
                    facts.append(fact)
                    break

        return facts[:20]  # Limit to avoid noise

    # ==================== Pattern Extraction ====================

    def extract_patterns(self, content: str) -> List[Knowledge]:
        """Extract reusable patterns from content"""
        patterns = []

        # Look for "pattern" or "approach" descriptions
        pattern_indicators = [
            r'(?:common|typical|standard|best)\s+(?:pattern|approach|practice|way)',
            r'(?:pattern|approach)\s+(?:is|involves|requires)',
            r'(?:when|if)\s+you\s+(?:want|need)\s+to',
        ]

        for indicator in pattern_indicators:
            matches = re.findall(f'{indicator}[^.!?]*[.!?]', content, re.IGNORECASE)
            for match in matches[:3]:
                pattern = Knowledge(
                    content=match,
                    knowledge_type=KnowledgeType.PATTERN,
                    source="extraction",
                    confidence=0.5,
                    tags=["extracted", "pattern"],
                )
                patterns.append(pattern)

        return patterns

    # ==================== Entity Extraction ====================

    def extract_entities(self, content: str) -> List[str]:
        """Extract named entities from content"""
        # Simple named entity extraction using capitalization patterns
        entities = set()

        matches = self.ENTITY_PATTERN.findall(content)
        for match in matches:
            # Filter out common words that happen to be capitalized
            common_words = {
                'The', 'A', 'An', 'This', 'That', 'These', 'Those',
                'I', 'We', 'You', 'They', 'It', 'He', 'She',
                'What', 'When', 'Where', 'Why', 'How', 'Which',
            }
            if match not in common_words and len(match) > 2:
                entities.add(match)

        return list(entities)[:50]

    # ==================== Conversation Extraction ====================

    def extract_from_conversation(
        self,
        messages: List[Dict[str, str]],
    ) -> ExtractionResult:
        """
        Extract knowledge from a conversation.

        Messages should be list of {"role": "user"|"assistant", "content": "..."}
        """
        # Combine all content
        full_content = "\n\n".join(
            f"{m['role'].upper()}: {m['content']}" for m in messages
        )

        result = self.extract_all(full_content, SourceType.CONVERSATION)

        # Also extract Q&A pairs as instructions
        for i, msg in enumerate(messages):
            if msg["role"] == "user" and i + 1 < len(messages):
                next_msg = messages[i + 1]
                if next_msg["role"] == "assistant":
                    # This is a Q&A pair
                    instruction = Instruction(
                        content=next_msg["content"],
                        question=msg["content"],
                        source="extraction:conversation",
                        confidence=0.6,
                    )
                    result.instructions.append(instruction)

        return result

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, int]:
        return {"total_extracted": self._extraction_count}
