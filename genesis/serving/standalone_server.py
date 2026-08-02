#!/usr/bin/env python3
"""
GH0ST_B0Y Standalone Server
===========================
In Memory of GHOST - April 7, 2025

A COMPLETE standalone LLM server that runs WITHOUT external APIs.
This is your Claude replacement - runs locally, learns from your docs,
and can be shared across a network.

Usage:
    python standalone_server.py              # Start server
    python standalone_server.py --setup      # First-time setup (downloads model, ingests docs)
    python standalone_server.py --api-key    # Generate new API key

Endpoints:
    POST /generate              - Generate text
    POST /generate-with-context - Generate with RAG from your docs
    GET  /status                - Server status
    GET  /search                - Search knowledge base
    POST /ingest                - Add new documents
"""

import asyncio
import json
import os
import sys
import time
import threading
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - GH0ST_B0Y - %(levelname)s - %(message)s'
)
logger = logging.getLogger("GH0ST_B0Y")

# Ensure our modules are importable
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

GENESIS_HOME = Path.home() / ".genesis"
MODELS_DIR = GENESIS_HOME / "models" / "quantized"

# ═══════════════════════════════════════════════════════════════════════════════
# BANNER
# ═══════════════════════════════════════════════════════════════════════════════

BANNER = """
████████████████████████████████████████████████████████████████████▄▄▄
▐████████████████████████████████████████████████████████████████████████████
▐█████████████████████████████▛▀▀▀▀▜█████████████████████████████████████████
▐███████████████████████████▛▘      ▝▜███████████████████████████████████████
▐██████████████████████████▛          ▜██████████████████████████████████████
▐█████████████████████████▛            ▜█████████████████████████████████████
▐█████████████████████████              █████████████████████████████████████
▐████████████████████████▌              ▐████████████████████████████████████
▐████████████████████████▌  ▐▙▖    ▗▟▌  ▐████████████████████████████████████
▐██████████████████████     ▝█▌    ▐█▘     ██████████████████████████████████
▐██████████████████████                    ██████████████████████████████████
▐██████████████████████▙                  ▟██████████████████████████████████
▐███████████████████████▖                ▗███████████████████████████████████
▐████████████████████████                ████████████████████████████████████
▐████████████████████████▌              ▝████████████████████████████████████
▐████████████████████████▘               ████████████████████████████████████

    𝔾ℍ𝟘𝕊𝕋_𝔹𝟘𝕐-v_X  Standalone LLM Server

    🐕 In Memory of GHOST • April 7, 2025 🐕

    NO EXTERNAL APIs - FULLY INDEPENDENT - SELF-BUILDING
"""

# ═══════════════════════════════════════════════════════════════════════════════
# SIMPLIFIED LLM CORE (no external deps beyond llama-cpp)
# ═══════════════════════════════════════════════════════════════════════════════

class LocalLLM:
    """Minimal LLM wrapper - just works"""

    def __init__(self, model_path: Path = None):
        self.model_path = model_path
        self.model = None
        self.lock = threading.Lock()
        self.stats = {"requests": 0, "tokens": 0, "start_time": time.time()}

    def find_model(self) -> Optional[Path]:
        """Find any available GGUF model"""
        if self.model_path and self.model_path.exists():
            return self.model_path

        # Search common locations
        search_paths = [
            MODELS_DIR,
            GENESIS_HOME / "models",
            Path.home() / "models",
            Path("/mnt/genesis_vault/models") if Path("/mnt/genesis_vault").exists() else None
        ]

        for search_path in search_paths:
            if search_path and search_path.exists():
                gguf_files = list(search_path.rglob("*.gguf"))
                if gguf_files:
                    logger.info(f"Found model: {gguf_files[0]}")
                    return gguf_files[0]

        return None

    def load(self) -> bool:
        """Load the model"""
        model_path = self.find_model()
        if not model_path:
            logger.error("No GGUF model found! Run with --setup first")
            return False

        try:
            from llama_cpp import Llama

            logger.info(f"Loading model: {model_path}")
            logger.info("This may take a minute...")

            self.model = Llama(
                model_path=str(model_path),
                n_ctx=4096,
                n_threads=os.cpu_count() or 4,
                n_gpu_layers=-1,  # Use GPU if available
                verbose=False
            )

            logger.info("Model loaded successfully!")
            return True

        except ImportError:
            logger.error("llama-cpp-python not installed!")
            logger.error("Run: pip install llama-cpp-python")
            return False
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            return False

    def generate(self, prompt: str, max_tokens: int = 512,
                 temperature: float = 0.7, system_prompt: str = None) -> str:
        """Generate text"""
        if not self.model:
            if not self.load():
                return "ERROR: Model not loaded"

        # Format prompt
        if system_prompt:
            full_prompt = f"### System:\n{system_prompt}\n\n### User:\n{prompt}\n\n### Assistant:\n"
        else:
            full_prompt = f"### User:\n{prompt}\n\n### Assistant:\n"

        with self.lock:
            try:
                result = self.model(
                    full_prompt,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    stop=["### User:", "### System:", "\n\n###"],
                    echo=False
                )

                text = result["choices"][0]["text"].strip()
                tokens = result["usage"]["completion_tokens"]

                self.stats["requests"] += 1
                self.stats["tokens"] += tokens

                return text

            except Exception as e:
                logger.error(f"Generation error: {e}")
                return f"ERROR: {e}"

    def get_stats(self) -> Dict:
        """Get model stats"""
        uptime = time.time() - self.stats["start_time"]
        return {
            "loaded": self.model is not None,
            "model_path": str(self.model_path) if self.model_path else None,
            "requests": self.stats["requests"],
            "tokens_generated": self.stats["tokens"],
            "uptime_seconds": int(uptime)
        }

# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE BASE (simplified)
# ═══════════════════════════════════════════════════════════════════════════════

class SimpleKnowledgeBase:
    """Simple in-memory + file-based knowledge base"""

    def __init__(self, db_path: Path = None):
        self.db_path = db_path or (GENESIS_HOME / "knowledge" / "chunks.json")
        self.chunks = []
        self.load()

    def load(self):
        """Load chunks from disk"""
        if self.db_path.exists():
            try:
                self.chunks = json.loads(self.db_path.read_text())
                logger.info(f"Loaded {len(self.chunks)} knowledge chunks")
            except:
                self.chunks = []

    def save(self):
        """Save chunks to disk"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.write_text(json.dumps(self.chunks, indent=2))

    def add_document(self, file_path: Path) -> int:
        """Ingest a document, return chunk count"""
        if not file_path.exists():
            return 0

        try:
            if file_path.suffix.lower() == '.pdf':
                # Try PDF extraction
                try:
                    import PyPDF2
                    with open(file_path, 'rb') as f:
                        reader = PyPDF2.PdfReader(f)
                        text = '\n\n'.join(p.extract_text() or '' for p in reader.pages)
                except:
                    logger.warning(f"Could not extract PDF: {file_path}")
                    return 0
            else:
                text = file_path.read_text(encoding='utf-8', errors='ignore')

            # Simple chunking by paragraphs
            paragraphs = text.split('\n\n')
            chunk_size = 1500
            added = 0

            current_chunk = ""
            for para in paragraphs:
                if len(current_chunk) + len(para) > chunk_size:
                    if current_chunk:
                        self.chunks.append({
                            "source": file_path.name,
                            "content": current_chunk.strip(),
                            "added": datetime.utcnow().isoformat()
                        })
                        added += 1
                    current_chunk = para
                else:
                    current_chunk += "\n\n" + para

            if current_chunk.strip():
                self.chunks.append({
                    "source": file_path.name,
                    "content": current_chunk.strip(),
                    "added": datetime.utcnow().isoformat()
                })
                added += 1

            self.save()
            return added

        except Exception as e:
            logger.error(f"Error ingesting {file_path}: {e}")
            return 0

    def search(self, query: str, limit: int = 5) -> list:
        """Simple keyword search"""
        query_words = query.lower().split()
        scored = []

        for chunk in self.chunks:
            content_lower = chunk["content"].lower()
            score = sum(1 for word in query_words if word in content_lower)
            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:limit]]

    def build_context(self, query: str, max_chars: int = 3000) -> str:
        """Build context string for RAG"""
        relevant = self.search(query, limit=5)
        parts = []
        total = 0

        for chunk in relevant:
            if total + len(chunk["content"]) > max_chars:
                break
            parts.append(f"[From: {chunk['source']}]\n{chunk['content']}")
            total += len(chunk["content"])

        return "\n\n---\n\n".join(parts)

    def get_stats(self) -> Dict:
        """Get knowledge base stats"""
        sources = set(c["source"] for c in self.chunks)
        return {
            "total_chunks": len(self.chunks),
            "total_characters": sum(len(c["content"]) for c in self.chunks),
            "documents": list(sources)
        }

# ═══════════════════════════════════════════════════════════════════════════════
# SIMPLE USER AUTH
# ═══════════════════════════════════════════════════════════════════════════════

class SimpleAuth:
    """Minimal API key auth"""

    def __init__(self, keys_file: Path = None):
        self.keys_file = keys_file or (GENESIS_HOME / "api_keys.json")
        self.keys = {}  # api_key -> {tier, usage}
        self.load()

    def load(self):
        if self.keys_file.exists():
            self.keys = json.loads(self.keys_file.read_text())

    def save(self):
        self.keys_file.parent.mkdir(parents=True, exist_ok=True)
        self.keys_file.write_text(json.dumps(self.keys, indent=2))

    def create_key(self, tier: str = "free") -> str:
        """Create new API key"""
        import hashlib, secrets
        key = f"ghost_{secrets.token_hex(16)}"
        self.keys[key] = {
            "tier": tier,
            "created": datetime.utcnow().isoformat(),
            "requests_today": 0,
            "last_reset": datetime.utcnow().date().isoformat()
        }
        self.save()
        return key

    def validate(self, key: str) -> tuple:
        """Validate key, return (valid, tier, error)"""
        if not key:
            return False, None, "No API key provided"
        if key not in self.keys:
            return False, None, "Invalid API key"

        info = self.keys[key]

        # Reset daily counter if new day
        today = datetime.utcnow().date().isoformat()
        if info.get("last_reset") != today:
            info["requests_today"] = 0
            info["last_reset"] = today
            self.save()

        # Check limits
        limits = {"free": 20, "trial": 100, "paid": 1000, "staker": 999999}
        limit = limits.get(info["tier"], 20)

        if info["requests_today"] >= limit:
            return False, info["tier"], f"Rate limit exceeded ({limit}/day)"

        # Increment
        info["requests_today"] += 1
        self.save()

        return True, info["tier"], None

# ═══════════════════════════════════════════════════════════════════════════════
# WEB SERVER
# ═══════════════════════════════════════════════════════════════════════════════

def create_app():
    """Create FastAPI app"""
    try:
        from fastapi import FastAPI, HTTPException, Header, Query, UploadFile, File
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel
    except ImportError:
        logger.error("FastAPI not installed. Run: pip install fastapi uvicorn")
        return None

    app = FastAPI(
        title="GH0ST_B0Y LLM Server",
        description="Standalone LLM server - In Memory of GHOST",
        version="1.0.0"
    )

    # CORS for web access
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Initialize components
    llm = LocalLLM()
    kb = SimpleKnowledgeBase()
    auth = SimpleAuth()

    class GenerateRequest(BaseModel):
        prompt: str
        max_tokens: int = 512
        temperature: float = 0.7
        use_context: bool = False

    @app.get("/")
    async def root():
        return {
            "name": "GH0ST_B0Y LLM Server",
            "status": "running",
            "memorial": "In Memory of GHOST - April 7, 2025"
        }

    @app.get("/status")
    async def status():
        return {
            "llm": llm.get_stats(),
            "knowledge": kb.get_stats(),
            "users": len(auth.keys)
        }

    @app.post("/generate")
    async def generate(
        request: GenerateRequest,
        x_api_key: str = Header(None, alias="X-API-Key")
    ):
        # Validate
        valid, tier, error = auth.validate(x_api_key)
        if not valid:
            raise HTTPException(status_code=401, detail=error)

        # Adjust limits by tier
        max_tokens = min(request.max_tokens, {
            "free": 256, "trial": 512, "paid": 2048, "staker": 4096
        }.get(tier, 256))

        # Build context if requested
        context = ""
        if request.use_context:
            context = kb.build_context(request.prompt)

        # Generate
        if context:
            system = f"Use this context to help answer:\n\n{context}"
            result = llm.generate(request.prompt, max_tokens, request.temperature, system)
        else:
            result = llm.generate(request.prompt, max_tokens, request.temperature)

        return {
            "result": result,
            "tier": tier,
            "tokens_used": len(result.split()) * 1.3  # Rough estimate
        }

    @app.get("/search")
    async def search(
        q: str = Query(..., description="Search query"),
        limit: int = Query(5, le=20)
    ):
        results = kb.search(q, limit)
        return {"query": q, "results": results}

    @app.post("/ingest")
    async def ingest(
        file: UploadFile = File(...),
        x_api_key: str = Header(None, alias="X-API-Key")
    ):
        valid, tier, error = auth.validate(x_api_key)
        if not valid:
            raise HTTPException(status_code=401, detail=error)

        if tier not in ["paid", "staker"]:
            raise HTTPException(status_code=403, detail="Ingestion requires paid tier")

        # Save and ingest
        temp_path = GENESIS_HOME / "temp" / file.filename
        temp_path.parent.mkdir(parents=True, exist_ok=True)

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        chunks = kb.add_document(temp_path)
        temp_path.unlink()  # Clean up

        return {"filename": file.filename, "chunks_added": chunks}

    @app.post("/create-key")
    async def create_key(tier: str = "free"):
        """Create a new API key (for testing - would be protected in prod)"""
        key = auth.create_key(tier)
        return {"api_key": key, "tier": tier}

    return app, llm, kb

# ═══════════════════════════════════════════════════════════════════════════════
# SETUP & MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def setup():
    """First-time setup - download model and ingest docs"""
    print(BANNER)
    print("Running first-time setup...\n")

    # 1. Create directories
    print("[1/4] Creating directories...")
    dirs = [
        GENESIS_HOME / "models" / "quantized",
        GENESIS_HOME / "knowledge",
        GENESIS_HOME / "temp",
        GENESIS_HOME / "logs"
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    print("      Done")

    # 2. Install dependencies
    print("[2/4] Checking dependencies...")
    deps = ["llama-cpp-python", "fastapi", "uvicorn", "PyPDF2"]
    for dep in deps:
        try:
            __import__(dep.replace("-", "_").split("[")[0])
            print(f"      {dep}: OK")
        except ImportError:
            print(f"      Installing {dep}...")
            os.system(f"{sys.executable} -m pip install {dep} -q")

    # 3. Download model
    print("[3/4] Downloading model (this may take a while)...")
    from genesis.serving.download_model import download_model
    model_path = download_model("deepseek-coder-6.7b")

    if not model_path:
        print("      FAILED - Please download manually")
        print("      Try: python -m genesis.serving.download_model --model deepseek-coder-6.7b")
    else:
        print(f"      Model: {model_path}")

    # 4. Ingest documentation
    print("[4/4] Ingesting documentation...")
    kb = SimpleKnowledgeBase()
    docs_dir = Path.home() / "Documents" / "wattx-llm"

    if docs_dir.exists():
        for ext in ['*.md', '*.pdf', '*.txt']:
            for f in docs_dir.rglob(ext):
                chunks = kb.add_document(f)
                if chunks > 0:
                    print(f"      {f.name}: {chunks} chunks")

    print(f"\n      Total: {kb.get_stats()['total_chunks']} chunks from {len(kb.get_stats()['documents'])} documents")

    # 5. Create initial API key
    auth = SimpleAuth()
    key = auth.create_key("staker")  # Give yourself full access
    print(f"\n[DONE] Your API key: {key}")
    print("\nStart server with: python standalone_server.py")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="GH0ST_B0Y Standalone LLM Server")
    parser.add_argument("--setup", action="store_true", help="First-time setup")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=8420, help="Port to bind")
    parser.add_argument("--api-key", action="store_true", help="Generate new API key")
    args = parser.parse_args()

    if args.setup:
        setup()
        return

    if args.api_key:
        auth = SimpleAuth()
        key = auth.create_key("staker")
        print(f"New API key: {key}")
        return

    # Start server
    print(BANNER)

    app_tuple = create_app()
    if not app_tuple:
        return

    app, llm, kb = app_tuple

    # Pre-load model
    print("Loading model...")
    if not llm.load():
        print("\nNo model found! Run with --setup first:")
        print("  python standalone_server.py --setup")
        return

    print(f"\nKnowledge base: {kb.get_stats()['total_chunks']} chunks")
    print(f"\nServer starting at http://{args.host}:{args.port}")
    print(f"API docs at http://{args.host}:{args.port}/docs")
    print("\nPress Ctrl+C to stop\n")

    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")

if __name__ == "__main__":
    main()
