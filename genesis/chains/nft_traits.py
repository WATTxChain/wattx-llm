#!/usr/bin/env python3
"""
Mining Game NFT Trait Integration for ViRtUaL_B0Y
═══════════════════════════════════════════════════════════════════════════════

Reads NFT traits from Mining Game contracts on Polygon and Altcoinchain,
and applies them as mining modifiers for the X25X 7-chain system.

Contracts:
  Polygon:
    NFTs:     0x970a8b10147e3459d3cbf56329b76ac18d329728
    WATT:     0xE960d5076cd3169C343Ee287A2c3380A222e5839
    Staking:  0xcbfcA68D10B2ec60a0FB2Bc58F7F0Bfd32CD5275

  Altcoinchain:
    NFTs:     0xf9670e5D46834561813CA79854B3d7147BBbFfb2
    WATT:     0x6645143e49B3a15d8F205658903a55E520444698
    Staking:  0xe463045318393095F11ed39f1a98332aBCc1A7b1

Specs Number Format:
  Generation | Component | Hashrate | Wattage | StakeWeight | Efficiency | LuckBoost
      0          00         0000       0000        000           00          00

Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9
In Memory of GHOST - April 7, 2025
"""

import json
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

# Web3 imports
try:
    from web3 import Web3
    WEB3_AVAILABLE = True
except ImportError:
    WEB3_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════════════════
# Contract Addresses
# ═══════════════════════════════════════════════════════════════════════════════

class Chain(Enum):
    POLYGON = "polygon"
    ALTCOINCHAIN = "altcoinchain"


CONTRACTS = {
    Chain.POLYGON: {
        "nft": "0x970a8b10147e3459d3cbf56329b76ac18d329728",
        "watt": "0xE960d5076cd3169C343Ee287A2c3380A222e5839",
        "staking": "0xcbfcA68D10B2ec60a0FB2Bc58F7F0Bfd32CD5275",
        "rpc": "https://polygon-rpc.com",
        "chain_id": 137,
    },
    Chain.ALTCOINCHAIN: {
        "nft": "0xf9670e5D46834561813CA79854B3d7147BBbFfb2",
        "watt": "0x6645143e49B3a15d8F205658903a55E520444698",
        "staking": "0xe463045318393095F11ed39f1a98332aBCc1A7b1",
        "rpc": "https://rpc.altcoinchain.org",  # Update with actual RPC
        "chain_id": 2330,  # Update with actual chain ID
    },
}


# ═══════════════════════════════════════════════════════════════════════════════
# Component Types
# ═══════════════════════════════════════════════════════════════════════════════

class ComponentType(Enum):
    GENESIS_BADGE = 1  # Special badge with luck/efficiency bonuses
    GAMING_PC = 2      # Free mint starter PC
    CPU = 3            # Processor components
    GPU = 4            # Graphics card components
    MOTHERBOARD = 5    # Motherboard components
    RAM = 6            # Memory components
    PSU = 7            # Power supply
    CASE = 8           # Case/chassis
    COOLING = 9        # Cooling solutions
    STORAGE = 10       # Storage drives


COMPONENT_NAMES = {
    1: "Genesis Badge",
    2: "Gaming PC",
    3: "CPU",
    4: "GPU",
    5: "Motherboard",
    6: "RAM",
    7: "PSU",
    8: "Case",
    9: "Cooling",
    10: "Storage",
}


