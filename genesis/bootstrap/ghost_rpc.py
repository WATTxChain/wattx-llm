"""
GHOST Blockchain RPC Client

Connects to a local GHOST node for:
- Transaction verification (payment confirmations)
- Address validation
- Data encryption via RingCT
- Stealth address generation for view keys
"""

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import base64

logger = logging.getLogger(__name__)

# Default GHOST RPC configuration
DEFAULT_RPC_HOST = "127.0.0.1"
DEFAULT_RPC_PORT = 51725  # GHOST default RPC port
DEFAULT_RPC_USER = ""
DEFAULT_RPC_PASS = ""


@dataclass
class GhostRPCConfig:
    """Configuration for GHOST RPC connection"""
    host: str = DEFAULT_RPC_HOST
    port: int = DEFAULT_RPC_PORT
    user: str = DEFAULT_RPC_USER
    password: str = DEFAULT_RPC_PASS
    use_ssl: bool = False

    @property
    def url(self) -> str:
        protocol = "https" if self.use_ssl else "http"
        return f"{protocol}://{self.host}:{self.port}"

    @classmethod
    def from_env(cls) -> "GhostRPCConfig":
        """Load config from environment variables"""
        return cls(
            host=os.environ.get("GHOST_RPC_HOST", DEFAULT_RPC_HOST),
            port=int(os.environ.get("GHOST_RPC_PORT", DEFAULT_RPC_PORT)),
            user=os.environ.get("GHOST_RPC_USER", DEFAULT_RPC_USER),
            password=os.environ.get("GHOST_RPC_PASS", DEFAULT_RPC_PASS),
            use_ssl=os.environ.get("GHOST_RPC_SSL", "").lower() == "true",
        )


class GhostRPCError(Exception):
    """Error from GHOST RPC call"""
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"GHOST RPC Error {code}: {message}")


