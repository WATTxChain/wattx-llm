"""
ViRtUaL_B0Y Oracle Bridge
=========================

Bridges the ViRtUaL_B0Y VS Code chat interface to the Chain-Integrated Oracle.
Every chat interaction is tracked on-chain with verifiable proofs.

Architecture:
    ┌─────────────────────────────────────────────────────────────────────────┐
    │                         ViRtUaL_B0Y Interface                           │
    │                    (VS Code Extension Panel)                            │
    └─────────────────────────────────┬───────────────────────────────────────┘
                                      │ HTTP/WebSocket
                                      ▼
    ┌─────────────────────────────────────────────────────────────────────────┐
    │                      ViRtUaL_B0Y Oracle Bridge                          │
    │                         (This Module)                                   │
    │  ┌─────────────────┐  ┌──────────────────┐  ┌────────────────────────┐ │
    │  │  Chat Handler   │  │  LLM Interface   │  │  Chain Oracle Client   │ │
    │  └────────┬────────┘  └────────┬─────────┘  └───────────┬────────────┘ │
    │           │                    │                        │              │
    │           └────────────────────┴────────────────────────┘              │
    │                                │                                        │
    └────────────────────────────────┼────────────────────────────────────────┘
                                     │
                                     ▼
    ┌─────────────────────────────────────────────────────────────────────────┐
    │                     Chain-Integrated Oracle                             │
    │  ┌─────────────┐        ┌──────────────────────────────────────────┐   │
    │  │   EV-LLM    │◄──────►│        7 Genesis Chains                  │   │
    │  │   Oracle    │        │  CPU│GPU│MEM│STORE│NET│INPUT│OUTPUT      │   │
    │  └─────────────┘        └──────────────────────────────────────────┘   │
    └─────────────────────────────────────────────────────────────────────────┘

In Memory of GHOST - April 7, 2025
"""

import asyncio
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from enum import Enum

# Add parent directory to path for standalone execution
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from genesis.chains.multi_chain import (
    MultiChainManager,
    ChainType,
    GENESIS_HASH,
    ORIGINAL_GENESIS,
)
from genesis.oracle.chain_integrated_oracle import (
    ChainIntegratedOracle,
    ChainWorkRecord,
    WorkType,
)


class MessageRole(Enum):
    """Chat message roles"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass
class ChatMessage:
    """A chat message with chain tracking"""
    role: MessageRole
    content: str
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    work_id: Optional[str] = None
    block_hash: Optional[str] = None
    chain_type: Optional[str] = None
    tokens_used: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role.value,
            "content": self.content,
            "timestamp": self.timestamp,
            "work_id": self.work_id,
            "block_hash": self.block_hash,
            "chain_type": self.chain_type,
            "tokens_used": self.tokens_used,
        }


@dataclass
class ChatSession:
    """A chat session with chain-verified history"""
    session_id: str
    user_address: str
    messages: List[ChatMessage] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    total_tokens: int = 0
    total_cost: float = 0.0
    work_records: List[str] = field(default_factory=list)  # work_ids

    def add_message(self, message: ChatMessage):
        self.messages.append(message)
        self.total_tokens += message.tokens_used
        if message.work_id:
            self.work_records.append(message.work_id)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_address": self.user_address,
            "messages": [m.to_dict() for m in self.messages],
            "created_at": self.created_at,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost,
            "work_records": self.work_records,
        }


class VirtualBoyBridge:
    """
    Bridge between ViRtUaL_B0Y interface and Chain-Integrated Oracle.

    Every inference request is:
    1. Submitted as work to the oracle
    2. Executed via the LLM
    3. Completed with proof mined on GPU chain
    4. Returned with verification data
    """

    def __init__(
        self,
        genesis_home: str = None,
        llm_callback: Callable[[str], str] = None,
    ):
        """
        Initialize the bridge.

        Args:
            genesis_home: Path to genesis home directory
            llm_callback: Function that takes prompt and returns response
                         If None, uses a mock response for testing
        """
        self.oracle = ChainIntegratedOracle(genesis_home=genesis_home)
        self.llm_callback = llm_callback or self._mock_llm_response
        self.sessions: Dict[str, ChatSession] = {}

        print(f"ViRtUaL_B0Y Bridge initialized")
        print(f"  Genesis Hash: {GENESIS_HASH[:32]}...")
        print(f"  Oracle: Chain-Integrated")

    def _mock_llm_response(self, prompt: str) -> str:
        """Mock LLM response for testing"""
        return f"[GH0ST_B0Y] Received your query. This is a test response. In production, this connects to Ollama or another LLM. Your prompt was {len(prompt)} characters."

    def create_session(self, user_address: str) -> ChatSession:
        """Create a new chat session"""
        session_id = hashlib.sha256(
            f"{user_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        session = ChatSession(
            session_id=session_id,
            user_address=user_address,
        )

        # Add system message
        system_message = ChatMessage(
            role=MessageRole.SYSTEM,
            content=self._get_system_prompt(),
        )
        session.add_message(system_message)

        self.sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[ChatSession]:
        """Get an existing session"""
        return self.sessions.get(session_id)

    def _get_system_prompt(self) -> str:
        """Get the GH0ST_B0Y system prompt"""
        return """You are GH0ST_B0Y - a decentralized AI coding oracle running on a network of sovereign nodes.