# ═══════════════════════════════════════════════════════════════════════════════
# NFT Traits Data Structure
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class NFTTraits:
    """Decoded traits from a Mining Game NFT specs number."""
    token_id: int
    generation: int
    component_type: int
    component_name: str
    hashrate: int           # Mining hashrate bonus
    wattage: int            # Power consumption
    stake_weight: int       # Staking weight multiplier
    efficiency: int         # Efficiency multiplier (reduces watt cost)
    luck_boost: int         # Luck bonus for rare finds
    raw_specs: int          # Original encoded specs
    chain: str              # polygon or altcoinchain

    @classmethod
    def from_specs(cls, token_id: int, specs: int, chain: str = "polygon") -> "NFTTraits":
        """Decode specs number into traits."""
        # Convert to string and pad to 18 digits
        specs_str = str(specs).zfill(18)

        # Parse each field from the specs string
        # Format: G CC HHHH WWWW SSS EE LL
        generation = int(specs_str[0])
        component_type = int(specs_str[1:3])
        hashrate = int(specs_str[3:7])
        wattage = int(specs_str[7:11])
        stake_weight = int(specs_str[11:14])
        efficiency = int(specs_str[14:16])
        luck_boost = int(specs_str[16:18])

        component_name = COMPONENT_NAMES.get(component_type, f"Unknown ({component_type})")

        return cls(
            token_id=token_id,
            generation=generation,
            component_type=component_type,
            component_name=component_name,
            hashrate=hashrate,
            wattage=wattage,
            stake_weight=stake_weight,
            efficiency=efficiency,
            luck_boost=luck_boost,
            raw_specs=specs,
            chain=chain,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MinerProfile:
    """Combined mining profile from all owned NFTs."""
    wallet: str
    total_hashrate: int = 0
    total_wattage: int = 0
    total_stake_weight: int = 0
    total_efficiency: int = 0
    total_luck: int = 0
    genesis_badge_bonus: float = 1.0  # Multiplier from Genesis Badge
    nfts: List[NFTTraits] = field(default_factory=list)
    watt_balance: Dict[str, float] = field(default_factory=dict)
    staked_nfts: List[int] = field(default_factory=list)

    def add_nft(self, nft: NFTTraits):
        """Add NFT traits to the profile."""
        self.nfts.append(nft)
        self.total_hashrate += nft.hashrate
        self.total_wattage += nft.wattage
        self.total_stake_weight += nft.stake_weight
        self.total_efficiency += nft.efficiency
        self.total_luck += nft.luck_boost

        # Genesis Badge provides multiplicative bonus
        if nft.component_type == 1:  # Genesis Badge
            # Each genesis badge adds 10% to the bonus
            self.genesis_badge_bonus += (nft.efficiency + nft.luck_boost) / 100

    def get_mining_modifiers(self) -> Dict[str, float]:
        """Calculate mining modifiers for X25X chains."""
        # Base efficiency from components
        base_efficiency = 1.0 + (self.total_efficiency / 100)

        # Watt efficiency reduces power cost
        watt_efficiency = max(0.1, 1.0 - (self.total_efficiency / 200))

        return {
            # Hashrate multiplier for proof difficulty
            "hashrate_multiplier": 1.0 + (self.total_hashrate / 1000),

            # Stake weight for PoS components
            "stake_weight_multiplier": 1.0 + (self.total_stake_weight / 100),

            # Efficiency affects proof time
            "efficiency_multiplier": base_efficiency * self.genesis_badge_bonus,

            # Luck affects rare block rewards
            "luck_multiplier": 1.0 + (self.total_luck / 50),

            # Watt cost per operation
            "watt_cost_multiplier": watt_efficiency,

            # Genesis badge bonus (multiplicative)
            "genesis_bonus": self.genesis_badge_bonus,

            # Total power draw
            "power_draw": self.total_wattage,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "wallet": self.wallet,
            "total_hashrate": self.total_hashrate,
            "total_wattage": self.total_wattage,
            "total_stake_weight": self.total_stake_weight,
            "total_efficiency": self.total_efficiency,
            "total_luck": self.total_luck,
            "genesis_badge_bonus": self.genesis_badge_bonus,
            "nft_count": len(self.nfts),
            "nfts": [nft.to_dict() for nft in self.nfts],
            "watt_balance": self.watt_balance,
            "staked_nfts": self.staked_nfts,
            "mining_modifiers": self.get_mining_modifiers(),
        }


# ═══════════════════════════════════════════════════════════════════════════════
# Contract ABIs (minimal for reading)
# ═══════════════════════════════════════════════════════════════════════════════

# ERC1155 Mining Game NFT ABI
NFT_ABI = json.loads('''[
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}, {"internalType": "uint256", "name": "id", "type": "uint256"}],
        "name": "balanceOf",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "address[]", "name": "accounts", "type": "address[]"}, {"internalType": "uint256[]", "name": "ids", "type": "uint256[]"}],
        "name": "balanceOfBatch",
        "outputs": [{"internalType": "uint256[]", "name": "", "type": "uint256[]"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "uint256", "name": "id", "type": "uint256"}],
        "name": "_specs",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "uint256", "name": "id", "type": "uint256"}],
        "name": "totalSupply",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "uint256", "name": "id", "type": "uint256"}],
        "name": "exists",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "name": "specs",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    }
]''')

# ERC20 WATT Token ABI
WATT_ABI = json.loads('''[
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [],
        "name": "decimals",
        "outputs": [{"internalType": "uint8", "name": "", "type": "uint8"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [],
        "name": "totalSupply",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    }
]''')

# Staking Contract ABI (basic - update with actual ABI)
STAKING_ABI = json.loads('''[
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "stakedTokens",
        "outputs": [{"internalType": "uint256[]", "name": "", "type": "uint256[]"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "pendingRewards",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    }
]''')


# ═══════════════════════════════════════════════════════════════════════════════
# NFT Trait Reader
# ═══════════════════════════════════════════════════════════════════════════════

class NFTTraitReader:
    """Reads NFT traits from Mining Game contracts."""

    # Known token IDs and their specs (from contract)
    KNOWN_ITEMS = {
        1: {"name": "Gaming PC", "specs": 102200050050010000},
        2: {"name": "Genesis Badge", "specs": 101000000000001010},
        3: {"name": "Kirtex XL1 CPU", "specs": 103000370020020000},
        4: {"name": "Oblivia TX120 GPU", "specs": 104000500100050000},
        5: {"name": "MAD GP50 GPU", "specs": 104001000160090000},
    }

    def __init__(self, chain: Chain = Chain.POLYGON):
        self.chain = chain
        self.config = CONTRACTS[chain]
        self.w3 = None
        self.nft_contract = None
        self.watt_contract = None
        self.staking_contract = None

        if WEB3_AVAILABLE:
            self._connect()

    def _connect(self):
        """Connect to the blockchain."""
        try:
            self.w3 = Web3(Web3.HTTPProvider(self.config["rpc"]))

            if self.w3.is_connected():
                # Initialize contracts
                self.nft_contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(self.config["nft"]),
                    abi=NFT_ABI
                )
                self.watt_contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(self.config["watt"]),
                    abi=WATT_ABI
                )
                self.staking_contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(self.config["staking"]),
                    abi=STAKING_ABI
                )
                print(f"[NFT] Connected to {self.chain.value}")
            else:
                print(f"[NFT] Failed to connect to {self.chain.value}")
        except Exception as e:
            print(f"[NFT] Connection error: {e}")

    def get_specs(self, token_id: int) -> Optional[int]:
        """Get specs for a token ID from contract or known items."""
        # Try contract first
        if self.nft_contract:
            try:
                specs = self.nft_contract.functions._specs(token_id).call()
                return specs
            except Exception as e:
                pass

        # Fall back to known items
        if token_id in self.KNOWN_ITEMS:
            return self.KNOWN_ITEMS[token_id]["specs"]

        return None

    def get_nft_balance(self, wallet: str, token_id: int) -> int:
        """Get balance of a specific NFT for a wallet."""
        if not self.nft_contract:
            return 0

        try:
            wallet_addr = Web3.to_checksum_address(wallet)
            balance = self.nft_contract.functions.balanceOf(wallet_addr, token_id).call()
            return balance
        except Exception as e:
            print(f"[NFT] Balance check error: {e}")
            return 0

    def get_watt_balance(self, wallet: str) -> float:
        """Get WATT token balance for a wallet."""
        if not self.watt_contract:
            return 0.0

        try:
            wallet_addr = Web3.to_checksum_address(wallet)
            balance = self.watt_contract.functions.balanceOf(wallet_addr).call()
            decimals = self.watt_contract.functions.decimals().call()
            return balance / (10 ** decimals)
        except Exception as e:
            print(f"[NFT] WATT balance error: {e}")
            return 0.0

    def get_staked_tokens(self, wallet: str) -> List[int]:
        """Get list of staked token IDs for a wallet."""
        if not self.staking_contract:
            return []

        try:
            wallet_addr = Web3.to_checksum_address(wallet)
            staked = self.staking_contract.functions.stakedTokens(wallet_addr).call()
            return list(staked)
        except Exception as e:
            # Staking contract might have different interface
            return []

    def get_miner_profile(self, wallet: str, max_token_id: int = 100) -> MinerProfile:
        """Build complete miner profile from all owned NFTs."""
        profile = MinerProfile(wallet=wallet)

        # Check all token IDs for ownership
        for token_id in range(1, max_token_id + 1):
            balance = self.get_nft_balance(wallet, token_id)

            if balance > 0:
                specs = self.get_specs(token_id)
                if specs:
                    # Add one NFTTraits per owned copy
                    for _ in range(balance):
                        traits = NFTTraits.from_specs(token_id, specs, self.chain.value)
                        profile.add_nft(traits)

        # Get WATT balance
        watt_balance = self.get_watt_balance(wallet)
        profile.watt_balance[self.chain.value] = watt_balance

        # Get staked tokens
        profile.staked_nfts = self.get_staked_tokens(wallet)

        return profile

    def decode_specs_offline(self, token_id: int, specs: int) -> NFTTraits:
        """Decode specs without blockchain connection."""
        return NFTTraits.from_specs(token_id, specs, self.chain.value)


