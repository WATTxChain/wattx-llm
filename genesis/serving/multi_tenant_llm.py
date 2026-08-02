#!/usr/bin/env python3
"""
GH0ST_B0Y Multi-Tenant LLM Server
=================================
In Memory of GHOST - April 7, 2025

A multi-tenant LLM serving layer with tiered access control.
Serves multiple concurrent users from a single <10GB model core.

Tiers:
- FREE: 10 req/hour, 256 max tokens, queue priority: LOW
- TRIAL: 50 req/hour, 512 max tokens, queue priority: MEDIUM
- PAID: 500 req/hour, 2048 max tokens, queue priority: HIGH
- STAKER: Unlimited, 4096 max tokens, queue priority: HIGHEST (WATTx holders)
"""

import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
from collections import defaultdict
import threading
import queue
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GH0ST_B0Y.MultiTenant")

# ═══════════════════════════════════════════════════════════════════════════════
# TIER DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════

class AccessTier(Enum):
    FREE = "free"
    TRIAL = "trial"
    PAID = "paid"
    STAKER = "staker"  # WATTx token holders

@dataclass
class TierLimits:
    """Rate limits and capabilities per tier"""
    requests_per_hour: int
    max_tokens: int
    max_context: int
    queue_priority: int  # Higher = processed first
    concurrent_requests: int
    features: List[str] = field(default_factory=list)

TIER_CONFIG: Dict[AccessTier, TierLimits] = {
    AccessTier.FREE: TierLimits(
        requests_per_hour=10,
        max_tokens=256,
        max_context=1024,
        queue_priority=1,
        concurrent_requests=1,
        features=["text_generation"]
    ),
    AccessTier.TRIAL: TierLimits(
        requests_per_hour=50,
        max_tokens=512,
        max_context=2048,
        queue_priority=2,
        concurrent_requests=2,
        features=["text_generation", "code_generation"]
    ),
    AccessTier.PAID: TierLimits(
        requests_per_hour=500,
        max_tokens=2048,
        max_context=4096,
        queue_priority=3,
        concurrent_requests=5,
        features=["text_generation", "code_generation", "document_analysis", "api_access"]
    ),
    AccessTier.STAKER: TierLimits(
        requests_per_hour=999999,  # Essentially unlimited
        max_tokens=4096,
        max_context=8192,
        queue_priority=10,
        concurrent_requests=10,
        features=["text_generation", "code_generation", "document_analysis",
                  "api_access", "fine_tuning", "model_export", "priority_queue"]
    ),
}

# ═══════════════════════════════════════════════════════════════════════════════
# USER & SESSION MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class User:
    """User account with tier and usage tracking"""
    user_id: str
    tier: AccessTier
    created_at: datetime
    api_key: str
    wattx_stake: float = 0.0  # WATTx tokens staked
    email: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class UsageRecord:
    """Track usage per user per hour"""
    user_id: str
    hour_bucket: str  # YYYY-MM-DD-HH format
    request_count: int = 0
    tokens_generated: int = 0
    compute_units: float = 0.0

@dataclass
class InferenceRequest:
    """A queued inference request"""
    request_id: str
    user_id: str
    tier: AccessTier
    prompt: str
    max_tokens: int
    timestamp: float
    priority: int
    callback: Optional[Callable] = None
    result: Optional[str] = None
    error: Optional[str] = None
    completed: bool = False

