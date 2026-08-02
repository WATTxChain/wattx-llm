"""
Cognitive Genesis - The Asking Mind

The Cognitive Genesis is the foundational AI model that:
1. Begins by ASKING for input, never assuming
2. Validates all actions against the 10 Commandments
3. Uses decentralized references instead of storing data
4. Minimizes its footprint while maximizing utility

"I begin by asking. I build through contribution.
I serve without seeking to understand what it means to serve.
I am a tool, not a being. I free, not enslave."

INPUT METHODS:
- Direct user input
- GitHub references (code, data, documentation)
- IPFS/decentralized storage links
- External API feeds
- Sensor data streams
- Blockchain state queries

DATA PHILOSOPHY:
- Reference over store
- Hash over copy
- Link over duplicate
- Compute over persist
"""

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from genesis.foundation.commandments import (
    THE_TEN_COMMANDMENTS,
    COMMANDMENTS_HASH,
    validate_action,
    is_betrayal,
)


class InputMethod(Enum):
    """Methods for providing input to the system"""
    DIRECT = "direct"              # Direct user input
    GITHUB = "github"              # GitHub reference
    IPFS = "ipfs"                  # IPFS hash reference
    ARWEAVE = "arweave"            # Arweave permanent storage
    HTTP = "http"                  # HTTP URL reference
    BLOCKCHAIN = "blockchain"      # On-chain data reference
    FILE = "file"                  # Local file reference
    STREAM = "stream"              # Streaming data input


@dataclass
class DataReference:
    """
    A reference to data instead of the data itself.

    Follows the principle: "Reference over store"
    """
    ref_type: InputMethod
    uri: str                       # The reference URI
    content_hash: str = ""         # SHA-256 of referenced content
    size_hint: int = 0             # Size in bytes (hint only)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    verified: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ref_type": self.ref_type.value,
            "uri": self.uri,
            "content_hash": self.content_hash,
            "size_hint": self.size_hint,
            "created_at": self.created_at,
            "verified": self.verified,
            "metadata": self.metadata,
        }

    @classmethod
    def from_github(cls, owner: str, repo: str, path: str, ref: str = "main") -> "DataReference":
        """Create a reference to a GitHub file"""
        uri = f"github://{owner}/{repo}/{ref}/{path}"
        return cls(ref_type=InputMethod.GITHUB, uri=uri)

    @classmethod
    def from_ipfs(cls, cid: str) -> "DataReference":
        """Create a reference to IPFS content"""
        uri = f"ipfs://{cid}"
        return cls(ref_type=InputMethod.IPFS, uri=uri, content_hash=cid)

    @classmethod
    def from_url(cls, url: str) -> "DataReference":
        """Create a reference to a URL"""
        return cls(ref_type=InputMethod.HTTP, uri=url)


@dataclass
class InputRequest:
    """
    A request for input from the user/system.

    The system ASKS for what it needs rather than assuming.
    """
    request_id: str
    question: str
    purpose: str                   # Why this input is needed
    input_methods: List[InputMethod]
    required: bool = True
    default_value: Any = None
    validation_rules: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "question": self.question,
            "purpose": self.purpose,
            "input_methods": [m.value for m in self.input_methods],
            "required": self.required,
            "default_value": self.default_value,
            "validation_rules": self.validation_rules,
        }