# ═══════════════════════════════════════════════════════════════════════════════
# Multi-Chain Profile Aggregator
# ═══════════════════════════════════════════════════════════════════════════════

class MiningGameIntegration:
    """Aggregate NFT traits from both Polygon and Altcoinchain."""

    def __init__(self):
        self.polygon_reader = NFTTraitReader(Chain.POLYGON)
        self.altcoin_reader = NFTTraitReader(Chain.ALTCOINCHAIN)

    def get_combined_profile(self, wallet: str) -> MinerProfile:
        """Get combined miner profile from both chains."""
        combined = MinerProfile(wallet=wallet)

        # Get Polygon NFTs
        try:
            polygon_profile = self.polygon_reader.get_miner_profile(wallet)
            for nft in polygon_profile.nfts:
                combined.add_nft(nft)
            combined.watt_balance["polygon"] = polygon_profile.watt_balance.get("polygon", 0)
        except Exception as e:
            print(f"[NFT] Polygon error: {e}")

        # Get Altcoinchain NFTs
        try:
            altcoin_profile = self.altcoin_reader.get_miner_profile(wallet)
            for nft in altcoin_profile.nfts:
                combined.add_nft(nft)
            combined.watt_balance["altcoinchain"] = altcoin_profile.watt_balance.get("altcoinchain", 0)
        except Exception as e:
            print(f"[NFT] Altcoinchain error: {e}")

        return combined

    def apply_to_x25x_mining(self, wallet: str, base_difficulty: int = 2) -> Dict[str, Any]:
        """
        Apply NFT traits to X25X mining parameters.

        Returns adjusted mining parameters based on owned NFTs.
        """
        profile = self.get_combined_profile(wallet)
        modifiers = profile.get_mining_modifiers()

        # Calculate adjusted difficulty based on hashrate
        adjusted_difficulty = max(1, int(base_difficulty / modifiers["hashrate_multiplier"]))

        # Calculate WATT cost per block
        base_watt_cost = 0.001  # Base WATT per block
        watt_per_block = base_watt_cost * modifiers["watt_cost_multiplier"] * (profile.total_wattage / 100)

        # Calculate stake bonus
        stake_bonus = modifiers["stake_weight_multiplier"]

        return {
            "wallet": wallet,
            "profile": profile.to_dict(),
            "x25x_parameters": {
                "base_difficulty": base_difficulty,
                "adjusted_difficulty": adjusted_difficulty,
                "watt_cost_per_block": watt_per_block,
                "stake_multiplier": stake_bonus,
                "luck_multiplier": modifiers["luck_multiplier"],
                "efficiency_multiplier": modifiers["efficiency_multiplier"],
                "genesis_bonus": modifiers["genesis_bonus"],
                "can_mine": True,  # Could check WATT balance here
            },
            "chain_bonuses": {
                # Map NFT components to chain bonuses
                "cpu": 1.0 + sum(0.1 for n in profile.nfts if n.component_type == 3),
                "gpu": 1.0 + sum(0.1 for n in profile.nfts if n.component_type == 4),
                "memory": 1.0 + sum(0.05 for n in profile.nfts if n.component_type == 6),
                "storage": 1.0 + sum(0.05 for n in profile.nfts if n.component_type == 10),
                "network": 1.0 + sum(0.05 for n in profile.nfts if n.component_type == 5),
                "input": 1.0 + modifiers["luck_multiplier"] - 1.0,
                "output": 1.0 + modifiers["efficiency_multiplier"] - 1.0,
            }
        }