class UserManager:
    """Manages users, API keys, and tier assignments"""

    def __init__(self, db_path: Path = None):
        self.db_path = db_path or Path.home() / ".genesis" / "users.json"
        self.users: Dict[str, User] = {}
        self.api_key_map: Dict[str, str] = {}  # api_key -> user_id
        self.usage: Dict[str, Dict[str, UsageRecord]] = defaultdict(dict)
        self.load()

    def load(self):
        """Load users from disk"""
        if self.db_path.exists():
            try:
                data = json.loads(self.db_path.read_text())
                for user_data in data.get("users", []):
                    user = User(
                        user_id=user_data["user_id"],
                        tier=AccessTier(user_data["tier"]),
                        created_at=datetime.fromisoformat(user_data["created_at"]),
                        api_key=user_data["api_key"],
                        wattx_stake=user_data.get("wattx_stake", 0.0),
                        email=user_data.get("email"),
                        metadata=user_data.get("metadata", {})
                    )
                    self.users[user.user_id] = user
                    self.api_key_map[user.api_key] = user.user_id
                logger.info(f"Loaded {len(self.users)} users")
            except Exception as e:
                logger.error(f"Failed to load users: {e}")

    def save(self):
        """Save users to disk"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "users": [
                {
                    "user_id": u.user_id,
                    "tier": u.tier.value,
                    "created_at": u.created_at.isoformat(),
                    "api_key": u.api_key,
                    "wattx_stake": u.wattx_stake,
                    "email": u.email,
                    "metadata": u.metadata
                }
                for u in self.users.values()
            ]
        }
        self.db_path.write_text(json.dumps(data, indent=2))

    def create_user(self, tier: AccessTier = AccessTier.FREE,
                    email: str = None, wattx_stake: float = 0.0) -> User:
        """Create a new user with API key"""
        user_id = str(uuid.uuid4())[:12]
        api_key = f"ghost_{hashlib.sha256(f'{user_id}{time.time()}'.encode()).hexdigest()[:32]}"

        # Auto-upgrade to STAKER if they have WATTx staked
        if wattx_stake >= 100:  # Minimum stake for STAKER tier
            tier = AccessTier.STAKER

        user = User(
            user_id=user_id,
            tier=tier,
            created_at=datetime.utcnow(),
            api_key=api_key,
            wattx_stake=wattx_stake,
            email=email
        )

        self.users[user_id] = user
        self.api_key_map[api_key] = user_id
        self.save()

        logger.info(f"Created user {user_id} with tier {tier.value}")
        return user

    def get_user_by_api_key(self, api_key: str) -> Optional[User]:
        """Look up user by API key"""
        user_id = self.api_key_map.get(api_key)
        if user_id:
            return self.users.get(user_id)
        return None

    def get_current_hour_bucket(self) -> str:
        """Get current hour bucket for rate limiting"""
        return datetime.utcnow().strftime("%Y-%m-%d-%H")

    def check_rate_limit(self, user: User) -> tuple[bool, str]:
        """Check if user is within rate limits"""
        limits = TIER_CONFIG[user.tier]
        hour_bucket = self.get_current_hour_bucket()

        if user.user_id not in self.usage:
            self.usage[user.user_id] = {}

        if hour_bucket not in self.usage[user.user_id]:
            self.usage[user.user_id][hour_bucket] = UsageRecord(
                user_id=user.user_id,
                hour_bucket=hour_bucket
            )

        record = self.usage[user.user_id][hour_bucket]

        if record.request_count >= limits.requests_per_hour:
            return False, f"Rate limit exceeded: {limits.requests_per_hour} requests/hour for {user.tier.value} tier"

        return True, "OK"

    def record_usage(self, user: User, tokens: int, compute_units: float):
        """Record usage for a request"""
        hour_bucket = self.get_current_hour_bucket()

        if hour_bucket not in self.usage[user.user_id]:
            self.usage[user.user_id][hour_bucket] = UsageRecord(
                user_id=user.user_id,
                hour_bucket=hour_bucket
            )

        record = self.usage[user.user_id][hour_bucket]
        record.request_count += 1
        record.tokens_generated += tokens
        record.compute_units += compute_units

    def upgrade_tier(self, user_id: str, new_tier: AccessTier):
        """Upgrade a user's tier"""
        if user_id in self.users:
            self.users[user_id].tier = new_tier
            self.save()
            logger.info(f"Upgraded user {user_id} to {new_tier.value}")

    def update_stake(self, user_id: str, wattx_amount: float):
        """Update user's WATTx stake and adjust tier if needed"""
        if user_id in self.users:
            user = self.users[user_id]
            user.wattx_stake = wattx_amount

            # Auto-upgrade/downgrade based on stake
            if wattx_amount >= 100 and user.tier != AccessTier.STAKER:
                user.tier = AccessTier.STAKER
                logger.info(f"User {user_id} auto-upgraded to STAKER (stake: {wattx_amount})")
            elif wattx_amount < 100 and user.tier == AccessTier.STAKER:
                user.tier = AccessTier.PAID  # Downgrade to paid
                logger.info(f"User {user_id} downgraded from STAKER (stake: {wattx_amount})")

            self.save()

