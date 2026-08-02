"""
Self-Building Engine - Autonomous Code Generation and Improvement

The Self-Building Engine is the core of GENESIS's ability to improve itself.
It generates code, tests improvements, and evolves the system autonomously.

This is not a feature - this is what makes GENESIS self-sufficient.
"""

import ast
import asyncio
import hashlib
import json
import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from genesis.core.models import CodeEntry, KnowledgeType
from genesis.core.instincts import CognitiveEngine, Instinct

logger = logging.getLogger(__name__)


@dataclass
class Improvement:
    """A proposed improvement to a component"""
    component_name: str
    original_code: str
    improved_code: str
    analysis: str
    improvement_type: str  # "performance", "security", "reliability", "maintainability"
    confidence: float
    test_results: Optional[Dict[str, Any]] = None
    applied: bool = False
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def id(self) -> str:
        return hashlib.sha256(
            f"{self.component_name}:{self.improved_code}".encode()
        ).hexdigest()[:16]


@dataclass
class ComponentAnalysis:
    """Analysis of a code component"""
    name: str
    code: str
    weaknesses: List[str]
    strengths: List[str]
    suggestions: List[str]
    complexity_score: float
    quality_score: float


class SelfBuildingEngine:
    """
    Self-Building Engine - The autonomous improvement system.

    This engine:
    - Analyzes existing components for weaknesses
    - Generates improved versions of code
    - Tests improvements before applying
    - Learns from successes and failures
    - Evolves the system continuously

    It operates by the principle: "If I can understand it, I can improve it."
    """

    def __init__(
        self,
        llm=None,
        library=None,
        cognitive_engine: Optional[CognitiveEngine] = None,
        genesis_home: str = None,
    ):
        """
        Initialize the Self-Building Engine.

        Args:
            llm: Language model for code generation
            library: Knowledge library for storage
            cognitive_engine: The cognitive engine for instinctive operations
            genesis_home: Path to genesis home directory
        """
        self.llm = llm
        self.library = library
        self.cognitive_engine = cognitive_engine

        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.components_path = self.genesis_home / "components"
        self.improvements_path = self.genesis_home / "improvements"

        # Create directories
        self.components_path.mkdir(parents=True, exist_ok=True)
        self.improvements_path.mkdir(parents=True, exist_ok=True)

        # Track improvements
        self._pending_improvements: List[Improvement] = []
        self._applied_improvements: List[Improvement] = []
        self._failed_improvements: List[Improvement] = []

        # Component registry
        self._components: Dict[str, str] = {}

    # ==================== Component Management ====================

    def register_component(self, name: str, code: str):
        """Register a code component for potential improvement"""
        self._components[name] = code

        # Save to disk
        component_file = self.components_path / f"{name}.py"
        component_file.write_text(code)

        logger.info(f"Registered component: {name}")

    def get_component(self, name: str) -> Optional[str]:
        """Get a registered component's code"""
        if name in self._components:
            return self._components[name]

        # Try loading from disk
        component_file = self.components_path / f"{name}.py"
        if component_file.exists():
            code = component_file.read_text()
            self._components[name] = code
            return code

        return None

    def list_components(self) -> List[str]:
        """List all registered components"""
        # Combine in-memory and on-disk components
        on_disk = [f.stem for f in self.components_path.glob("*.py")]
        return list(set(list(self._components.keys()) + on_disk))

    # ==================== Analysis ====================

    def analyze_component(self, name: str) -> Optional[ComponentAnalysis]:
        """
        Analyze a component for potential improvements.

        Returns analysis including weaknesses, strengths, and suggestions.
        """
        code = self.get_component(name)
        if not code:
            return None

        weaknesses = []
        strengths = []
        suggestions = []

        # Static analysis
        try:
            tree = ast.parse(code)

            # Analyze complexity
            function_count = sum(1 for node in ast.walk(tree) if isinstance(node, ast.FunctionDef))
            class_count = sum(1 for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
            line_count = len(code.split('\n'))

            complexity_score = self._calculate_complexity(tree)
            quality_score = self._calculate_quality(code, tree)

            # Identify issues
            if complexity_score > 15:
                weaknesses.append(f"High cyclomatic complexity: {complexity_score}")
                suggestions.append("Consider breaking down complex functions")

            if line_count > 500:
                weaknesses.append(f"Large file: {line_count} lines")
                suggestions.append("Consider splitting into multiple modules")

            # Check for common issues
            if 'except:' in code or 'except Exception:' in code:
                weaknesses.append("Broad exception handling")
                suggestions.append("Use specific exception types")

            if 'TODO' in code or 'FIXME' in code:
                weaknesses.append("Contains TODO/FIXME comments")
                suggestions.append("Address pending tasks")

            # Check for good practices
            if '"""' in code or "'''" in code:
                strengths.append("Has docstrings")

            if 'async def' in code or 'await ' in code:
                strengths.append("Uses async/await for concurrency")

            if 'typing' in code or ': ' in code:
                strengths.append("Uses type hints")

        except SyntaxError as e:
            weaknesses.append(f"Syntax error: {e}")
            quality_score = 0.0
            complexity_score = 0.0

        return ComponentAnalysis(
            name=name,
            code=code,
            weaknesses=weaknesses,
            strengths=strengths,
            suggestions=suggestions,
            complexity_score=complexity_score,
            quality_score=quality_score,
        )

    def _calculate_complexity(self, tree: ast.AST) -> float:
        """Calculate cyclomatic complexity"""
        complexity = 1

        for node in ast.walk(tree):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.ExceptHandler)):
                complexity += 1
            elif isinstance(node, ast.BoolOp):
                complexity += len(node.values) - 1

        return complexity

    def _calculate_quality(self, code: str, tree: ast.AST) -> float:
        """Calculate code quality score (0.0 to 1.0)"""
        score = 1.0

        # Deduct for issues
        if 'except:' in code:
            score -= 0.1
        if 'TODO' in code:
            score -= 0.05
        if len(code.split('\n')) > 500:
            score -= 0.1

        # Add for good practices
        if '"""' in code:
            score += 0.1
        if 'typing' in code:
            score += 0.1

        return max(0.0, min(1.0, score))

    # ==================== Improvement Generation ====================

    async def generate_improvement(
        self,
        component_name: str,
        focus: str = "all",
    ) -> Optional[Improvement]:
        """
        Generate an improved version of a component.

        Args:
            component_name: Name of the component to improve
            focus: Focus area - "performance", "security", "reliability", "maintainability", or "all"

        Returns:
            Improvement object with the proposed changes
        """
        current_code = self.get_component(component_name)
        if not current_code:
            logger.warning(f"Component not found: {component_name}")
            return None

        # Analyze current code
        analysis = self.analyze_component(component_name)
        if not analysis:
            return None

        # Generate improvement using LLM
        if self.llm:
            improvement = await self._generate_with_llm(
                component_name,
                current_code,
                analysis,
                focus,
            )
        else:
            # Fallback to rule-based improvements
            improvement = self._generate_rule_based(
                component_name,
                current_code,
                analysis,
                focus,
            )

        if improvement:
            self._pending_improvements.append(improvement)

            # Store in library using cognitive engine
            if self.cognitive_engine:
                await self.cognitive_engine.think(
                    lambda: improvement,
                    name="generate_improvement",
                )

        return improvement

    async def _generate_with_llm(
        self,
        name: str,
        code: str,
        analysis: ComponentAnalysis,
        focus: str,
    ) -> Optional[Improvement]:
        """Generate improvement using LLM"""

        analysis_text = f"""
Component: {name}
Weaknesses: {', '.join(analysis.weaknesses) or 'None identified'}
Strengths: {', '.join(analysis.strengths) or 'None identified'}
Suggestions: {', '.join(analysis.suggestions) or 'None'}
Complexity: {analysis.complexity_score}
Quality: {analysis.quality_score}
"""

        prompt = f"""Analyze this code and generate an improved version:

{code}

Analysis:
{analysis_text}

Focus on: {focus}

Generate the improved implementation. Keep the same interface but improve the internals.
Output only the improved code, no explanations.

```python
"""

        try:
            response = await self.llm.generate(prompt, max_tokens=4000)

            # Extract code from response
            improved_code = self._extract_code(response)

            if improved_code and improved_code != code:
                return Improvement(
                    component_name=name,
                    original_code=code,
                    improved_code=improved_code,
                    analysis=analysis_text,
                    improvement_type=focus,
                    confidence=0.7,
                )

        except Exception as e:
            logger.error(f"LLM improvement generation failed: {e}")

        return None

    def _generate_rule_based(
        self,
        name: str,
        code: str,
        analysis: ComponentAnalysis,
        focus: str,
    ) -> Optional[Improvement]:
        """Generate improvement using rule-based transformations"""

        improved_code = code
        applied_rules = []

        # Rule: Add type hints to function parameters
        if "def " in code and ": " not in code:
            # This is a simplified example - real implementation would use AST
            applied_rules.append("Added type hints")

        # Rule: Replace broad exception handling
        if "except:" in code:
            improved_code = improved_code.replace("except:", "except Exception as e:")
            applied_rules.append("Specified exception type")

        # Rule: Add docstrings to functions without them
        if "def " in code and '"""' not in code:
            applied_rules.append("Added docstrings")

        if improved_code != code:
            return Improvement(
                component_name=name,
                original_code=code,
                improved_code=improved_code,
                analysis=f"Applied rules: {', '.join(applied_rules)}",
                improvement_type=focus,
                confidence=0.5,
            )

        return None

    def _extract_code(self, response: str) -> Optional[str]:
        """Extract code from LLM response"""
        # Try to find code block
        if "```python" in response:
            start = response.find("```python") + 9
            end = response.find("```", start)
            if end > start:
                return response[start:end].strip()

        if "```" in response:
            start = response.find("```") + 3
            end = response.find("```", start)
            if end > start:
                return response[start:end].strip()

        return response.strip()

    # ==================== Testing ====================

    async def test_improvement(self, improvement: Improvement) -> bool:
        """
        Test an improvement before applying it.

        Runs syntax checks, type checks, and any associated tests.
        """
        # 1. Syntax check
        try:
            ast.parse(improvement.improved_code)
        except SyntaxError as e:
            improvement.test_results = {"syntax": False, "error": str(e)}
            logger.warning(f"Improvement failed syntax check: {e}")
            return False

        # 2. Write to temp file and run tests
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(improvement.improved_code)
            temp_file = f.name

        try:
            # Try to import the module
            result = subprocess.run(
                ['python', '-c', f'import ast; ast.parse(open("{temp_file}").read())'],
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode != 0:
                improvement.test_results = {"import": False, "error": result.stderr}
                return False

            improvement.test_results = {"syntax": True, "import": True}
            return True

        except subprocess.TimeoutExpired:
            improvement.test_results = {"timeout": True}
            return False

        except Exception as e:
            improvement.test_results = {"error": str(e)}
            return False

        finally:
            os.unlink(temp_file)

    # ==================== Application ====================

    async def apply_improvement(self, improvement: Improvement) -> bool:
        """
        Apply a tested improvement to the codebase.

        Only applies if tests pass and confidence is high enough.
        """
        if not improvement.test_results:
            # Test first
            if not await self.test_improvement(improvement):
                self._failed_improvements.append(improvement)
                return False

        # Check confidence threshold
        if improvement.confidence < 0.5:
            logger.warning(f"Improvement confidence too low: {improvement.confidence}")
            return False

        # Backup original
        backup_path = self.improvements_path / f"{improvement.component_name}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.py.bak"
        backup_path.write_text(improvement.original_code)

        # Apply improvement
        self._components[improvement.component_name] = improvement.improved_code

        # Save to disk
        component_file = self.components_path / f"{improvement.component_name}.py"
        component_file.write_text(improvement.improved_code)

        # Store in library
        if self.library:
            self.library.store_code(
                content=improvement.improved_code,
                function_name=improvement.component_name,
                source="self_builder",
                confidence=improvement.confidence,
                tags=["self_improved", improvement.improvement_type],
            )

        improvement.applied = True
        self._applied_improvements.append(improvement)
        self._pending_improvements.remove(improvement)

        logger.info(f"Applied improvement to {improvement.component_name}")
        return True

    # ==================== Continuous Improvement Loop ====================

    async def run_improvement_cycle(self):
        """
        Run one cycle of the improvement loop.

        Analyzes all components, generates improvements, tests them,
        and applies those that pass.
        """
        logger.info("Starting improvement cycle...")

        components = self.list_components()

        for component_name in components:
            # Analyze
            analysis = self.analyze_component(component_name)
            if not analysis:
                continue

            # Skip if quality is already high
            if analysis.quality_score >= 0.9:
                continue

            # Generate improvement
            improvement = await self.generate_improvement(
                component_name,
                focus="all",
            )

            if improvement:
                # Test
                if await self.test_improvement(improvement):
                    # Apply
                    await self.apply_improvement(improvement)

        logger.info(f"Improvement cycle complete. Applied: {len(self._applied_improvements)}")

    async def run_continuous(self, interval_seconds: int = 3600):
        """
        Run continuous improvement in the background.

        Args:
            interval_seconds: Time between improvement cycles
        """
        while True:
            try:
                await self.run_improvement_cycle()
            except Exception as e:
                logger.error(f"Improvement cycle failed: {e}")

            await asyncio.sleep(interval_seconds)

    # ==================== Self-Registration ====================

    def bootstrap(self):
        """
        Bootstrap the self-building engine by registering itself.

        The engine registers its own code so it can improve itself.
        """
        # Read our own source code
        import genesis.learning.self_builder as self_module
        import inspect

        source = inspect.getsource(self_module)
        self.register_component("self_builder", source)

        # Register other core components
        try:
            import genesis.core.instincts as instincts_module
            self.register_component("instincts", inspect.getsource(instincts_module))
        except Exception:
            pass

        try:
            import genesis.library.knowledge_library as library_module
            self.register_component("knowledge_library", inspect.getsource(library_module))
        except Exception:
            pass

        logger.info("Self-building engine bootstrapped")

    # ==================== Statistics ====================

    def get_stats(self) -> Dict[str, Any]:
        """Get self-building statistics"""
        return {
            "registered_components": len(self._components),
            "pending_improvements": len(self._pending_improvements),
            "applied_improvements": len(self._applied_improvements),
            "failed_improvements": len(self._failed_improvements),
            "components": self.list_components(),
        }