# ═══════════════════════════════════════════════════════════════════════════════
# Demo / Testing
# ═══════════════════════════════════════════════════════════════════════════════

def demo_offline():
    """Demo trait decoding without blockchain connection."""
    print("""
╔═══════════════════════════════════════════════════════════════════════════════╗
║              Mining Game NFT Trait Decoder - Offline Demo                     ║
║                                                                               ║
║  Genesis Hash: fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a   ║
║  In Memory of GHOST - April 7, 2025                                           ║
╚═══════════════════════════════════════════════════════════════════════════════╝
""")

    reader = NFTTraitReader(Chain.POLYGON)

    # Decode known items
    items = [
        (1, 102200050050010000, "Gaming PC (Free Mint)"),
        (2, 101000000000001010, "Genesis Badge"),
        (3, 103000370020020000, "Kirtex XL1 CPU"),
        (4, 104000500100050000, "Oblivia TX120 GPU"),
        (5, 104001000160090000, "MAD GP50 GPU"),
    ]

    print("Known Mining Game Items:\n")

    profile = MinerProfile(wallet="demo")

    for token_id, specs, name in items:
        traits = reader.decode_specs_offline(token_id, specs)
        profile.add_nft(traits)

        print(f"  [{token_id}] {name}")
        print(f"      Generation: {traits.generation}")
        print(f"      Component:  {traits.component_name} (type {traits.component_type})")
        print(f"      Hashrate:   {traits.hashrate}")
        print(f"      Wattage:    {traits.wattage}W")
        print(f"      Stake:      {traits.stake_weight}")
        print(f"      Efficiency: {traits.efficiency}%")
        print(f"      Luck:       {traits.luck_boost}%")
        print()

    print("\n" + "═" * 60)
    print("Combined Mining Profile (if you owned all items):")
    print("═" * 60)

    modifiers = profile.get_mining_modifiers()
    print(f"  Total Hashrate:    {profile.total_hashrate}")
    print(f"  Total Wattage:     {profile.total_wattage}W")
    print(f"  Total Stake:       {profile.total_stake_weight}")
    print(f"  Genesis Bonus:     {profile.genesis_badge_bonus:.2f}x")
    print()
    print("  X25X Mining Modifiers:")
    for key, value in modifiers.items():
        print(f"    {key}: {value:.3f}")


if __name__ == "__main__":
    demo_offline()