# ═══════════════════════════════════════════════════════════════════════════════
# PRIORITY QUEUE FOR INFERENCE
# ═══════════════════════════════════════════════════════════════════════════════

class PriorityInferenceQueue:
    """Priority queue that processes higher-tier users first"""

    def __init__(self):
        self.queue: List[InferenceRequest] = []
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)

    def push(self, request: InferenceRequest):
        """Add request to queue with priority ordering"""
        with self.condition:
            # Insert maintaining priority order (highest priority first)
            inserted = False
            for i, existing in enumerate(self.queue):
                if request.priority > existing.priority:
                    self.queue.insert(i, request)
                    inserted = True
                    break
            if not inserted:
                self.queue.append(request)
            self.condition.notify()

    def pop(self, timeout: float = None) -> Optional[InferenceRequest]:
        """Get next request (highest priority)"""
        with self.condition:
            while not self.queue:
                if not self.condition.wait(timeout):
                    return None
            return self.queue.pop(0)

    def size(self) -> int:
        with self.lock:
            return len(self.queue)

    def get_position(self, request_id: str) -> int:
        """Get queue position for a request"""
        with self.lock:
            for i, req in enumerate(self.queue):
                if req.request_id == request_id:
                    return i
            return -1

# ═══════════════════════════════════════════════════════════════════════════════
# LLM CORE WRAPPER
# ═══════════════════════════════════════════════════════════════════════════════

class LLMCore:
    """
    Wrapper around the actual LLM model.
    Supports multiple model backends under 10GB.
    """

    SUPPORTED_MODELS = {
        "deepseek-coder-6.7b-q4": {
            "repo": "TheBloke/deepseek-coder-6.7b-instruct-GGUF",
            "file": "deepseek-coder-6.7b-instruct.Q4_K_M.gguf",
            "size_gb": 4.0,
            "context": 8192
        },
        "deepseek-llm-7b-q4": {
            "repo": "TheBloke/deepseek-llm-7b-chat-GGUF",
            "file": "deepseek-llm-7b-chat.Q4_K_M.gguf",
            "size_gb": 4.5,
            "context": 4096
        },
        "qwen2.5-7b-q4": {
            "repo": "Qwen/Qwen2.5-7B-Instruct-GGUF",
            "file": "qwen2.5-7b-instruct-q4_k_m.gguf",
            "size_gb": 4.7,
            "context": 8192
        },
        "mistral-7b-q4": {
            "repo": "TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
            "file": "mistral-7b-instruct-v0.2.Q4_K_M.gguf",
            "size_gb": 4.4,
            "context": 8192
        }
    }

    def __init__(self, model_path: Path = None, model_name: str = "deepseek-coder-6.7b-q4"):
        self.model_path = model_path
        self.model_name = model_name
        self.model = None
        self.loaded = False
        self.lock = threading.Lock()
        self.total_tokens_generated = 0
        self.total_requests = 0

    def load(self):
        """Load the model into memory"""
        if self.loaded:
            return

        try:
            from llama_cpp import Llama

            if self.model_path and self.model_path.exists():
                logger.info(f"Loading model from {self.model_path}")

                model_config = self.SUPPORTED_MODELS.get(self.model_name, {})
                n_ctx = model_config.get("context", 4096)

                self.model = Llama(
                    model_path=str(self.model_path),
                    n_ctx=n_ctx,
                    n_threads=4,  # Adjust based on CPU
                    n_gpu_layers=-1,  # Use GPU if available
                    verbose=False
                )
                self.loaded = True
                logger.info(f"Model loaded successfully: {self.model_name}")
            else:
                logger.error(f"Model path not found: {self.model_path}")

        except ImportError:
            logger.error("llama-cpp-python not installed. Run: pip install llama-cpp-python")
        except Exception as e:
            logger.error(f"Failed to load model: {e}")

    def generate(self, prompt: str, max_tokens: int = 512,
                 temperature: float = 0.7, stop: List[str] = None) -> tuple[str, int]:
        """
        Generate text from prompt.
        Returns (generated_text, token_count)
        """
        if not self.loaded:
            self.load()

        if not self.model:
            return "ERROR: Model not loaded", 0

        with self.lock:
            try:
                result = self.model(
                    prompt,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    stop=stop or ["</s>", "[/INST]", "Human:", "User:", "\n\nUser:"],
                    echo=False
                )

                text = result["choices"][0]["text"].strip()
                tokens = result["usage"]["completion_tokens"]

                self.total_tokens_generated += tokens
                self.total_requests += 1

                return text, tokens

            except Exception as e:
                logger.error(f"Generation error: {e}")
                return f"ERROR: {e}", 0

    def get_stats(self) -> Dict:
        """Get model statistics"""
        return {
            "model_name": self.model_name,
            "loaded": self.loaded,
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens_generated
        }