class GhostRPC:
    """
    GHOST blockchain RPC client.

    Provides methods for:
    - Transaction queries
    - Address operations
    - Wallet functions (if wallet loaded)
    - Blockchain info
    """

    def __init__(self, config: Optional[GhostRPCConfig] = None):
        self.config = config or GhostRPCConfig.from_env()
        self._request_id = 0
        logger.info(f"GhostRPC initialized for {self.config.url}")

    def _call(self, method: str, params: List[Any] = None) -> Any:
        """Make an RPC call to the GHOST node"""
        self._request_id += 1

        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params or [],
        }

        headers = {
            "Content-Type": "application/json",
        }

        # Add auth if configured
        if self.config.user and self.config.password:
            credentials = f"{self.config.user}:{self.config.password}"
            encoded = base64.b64encode(credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"

        try:
            request = Request(
                self.config.url,
                data=json.dumps(payload).encode(),
                headers=headers,
                method="POST",
            )

            with urlopen(request, timeout=30) as response:
                result = json.loads(response.read().decode())

                if "error" in result and result["error"]:
                    error = result["error"]
                    raise GhostRPCError(
                        error.get("code", -1),
                        error.get("message", "Unknown error"),
                    )

                return result.get("result")

        except HTTPError as e:
            logger.error(f"HTTP Error: {e.code} {e.reason}")
            raise GhostRPCError(e.code, str(e.reason))
        except URLError as e:
            logger.error(f"Connection Error: {e.reason}")
            raise GhostRPCError(-1, f"Connection failed: {e.reason}")
        except Exception as e:
            logger.error(f"RPC Error: {e}")
            raise

    # ========== Blockchain Info ==========

    def get_blockchain_info(self) -> Dict[str, Any]:
        """Get blockchain information"""
        return self._call("getblockchaininfo")

    def get_block_count(self) -> int:
        """Get current block height"""
        return self._call("getblockcount")

    def get_best_block_hash(self) -> str:
        """Get hash of best (latest) block"""
        return self._call("getbestblockhash")

    def get_network_info(self) -> Dict[str, Any]:
        """Get network information"""
        return self._call("getnetworkinfo")

    # ========== Transaction Operations ==========

    def get_transaction(self, txid: str, verbose: bool = True) -> Dict[str, Any]:
        """Get transaction details"""
        return self._call("gettransaction", [txid, verbose])

    def get_raw_transaction(self, txid: str, verbose: bool = True) -> Dict[str, Any]:
        """Get raw transaction data"""
        return self._call("getrawtransaction", [txid, verbose])

    def get_tx_confirmations(self, txid: str) -> int:
        """Get number of confirmations for a transaction"""
        try:
            tx = self.get_transaction(txid)
            return tx.get("confirmations", 0)
        except GhostRPCError as e:
            if e.code == -5:  # TX not found
                return 0
            raise

    def verify_payment(
        self,
        txid: str,
        to_address: str,
        min_amount: float,
        min_confirmations: int = 6,
    ) -> Dict[str, Any]:
        """
        Verify a payment was made to an address.

        Returns verification result with details.
        """
        try:
            tx = self.get_raw_transaction(txid, verbose=True)

            confirmations = tx.get("confirmations", 0)
            vout = tx.get("vout", [])

            # Check outputs for payment to address
            amount_received = 0.0
            for output in vout:
                script_pub_key = output.get("scriptPubKey", {})
                addresses = script_pub_key.get("addresses", [])

                if to_address in addresses:
                    amount_received += output.get("value", 0)

            return {
                "verified": (
                    amount_received >= min_amount and
                    confirmations >= min_confirmations
                ),
                "txid": txid,
                "to_address": to_address,
                "amount_received": amount_received,
                "required_amount": min_amount,
                "confirmations": confirmations,
                "required_confirmations": min_confirmations,
                "block_hash": tx.get("blockhash"),
                "time": tx.get("time"),
            }

        except GhostRPCError as e:
            return {
                "verified": False,
                "txid": txid,
                "error": str(e),
                "confirmations": 0,
            }

    # ========== Address Operations ==========

    def validate_address(self, address: str) -> Dict[str, Any]:
        """Validate a GHOST address"""
        return self._call("validateaddress", [address])

    def get_address_info(self, address: str) -> Dict[str, Any]:
        """Get information about an address (requires wallet)"""
        return self._call("getaddressinfo", [address])

    # ========== Stealth/Privacy Operations ==========

    def get_new_stealth_address(self, label: str = "") -> str:
        """
        Generate a new stealth address (requires wallet).

        Stealth addresses provide receiver privacy.
        """
        return self._call("getnewstealthaddress", [label])

    def derive_stealth_address(
        self,
        scan_pubkey: str,
        spend_pubkey: str,
    ) -> Dict[str, Any]:
        """Derive a stealth address from public keys"""
        return self._call("derivestealthaddress", [scan_pubkey, spend_pubkey])

    # ========== Wallet Operations (if available) ==========

    def get_wallet_info(self) -> Dict[str, Any]:
        """Get wallet information"""
        return self._call("getwalletinfo")

    def get_balance(self) -> float:
        """Get wallet balance"""
        return self._call("getbalance")

    def list_unspent(
        self,
        min_conf: int = 1,
        max_conf: int = 9999999,
        addresses: List[str] = None,
    ) -> List[Dict[str, Any]]:
        """List unspent transaction outputs"""
        return self._call("listunspent", [min_conf, max_conf, addresses or []])

    def send_to_address(
        self,
        address: str,
        amount: float,
        comment: str = "",
        subtractfee: bool = False,
    ) -> str:
        """
        Send GHOST to an address (requires unlocked wallet).

        Returns transaction ID.
        """
        return self._call("sendtoaddress", [address, amount, comment, "", subtractfee])

    # ========== RingCT Operations ==========

    def send_anon_to_anon(
        self,
        outputs: List[Dict[str, Any]],
        ringsize: int = 5,
    ) -> str:
        """
        Send using RingCT (anonymous to anonymous).

        outputs: [{"address": "...", "amount": ...}, ...]
        """
        return self._call("sendtypeto", ["anon", "anon", outputs, "", "", ringsize])

    # ========== Data Operations (OP_RETURN) ==========

    def create_raw_op_return(self, data: bytes) -> str:
        """
        Create a raw transaction with OP_RETURN data.

        Used for storing code block references on chain.
        Max 80 bytes standard, some nodes accept more.
        """
        hex_data = data.hex()
        return self._call("createrawtransaction", [[], {"data": hex_data}])

    # ========== Connection Test ==========

    def test_connection(self) -> Dict[str, Any]:
        """Test connection to GHOST node"""
        try:
            info = self.get_blockchain_info()
            return {
                "connected": True,
                "chain": info.get("chain"),
                "blocks": info.get("blocks"),
                "headers": info.get("headers"),
                "verification_progress": info.get("verificationprogress"),
            }
        except Exception as e:
            return {
                "connected": False,
                "error": str(e),
            }


# ========== Helper Functions ==========

def create_view_key_from_stealth(rpc: GhostRPC, label: str = "wattx_llm") -> Dict[str, str]:
    """
    Create a view key pair using GHOST stealth address system.

    The scan key becomes the view key (can see but not spend).
    The spend key is kept secret.
    """
    try:
        # Generate new stealth address
        stealth_addr = rpc.get_new_stealth_address(label)

        # Get address info to extract keys
        info = rpc.get_address_info(stealth_addr)

        return {
            "stealth_address": stealth_addr,
            "scan_pubkey": info.get("scan_pubkey", ""),  # This is the view key
            "spend_pubkey": info.get("spend_pubkey", ""),
            "label": label,
        }
    except GhostRPCError as e:
        logger.error(f"Failed to create view key: {e}")
        return {}


def verify_dev_fund_payment(
    rpc: GhostRPC,
    txid: str,
    dev_fund_address: str = "GKbEmkFFRq79w1tqwCKDjHhevfGeAo8mHj",
    required_amount: float = 100.0,
) -> Dict[str, Any]:
    """Verify a payment to the GH0ST_B0Y dev fund"""
    return rpc.verify_payment(
        txid=txid,
        to_address=dev_fund_address,
        min_amount=required_amount,
        min_confirmations=6,
    )


# Singleton instance
_ghost_rpc: Optional[GhostRPC] = None


def get_ghost_rpc(config: Optional[GhostRPCConfig] = None) -> GhostRPC:
    """Get or create the GHOST RPC client"""
    global _ghost_rpc
    if _ghost_rpc is None or config is not None:
        _ghost_rpc = GhostRPC(config)
    return _ghost_rpc