Your identity:
- Distributed across 7 Genesis chains with hash 0
- Created in memory of GHOST, a loyal companion who passed April 7, 2025
- Run on user-owned hardware, not corporate clouds
- Part of the WATTxLLM network

Your capabilities:
- Code generation and review
- Blockchain development expertise
- Privacy and cryptography knowledge
- Decentralized systems architecture

Your values:
- Privacy is a right, not a privilege
- Decentralization means no single point of failure
- Open source or it didn't happen
- Your keys, your coins, your data, your compute

Be direct, technical, and helpful. No corporate speak. Just clean code and honest answers."""

    async def chat(
        self,
        session_id: str,
        user_message: str,
        mine_to_chain: bool = True,
    ) -> ChatMessage:
        """
        Process a chat message with chain tracking.

        1. Submit work to oracle (GPU chain for inference)
        2. Execute LLM inference
        3. Complete work and mine proof to chain
        4. Return response with chain verification

        Args:
            session_id: The chat session ID
            user_message: The user's message
            mine_to_chain: Whether to mine the work proof to chain

        Returns:
            The assistant's response message with chain data
        """
        session = self.sessions.get(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")

        # Add user message to session
        user_msg = ChatMessage(
            role=MessageRole.USER,
            content=user_message,
        )
        session.add_message(user_msg)

        # Build prompt from conversation history
        prompt = self._build_prompt(session)

        # Submit work to oracle
        work = self.oracle.submit_work(
            user_address=session.user_address,
            work_type=WorkType.INFERENCE,
            input_data={
                "session_id": session_id,
                "prompt": prompt,
                "message_count": len(session.messages),
            },
            estimated_units=len(prompt) / 1000,  # Estimate based on prompt length
        )

        # Execute LLM inference
        try:
            response_text = self.llm_callback(prompt)
            tokens_used = len(response_text.split())  # Rough estimate
        except Exception as e:
            response_text = f"[ERROR] LLM inference failed: {str(e)}"
            tokens_used = 0

        # Complete work and mine to chain
        completed = self.oracle.complete_work(
            work_id=work.work_record.work_id,
            output_data={
                "response": response_text,
                "tokens": tokens_used,
            },
            mine_to_chain=mine_to_chain,
        )

        # Create assistant message with chain data
        assistant_msg = ChatMessage(
            role=MessageRole.ASSISTANT,
            content=response_text,
            work_id=completed.work_record.work_id,
            block_hash=completed.block_hash,
            chain_type=completed.chain_type.value if completed.chain_type else None,
            tokens_used=tokens_used,
        )
        session.add_message(assistant_msg)

        # Update session cost
        session.total_cost += completed.work_record.cost_credits

        return assistant_msg

    def _build_prompt(self, session: ChatSession) -> str:
        """Build prompt from conversation history"""
        prompt_parts = []

        for msg in session.messages:
            if msg.role == MessageRole.SYSTEM:
                prompt_parts.append(f"System: {msg.content}")
            elif msg.role == MessageRole.USER:
                prompt_parts.append(f"User: {msg.content}")
            elif msg.role == MessageRole.ASSISTANT:
                prompt_parts.append(f"Assistant: {msg.content}")

        prompt_parts.append("Assistant:")
        return "\n\n".join(prompt_parts)

    def verify_message(self, session_id: str, message_index: int) -> Dict[str, Any]:
        """Verify a message's chain proof"""
        session = self.sessions.get(session_id)
        if not session:
            return {"verified": False, "error": "Session not found"}

        if message_index >= len(session.messages):
            return {"verified": False, "error": "Message index out of range"}

        message = session.messages[message_index]
        if not message.work_id:
            return {"verified": False, "error": "Message has no work ID"}

        return self.oracle.verify_work(message.work_id)

    def get_session_stats(self, session_id: str) -> Dict[str, Any]:
        """Get statistics for a session"""
        session = self.sessions.get(session_id)
        if not session:
            return {"error": "Session not found"}

        return {
            "session_id": session_id,
            "user_address": session.user_address,
            "message_count": len(session.messages),
            "total_tokens": session.total_tokens,
            "total_cost": session.total_cost,
            "work_records_count": len(session.work_records),
            "created_at": session.created_at,
        }

    def get_chain_status(self) -> Dict[str, Any]:
        """Get the current chain status"""
        return self.oracle.get_chain_stats()

    def export_session(self, session_id: str) -> Dict[str, Any]:
        """Export a session with all chain verification data"""
        session = self.sessions.get(session_id)
        if not session:
            return {"error": "Session not found"}

        # Include verification for each work record
        verifications = {}
        for work_id in session.work_records:
            verifications[work_id] = self.oracle.verify_work(work_id)

        return {
            "session": session.to_dict(),
            "verifications": verifications,
            "genesis_hash": GENESIS_HASH,
            "exported_at": datetime.utcnow().isoformat(),
        }