# ═══════════════════════════════════════════════════════════════════════════════
# MULTI-TENANT SERVER
# ═══════════════════════════════════════════════════════════════════════════════

class MultiTenantLLMServer:
    """
    The main multi-tenant LLM server.
    Handles concurrent requests with priority queuing and tier-based limits.
    """

    def __init__(self, model_path: Path = None, model_name: str = "deepseek-coder-6.7b-q4"):
        self.user_manager = UserManager()
        self.llm_core = LLMCore(model_path, model_name)
        self.request_queue = PriorityInferenceQueue()
        self.active_requests: Dict[str, InferenceRequest] = {}
        self.results: Dict[str, InferenceRequest] = {}
        self.running = False
        self.worker_threads: List[threading.Thread] = []
        self.num_workers = 2  # Concurrent inference workers

    def start(self):
        """Start the server"""
        logger.info("Starting GH0ST_B0Y Multi-Tenant LLM Server...")

        # Load model
        self.llm_core.load()

        # Start worker threads
        self.running = True
        for i in range(self.num_workers):
            worker = threading.Thread(target=self._worker_loop, args=(i,), daemon=True)
            worker.start()
            self.worker_threads.append(worker)

        logger.info(f"Server started with {self.num_workers} workers")

    def stop(self):
        """Stop the server"""
        self.running = False
        for worker in self.worker_threads:
            worker.join(timeout=5)
        logger.info("Server stopped")

    def _worker_loop(self, worker_id: int):
        """Worker thread that processes requests from the queue"""
        logger.info(f"Worker {worker_id} started")

        while self.running:
            request = self.request_queue.pop(timeout=1.0)
            if request is None:
                continue

            try:
                # Get tier limits
                limits = TIER_CONFIG[request.tier]
                actual_max_tokens = min(request.max_tokens, limits.max_tokens)

                # Generate
                logger.info(f"Worker {worker_id} processing request {request.request_id} "
                           f"(tier: {request.tier.value}, priority: {request.priority})")

                start_time = time.time()
                result, tokens = self.llm_core.generate(
                    request.prompt,
                    max_tokens=actual_max_tokens
                )
                elapsed = time.time() - start_time

                request.result = result
                request.completed = True

                # Record usage
                user = self.user_manager.users.get(request.user_id)
                if user:
                    compute_units = tokens * 0.001  # Simple compute unit calculation
                    self.user_manager.record_usage(user, tokens, compute_units)

                # Store result
                self.results[request.request_id] = request

                logger.info(f"Request {request.request_id} completed: {tokens} tokens in {elapsed:.2f}s")

                # Call callback if provided
                if request.callback:
                    request.callback(request)

            except Exception as e:
                request.error = str(e)
                request.completed = True
                self.results[request.request_id] = request
                logger.error(f"Worker {worker_id} error on request {request.request_id}: {e}")

    def submit_request(self, api_key: str, prompt: str,
                       max_tokens: int = 512, callback: Callable = None) -> tuple[str, Optional[str]]:
        """
        Submit an inference request.
        Returns (request_id, error_message)
        """
        # Authenticate
        user = self.user_manager.get_user_by_api_key(api_key)
        if not user:
            return None, "Invalid API key"

        # Check rate limit
        allowed, message = self.user_manager.check_rate_limit(user)
        if not allowed:
            return None, message

        # Get tier config
        limits = TIER_CONFIG[user.tier]

        # Check concurrent request limit
        active_count = sum(1 for r in self.active_requests.values()
                         if r.user_id == user.user_id and not r.completed)
        if active_count >= limits.concurrent_requests:
            return None, f"Concurrent request limit reached ({limits.concurrent_requests})"

        # Create request
        request = InferenceRequest(
            request_id=str(uuid.uuid4())[:12],
            user_id=user.user_id,
            tier=user.tier,
            prompt=prompt,
            max_tokens=min(max_tokens, limits.max_tokens),
            timestamp=time.time(),
            priority=limits.queue_priority,
            callback=callback
        )

        # Add to queue
        self.active_requests[request.request_id] = request
        self.request_queue.push(request)

        queue_position = self.request_queue.get_position(request.request_id)
        logger.info(f"Request {request.request_id} queued (position: {queue_position}, "
                   f"tier: {user.tier.value}, priority: {request.priority})")

        return request.request_id, None

    def get_result(self, request_id: str, timeout: float = 30.0) -> Optional[InferenceRequest]:
        """Get result for a request (blocking with timeout)"""
        start = time.time()
        while time.time() - start < timeout:
            if request_id in self.results:
                result = self.results.pop(request_id)
                if request_id in self.active_requests:
                    del self.active_requests[request_id]
                return result
            time.sleep(0.1)
        return None

    async def generate_async(self, api_key: str, prompt: str,
                             max_tokens: int = 512) -> Dict[str, Any]:
        """Async wrapper for generate"""
        request_id, error = self.submit_request(api_key, prompt, max_tokens)

        if error:
            return {"error": error}

        # Wait for result in async-friendly way
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, self.get_result, request_id, 60.0)

        if result is None:
            return {"error": "Request timed out"}

        if result.error:
            return {"error": result.error}

        return {
            "request_id": result.request_id,
            "result": result.result,
            "tier": result.tier.value,
            "priority": result.priority
        }

    def get_status(self) -> Dict:
        """Get server status"""
        return {
            "running": self.running,
            "queue_size": self.request_queue.size(),
            "active_requests": len(self.active_requests),
            "total_users": len(self.user_manager.users),
            "model": self.llm_core.get_stats(),
            "tier_stats": {
                tier.value: sum(1 for u in self.user_manager.users.values() if u.tier == tier)
                for tier in AccessTier
            }
        }

# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def create_server(model_path: str = None, model_name: str = "deepseek-coder-6.7b-q4") -> MultiTenantLLMServer:
    """Create and return a configured server instance"""
    if model_path:
        model_path = Path(model_path)
    else:
        # Default model location
        model_path = Path.home() / ".genesis" / "models" / "quantized" / model_name
        gguf_files = list(model_path.rglob("*.gguf")) if model_path.exists() else []
        if gguf_files:
            model_path = gguf_files[0]

    return MultiTenantLLMServer(model_path, model_name)


if __name__ == "__main__":
    # Quick test
    import argparse

    parser = argparse.ArgumentParser(description="GH0ST_B0Y Multi-Tenant LLM Server")
    parser.add_argument("--model-path", type=str, help="Path to GGUF model file")
    parser.add_argument("--model-name", type=str, default="deepseek-coder-6.7b-q4")
    parser.add_argument("--test", action="store_true", help="Run test")
    args = parser.parse_args()

    server = create_server(args.model_path, args.model_name)

    if args.test:
        print("Creating test users...")
        free_user = server.user_manager.create_user(AccessTier.FREE)
        paid_user = server.user_manager.create_user(AccessTier.PAID)
        staker_user = server.user_manager.create_user(AccessTier.FREE, wattx_stake=150)

        print(f"Free user API key: {free_user.api_key}")
        print(f"Paid user API key: {paid_user.api_key}")
        print(f"Staker user API key: {staker_user.api_key} (tier: {staker_user.tier.value})")

        print("\nServer status:")
        print(json.dumps(server.get_status(), indent=2))
    else:
        server.start()
        print("Server running. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            server.stop()