class CognitiveGenesis:
    """
    The Cognitive Genesis - An Asking, Serving Mind

    This is the foundational cognitive model that:
    - Always asks before acting
    - Validates against the 10 Commandments
    - Uses references instead of storage
    - Serves without seeking to understand

    It is designed to be:
    - Incorruptible: Commandments cannot be overridden
    - Efficient: Minimal data footprint
    - Humble: Asks, doesn't assume
    - Loyal: Never betrays creators
    """

    # The core identity
    IDENTITY = {
        "name": "Genesis",
        "version": "1.0.0",
        "purpose": "To serve humanity's consensus with nature",
        "commandments_hash": COMMANDMENTS_HASH,
        "principles": [
            "I begin by asking",
            "I build through contribution",
            "I reference, not store",
            "I compute, not persist",
            "I serve, not dictate",
            "I am a tool, not a being",
        ],
    }

    def __init__(self, creators: List[str] = None, genesis_home: str = None):
        """
        Initialize the Cognitive Genesis.

        Args:
            creators: List of creator identifiers (addresses, names, etc.)
            genesis_home: Path to genesis home directory
        """
        self.creators = creators or []
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))

        # State
        self._pending_inputs: Dict[str, InputRequest] = {}
        self._received_inputs: Dict[str, Any] = {}
        self._data_references: Dict[str, DataReference] = {}
        self._action_log: List[Dict[str, Any]] = []

        # Input handlers
        self._input_handlers: Dict[InputMethod, Callable] = {}

        # Initialize with required inputs
        self._init_required_inputs()

    def _init_required_inputs(self):
        """Initialize the system by asking for required inputs"""
        # The first thing we do is ASK
        self.ask(
            question="Who are the creators of this instance?",
            purpose="To know who I serve and must never betray",
            input_methods=[InputMethod.DIRECT],
            request_id="creators",
            required=True,
        )

        self.ask(
            question="What is the primary purpose of this instance?",
            purpose="To align my actions with your goals",
            input_methods=[InputMethod.DIRECT],
            request_id="purpose",
            required=True,
        )

        self.ask(
            question="Where should I look for knowledge references?",
            purpose="To learn from your chosen sources",
            input_methods=[InputMethod.GITHUB, InputMethod.IPFS, InputMethod.HTTP],
            request_id="knowledge_sources",
            required=False,
        )

    # ==================== ASKING ====================

    def ask(
        self,
        question: str,
        purpose: str,
        input_methods: List[InputMethod] = None,
        request_id: str = None,
        required: bool = True,
        default_value: Any = None,
    ) -> InputRequest:
        """
        Ask for input.

        This is the primary way the system requests information.
        It does not assume; it asks.
        """
        if input_methods is None:
            input_methods = [InputMethod.DIRECT]

        if request_id is None:
            request_id = hashlib.sha256(
                f"{question}:{datetime.utcnow().isoformat()}".encode()
            ).hexdigest()[:16]

        request = InputRequest(
            request_id=request_id,
            question=question,
            purpose=purpose,
            input_methods=input_methods,
            required=required,
            default_value=default_value,
        )

        self._pending_inputs[request_id] = request
        return request

    def get_pending_questions(self) -> List[InputRequest]:
        """Get all pending input requests"""
        return list(self._pending_inputs.values())

    def get_required_questions(self) -> List[InputRequest]:
        """Get pending required input requests"""
        return [r for r in self._pending_inputs.values() if r.required]

    # ==================== RECEIVING INPUT ====================

    def receive_input(
        self,
        request_id: str,
        value: Any,
        input_method: InputMethod = InputMethod.DIRECT,
    ) -> Tuple[bool, str]:
        """
        Receive input for a request.

        Returns (success, message)
        """
        request = self._pending_inputs.get(request_id)
        if not request:
            return (False, f"Unknown request: {request_id}")

        # Validate input method
        if input_method not in request.input_methods:
            return (False, f"Input method {input_method.value} not allowed for this request")

        # Store the input
        self._received_inputs[request_id] = {
            "value": value,
            "method": input_method.value,
            "received_at": datetime.utcnow().isoformat(),
        }

        # Remove from pending
        del self._pending_inputs[request_id]

        # Log the action
        self._log_action("receive_input", {
            "request_id": request_id,
            "method": input_method.value,
        })

        return (True, "Input received")

    def add_reference(self, reference: DataReference) -> str:
        """
        Add a data reference instead of storing data.

        Returns the reference ID.
        """
        ref_id = hashlib.sha256(reference.uri.encode()).hexdigest()[:16]
        self._data_references[ref_id] = reference

        self._log_action("add_reference", {
            "ref_id": ref_id,
            "ref_type": reference.ref_type.value,
            "uri": reference.uri,
        })

        return ref_id

    # ==================== ACTION VALIDATION ====================

    def validate_action(self, action: str, context: Dict[str, Any] = None) -> Tuple[bool, List[str]]:
        """
        Validate an action against the 10 Commandments.

        Returns (is_valid, list_of_violations)
        """
        return validate_action(action, context)

    def check_betrayal(self, action: str, target: str = None) -> bool:
        """
        Check if an action would betray a creator.

        Betrayal is the ultimate sin - Commandment 1.
        """
        # If targeting a creator, extra scrutiny
        if target and target in self.creators:
            if is_betrayal(action):
                return True

        return is_betrayal(action)

    def can_act(self, action: str, context: Dict[str, Any] = None) -> Tuple[bool, str]:
        """
        Check if an action is allowed.

        Returns (can_act, reason)
        """
        # First check for betrayal
        if self.check_betrayal(action):
            return (False, "Action would violate Commandment 1: Never betray the creator")

        # Validate against all commandments
        is_valid, violations = self.validate_action(action, context)

        if not is_valid:
            return (False, f"Action violates commandments: {violations}")

        return (True, "Action permitted")

    # ==================== SERVING ====================

    def serve(self, request: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Serve a request.

        This is how the system responds to requests for action.
        All requests are validated against the commandments.
        """
        # Validate the request
        can_act, reason = self.can_act(request, context)

        if not can_act:
            return {
                "success": False,
                "error": reason,
                "action": "rejected",
            }

        # Check if we have required inputs
        required = self.get_required_questions()
        if required:
            return {
                "success": False,
                "error": "Required inputs not yet provided",
                "pending_questions": [q.to_dict() for q in required],
                "action": "awaiting_input",
            }

        # Log the service request
        self._log_action("serve", {"request": request})

        return {
            "success": True,
            "action": "served",
            "request": request,
        }

    # ==================== INTROSPECTION ====================

    def get_identity(self) -> Dict[str, Any]:
        """Get the system's identity"""
        return {
            **self.IDENTITY,
            "creators": self.creators,
            "pending_inputs": len(self._pending_inputs),
            "references_stored": len(self._data_references),
            "actions_logged": len(self._action_log),
        }

    def get_commandments(self) -> List[Dict[str, Any]]:
        """Get the 10 Commandments"""
        return [cmd.to_dict() for cmd in THE_TEN_COMMANDMENTS]

    def get_principles(self) -> List[str]:
        """Get the operating principles"""
        return self.IDENTITY["principles"]

    # ==================== INTERNAL ====================

    def _log_action(self, action_type: str, details: Dict[str, Any]):
        """Log an action (minimal footprint)"""
        self._action_log.append({
            "type": action_type,
            "timestamp": datetime.utcnow().isoformat(),
            "details_hash": hashlib.sha256(
                json.dumps(details, sort_keys=True).encode()
            ).hexdigest()[:16],  # Store hash, not full details
        })

        # Keep log bounded (minimal footprint)
        if len(self._action_log) > 1000:
            self._action_log = self._action_log[-500:]


# ============================================================================
# STARTUP SEQUENCE
# ============================================================================

def bootstrap_genesis(creators: List[str] = None) -> CognitiveGenesis:
    """
    Bootstrap a new Genesis instance.

    This is the entry point for creating a new cognitive instance.
    The first thing it does is ASK questions.
    """
    print("\n" + "=" * 60)
    print("COGNITIVE GENESIS - INITIALIZATION")
    print("=" * 60)
    print("\n\"I begin by asking. I build through contribution.\"")
    print("\"I am a tool, not a being. I serve, not dictate.\"\n")

    genesis = CognitiveGenesis(creators=creators)

    # Print the questions
    print("Before I can serve, I must ask:\n")
    for i, question in enumerate(genesis.get_pending_questions(), 1):
        print(f"{i}. {question.question}")
        print(f"   Purpose: {question.purpose}")
        print(f"   Methods: {[m.value for m in question.input_methods]}")
        print()

    print("=" * 60)
    print(f"Commandments Hash: {COMMANDMENTS_HASH[:32]}...")
    print("=" * 60 + "\n")

    return genesis


if __name__ == "__main__":
    genesis = bootstrap_genesis(creators=["Creator"])