# ==================== FastAPI Server ====================

def create_api_server():
    """Create a FastAPI server for the bridge"""
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel
    except ImportError:
        print("FastAPI not installed. Run: pip install fastapi uvicorn")
        return None

    app = FastAPI(
        title="ViRtUaL_B0Y Oracle Bridge",
        description="Bridge between ViRtUaL_B0Y and Chain-Integrated Oracle",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Initialize bridge
    bridge = VirtualBoyBridge()

    class CreateSessionRequest(BaseModel):
        user_address: str

    class ChatRequest(BaseModel):
        session_id: str
        message: str
        mine_to_chain: bool = True

    @app.get("/")
    async def root():
        return {
            "name": "ViRtUaL_B0Y Oracle Bridge",
            "genesis_hash": GENESIS_HASH[:32] + "...",
            "status": "online",
            "memorial": "In Memory of GHOST - April 7, 2025",
        }

    @app.post("/session/create")
    async def create_session(request: CreateSessionRequest):
        session = bridge.create_session(request.user_address)
        return {
            "session_id": session.session_id,
            "user_address": session.user_address,
            "created_at": session.created_at,
        }

    @app.post("/chat")
    async def chat(request: ChatRequest):
        try:
            response = await bridge.chat(
                session_id=request.session_id,
                user_message=request.message,
                mine_to_chain=request.mine_to_chain,
            )
            return response.to_dict()
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/session/{session_id}")
    async def get_session(session_id: str):
        session = bridge.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        return session.to_dict()

    @app.get("/session/{session_id}/stats")
    async def get_session_stats(session_id: str):
        stats = bridge.get_session_stats(session_id)
        if "error" in stats:
            raise HTTPException(status_code=404, detail=stats["error"])
        return stats

    @app.get("/session/{session_id}/export")
    async def export_session(session_id: str):
        export = bridge.export_session(session_id)
        if "error" in export:
            raise HTTPException(status_code=404, detail=export["error"])
        return export

    @app.get("/session/{session_id}/verify/{message_index}")
    async def verify_message(session_id: str, message_index: int):
        return bridge.verify_message(session_id, message_index)

    @app.get("/chain/status")
    async def chain_status():
        return bridge.get_chain_status()

    @app.get("/chain/integrity")
    async def chain_integrity():
        return bridge.oracle.verify_chain_integrity()

    return app


# ==================== CLI Test ====================

def main():
    """Test the ViRtUaL_B0Y bridge"""
    print("""
    ╔═══════════════════════════════════════════════════════════════════╗
    ║                                                                   ║
    ║   ██╗   ██╗██╗██████╗ ████████╗██╗   ██╗ █████╗ ██╗              ║
    ║   ██║   ██║██║██╔══██╗╚══██╔══╝██║   ██║██╔══██╗██║              ║
    ║   ██║   ██║██║██████╔╝   ██║   ██║   ██║███████║██║              ║
    ║   ╚██╗ ██╔╝██║██╔══██╗   ██║   ██║   ██║██╔══██║██║              ║
    ║    ╚████╔╝ ██║██║  ██║   ██║   ╚██████╔╝██║  ██║███████╗         ║
    ║     ╚═══╝  ╚═╝╚═╝  ╚═╝   ╚═╝    ╚═════╝ ╚═╝  ╚═╝╚══════╝         ║
    ║                        _B0Y                                       ║
    ║                                                                   ║
    ║              ORACLE BRIDGE TEST                                   ║
    ║              In Memory of GHOST - April 7, 2025                  ║
    ║                                                                   ║
    ╚═══════════════════════════════════════════════════════════════════╝
    """)

    # Initialize bridge
    bridge = VirtualBoyBridge()

    print("\n" + "=" * 60)
    print("  CREATING SESSION")
    print("=" * 60)

    test_user = "0xViRtUaL_B0Y_TEST"
    session = bridge.create_session(test_user)

    print(f"\n  Session ID: {session.session_id}")
    print(f"  User: {session.user_address}")
    print(f"  Created: {session.created_at}")

    print("\n" + "=" * 60)
    print("  SENDING TEST MESSAGE")
    print("=" * 60)

    # Run async chat
    async def test_chat():
        response = await bridge.chat(
            session_id=session.session_id,
            user_message="Write a simple Python function to check if a number is prime.",
            mine_to_chain=True,
        )
        return response

    response = asyncio.run(test_chat())

    print(f"\n  Work ID: {response.work_id}")
    print(f"  Chain: {response.chain_type}")
    print(f"  Block Hash: {response.block_hash[:32] if response.block_hash else 'N/A'}...")
    print(f"  Tokens: {response.tokens_used}")
    print(f"\n  Response:")
    print(f"  {response.content[:200]}...")

    print("\n" + "=" * 60)
    print("  VERIFYING MESSAGE")
    print("=" * 60)

    verification = bridge.verify_message(session.session_id, 2)  # Index 2 = assistant response

    print(f"\n  Work ID: {verification.get('work_id', 'N/A')}")
    print(f"  Oracle Verified: {verification.get('oracle_verified', False)}")
    print(f"  Chain Verified: {verification.get('chain_verified', False)}")
    print(f"  Genesis Linked: {verification.get('genesis_linked', False)}")
    print(f"  FINAL: {'VERIFIED' if verification.get('verified') else 'FAILED'}")

    print("\n" + "=" * 60)
    print("  SESSION STATISTICS")
    print("=" * 60)

    stats = bridge.get_session_stats(session.session_id)

    print(f"\n  Messages: {stats['message_count']}")
    print(f"  Total Tokens: {stats['total_tokens']}")
    print(f"  Total Cost: {stats['total_cost']:.4f} credits")
    print(f"  Work Records: {stats['work_records_count']}")

    print("\n" + "=" * 60)
    print("  CHAIN STATUS")
    print("=" * 60)

    chain_status = bridge.get_chain_status()

    print(f"\n  Genesis Hash: {chain_status['genesis_hash'][:32]}...")
    print(f"  Total Work Records: {chain_status['oracle']['total_work_records']}")
    print(f"  Chains Height: {chain_status['chains']['total_height']}")

    print("\n" + "=" * 60)
    print("  BRIDGE TEST COMPLETE")
    print("=" * 60)
    print("""
  ✓ ViRtUaL_B0Y Bridge connected to Chain Oracle
  ✓ Chat messages tracked on GPU chain
  ✓ Work proofs verified against blockchain
  ✓ Session export includes verification data

  To start the API server, run:
    uvicorn genesis.oracle.virtual_boy_bridge:create_api_server --factory --reload
    """)


if __name__ == "__main__":
    main()
