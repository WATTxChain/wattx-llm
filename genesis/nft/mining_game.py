"""
Mining Game 3D NFT Integration

Integration layer for The Mining Game 3D NFT ecosystem.
Users can use their NFT PC components to access WATTxLLM compute.

"People can pay me that way since they didn't want to buy WATT when it was
cheap and I was struggling the most. Now, they're about to pretend to be
using mining game NFTs in ways outside of mining, such as make believe AI
LLM machine learning clusters represented by NFTs and past done work on
the blockchain oracle EV-LLM."

NFT Access Tiers:
1. Component NFT holders get direct access to corresponding chains
2. Multiple NFTs stack for increased compute allocation
3. Rare/legendary NFTs provide priority access and multipliers
4. Work done is tracked on the Oracle for fair distribution
"""

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from genesis.core.hardware_engine import ComponentType
from genesis.chains.multi_chain import GENESIS_HASH


class NFTRarity(Enum):
    """Rarity tiers for Mining Game NFTs"""
    COMMON = "common"           # Base compute access
    UNCOMMON = "uncommon"       # 1.25x compute
    RARE = "rare"               # 1.5x compute
    EPIC = "epic"               # 2x compute
    LEGENDARY = "legendary"     # 3x compute + priority
    MYTHIC = "mythic"           # 5x compute + exclusive features


class AccessTier(Enum):
    """Access tiers for compute"""
    FREE = "free"               # Limited free tier
    BASIC = "basic"             # NFT holder tier
    PREMIUM = "premium"         # Subscription tier
    ENTERPRISE = "enterprise"   # High-volume tier


@dataclass
class NFTComponent:
    """
    An NFT representing a PC component in The Mining Game 3D.

    Each NFT grants access to the corresponding WATTxLLM chain.
    """
    token_id: str
    component_type: ComponentType
    rarity: NFTRarity
    owner_address: str
    mint_date: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    # Component stats
    base_power: float = 100.0           # Base compute power
    efficiency: float = 1.0             # Efficiency multiplier
    durability: int = 100               # Durability (affects performance)

    @property
    def effective_power(self) -> float:
        """Calculate effective compute power based on rarity and stats"""
        rarity_multipliers = {
            NFTRarity.COMMON: 1.0,
            NFTRarity.UNCOMMON: 1.25,
            NFTRarity.RARE: 1.5,
            NFTRarity.EPIC: 2.0,
            NFTRarity.LEGENDARY: 3.0,
            NFTRarity.MYTHIC: 5.0,
        }
        multiplier = rarity_multipliers.get(self.rarity, 1.0)
        durability_factor = self.durability / 100.0
        return self.base_power * multiplier * self.efficiency * durability_factor

    @property
    def chain_access(self) -> str:
        """Which blockchain chain this NFT grants access to"""
        return self.component_type.value

    def to_dict(self) -> Dict[str, Any]:
        return {
            "token_id": self.token_id,
            "component_type": self.component_type.value,
            "rarity": self.rarity.value,
            "owner_address": self.owner_address,
            "mint_date": self.mint_date,
            "base_power": self.base_power,
            "efficiency": self.efficiency,
            "durability": self.durability,
            "effective_power": self.effective_power,
            "chain_access": self.chain_access,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NFTComponent":
        return cls(
            token_id=data["token_id"],
            component_type=ComponentType(data["component_type"]),
            rarity=NFTRarity(data["rarity"]),
            owner_address=data["owner_address"],
            mint_date=data.get("mint_date", datetime.utcnow().isoformat()),
            base_power=data.get("base_power", 100.0),
            efficiency=data.get("efficiency", 1.0),
            durability=data.get("durability", 100),
            metadata=data.get("metadata", {}),
        )


@dataclass
class MiningGameNFT:
    """
    A full Mining Game 3D PC build (collection of component NFTs).

    A complete PC build includes all 7 components and grants full access
    to WATTxLLM with stacked bonuses.
    """
    build_id: str
    owner_address: str
    components: Dict[ComponentType, NFTComponent] = field(default_factory=dict)
    build_name: str = "My Mining Rig"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def total_power(self) -> float:
        """Total compute power of the build"""
        return sum(c.effective_power for c in self.components.values())

    @property
    def is_complete(self) -> bool:
        """Check if the build has all 7 components"""
        return len(self.components) == 7

    @property
    def completion_bonus(self) -> float:
        """Bonus multiplier for complete builds"""
        if self.is_complete:
            return 1.5  # 50% bonus for complete build
        return 1.0

    @property
    def effective_total_power(self) -> float:
        """Total power with completion bonus"""
        return self.total_power * self.completion_bonus

    def add_component(self, component: NFTComponent):
        """Add a component to the build"""
        if component.owner_address != self.owner_address:
            raise ValueError("Component owner doesn't match build owner")
        self.components[component.component_type] = component

    def get_chain_access(self) -> List[str]:
        """Get list of chains this build grants access to"""
        return [c.chain_access for c in self.components.values()]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "build_id": self.build_id,
            "owner_address": self.owner_address,
            "build_name": self.build_name,
            "created_at": self.created_at,
            "components": {k.value: v.to_dict() for k, v in self.components.items()},
            "total_power": self.total_power,
            "is_complete": self.is_complete,
            "effective_total_power": self.effective_total_power,
            "chain_access": self.get_chain_access(),
        }


@dataclass
class ComputeCredit:
    """
    Compute credits earned or purchased for WATTxLLM access.

    Credits can be:
    - Earned through hardware mining in The Mining Game
    - Purchased with various payment methods
    - Granted through NFT ownership
    """
    credit_id: str
    owner_address: str
    amount: float
    source: str  # "mining", "purchase", "nft_bonus", "subscription"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    expires_at: Optional[str] = None

    # Tracking
    used: float = 0.0

    @property
    def remaining(self) -> float:
        return max(0, self.amount - self.used)

    @property
    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        return datetime.fromisoformat(self.expires_at) < datetime.utcnow()

    def use(self, amount: float) -> bool:
        """Use some credits. Returns True if successful."""
        if self.is_expired:
            return False
        if amount > self.remaining:
            return False
        self.used += amount
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "credit_id": self.credit_id,
            "owner_address": self.owner_address,
            "amount": self.amount,
            "used": self.used,
            "remaining": self.remaining,
            "source": self.source,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "is_expired": self.is_expired,
        }


class NFTRegistry:
    """
    Registry for Mining Game NFTs and compute credits.

    Tracks:
    - NFT ownership and transfers
    - Compute credits
    - Access rights
    - Work done (for Oracle)
    """

    def __init__(self, genesis_home: str = None):
        self.genesis_home = Path(genesis_home or os.path.expanduser("~/.genesis"))
        self.registry_path = self.genesis_home / "nft" / "registry.json"
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)

        # In-memory storage
        self._nfts: Dict[str, NFTComponent] = {}
        self._builds: Dict[str, MiningGameNFT] = {}
        self._credits: Dict[str, ComputeCredit] = {}
        self._owner_nfts: Dict[str, List[str]] = {}  # owner -> token_ids

        # Load existing registry
        self._load()

    def _load(self):
        """Load registry from disk"""
        if self.registry_path.exists():
            with open(self.registry_path, 'r') as f:
                data = json.load(f)

            for nft_data in data.get("nfts", []):
                nft = NFTComponent.from_dict(nft_data)
                self._nfts[nft.token_id] = nft
                if nft.owner_address not in self._owner_nfts:
                    self._owner_nfts[nft.owner_address] = []
                self._owner_nfts[nft.owner_address].append(nft.token_id)

    def _save(self):
        """Save registry to disk"""
        data = {
            "nfts": [nft.to_dict() for nft in self._nfts.values()],
            "builds": [build.to_dict() for build in self._builds.values()],
            "genesis_hash": GENESIS_HASH,
            "updated_at": datetime.utcnow().isoformat(),
        }
        with open(self.registry_path, 'w') as f:
            json.dump(data, f, indent=2)

    # ==================== NFT Operations ====================

    def mint_component(
        self,
        component_type: ComponentType,
        owner_address: str,
        rarity: NFTRarity = NFTRarity.COMMON,
        **kwargs
    ) -> NFTComponent:
        """Mint a new component NFT"""
        token_id = hashlib.sha256(
            f"{component_type.value}:{owner_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        nft = NFTComponent(
            token_id=token_id,
            component_type=component_type,
            rarity=rarity,
            owner_address=owner_address,
            **kwargs
        )

        self._nfts[token_id] = nft

        if owner_address not in self._owner_nfts:
            self._owner_nfts[owner_address] = []
        self._owner_nfts[owner_address].append(token_id)

        self._save()
        return nft

    def mint_full_build(
        self,
        owner_address: str,
        build_name: str = "Genesis Build",
        rarity: NFTRarity = NFTRarity.COMMON,
    ) -> MiningGameNFT:
        """Mint a complete PC build with all 7 components"""
        build_id = hashlib.sha256(
            f"build:{owner_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        build = MiningGameNFT(
            build_id=build_id,
            owner_address=owner_address,
            build_name=build_name,
        )

        # Mint all 7 components
        for component_type in ComponentType:
            component = self.mint_component(
                component_type=component_type,
                owner_address=owner_address,
                rarity=rarity,
            )
            build.add_component(component)

        self._builds[build_id] = build
        self._save()
        return build

    def get_nft(self, token_id: str) -> Optional[NFTComponent]:
        """Get an NFT by token ID"""
        return self._nfts.get(token_id)

    def get_owner_nfts(self, owner_address: str) -> List[NFTComponent]:
        """Get all NFTs owned by an address"""
        token_ids = self._owner_nfts.get(owner_address, [])
        return [self._nfts[tid] for tid in token_ids if tid in self._nfts]

    def get_owner_power(self, owner_address: str) -> Dict[str, float]:
        """Get total compute power by chain for an owner"""
        nfts = self.get_owner_nfts(owner_address)
        power_by_chain = {}

        for nft in nfts:
            chain = nft.chain_access
            if chain not in power_by_chain:
                power_by_chain[chain] = 0
            power_by_chain[chain] += nft.effective_power

        return power_by_chain

    def transfer_nft(self, token_id: str, new_owner: str) -> bool:
        """Transfer an NFT to a new owner"""
        nft = self._nfts.get(token_id)
        if not nft:
            return False

        # Remove from old owner
        old_owner = nft.owner_address
        if old_owner in self._owner_nfts:
            self._owner_nfts[old_owner].remove(token_id)

        # Add to new owner
        nft.owner_address = new_owner
        if new_owner not in self._owner_nfts:
            self._owner_nfts[new_owner] = []
        self._owner_nfts[new_owner].append(token_id)

        self._save()
        return True

    # ==================== Credit Operations ====================

    def add_credits(
        self,
        owner_address: str,
        amount: float,
        source: str = "purchase",
        expires_days: int = None,
    ) -> ComputeCredit:
        """Add compute credits to an account"""
        credit_id = hashlib.sha256(
            f"credit:{owner_address}:{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]

        expires_at = None
        if expires_days:
            from datetime import timedelta
            expires_at = (datetime.utcnow() + timedelta(days=expires_days)).isoformat()

        credit = ComputeCredit(
            credit_id=credit_id,
            owner_address=owner_address,
            amount=amount,
            source=source,
            expires_at=expires_at,
        )

        self._credits[credit_id] = credit
        return credit

    def get_credits(self, owner_address: str) -> float:
        """Get total available credits for an owner"""
        total = 0
        for credit in self._credits.values():
            if credit.owner_address == owner_address:
                if not credit.is_expired:
                    total += credit.remaining
        return total

    def use_credits(self, owner_address: str, amount: float) -> bool:
        """Use credits from an owner's account"""
        available = self.get_credits(owner_address)
        if amount > available:
            return False

        # Use credits from oldest first
        credits = [c for c in self._credits.values()
                  if c.owner_address == owner_address and not c.is_expired]
        credits.sort(key=lambda c: c.created_at)

        remaining = amount
        for credit in credits:
            if remaining <= 0:
                break
            use_amount = min(credit.remaining, remaining)
            credit.use(use_amount)
            remaining -= use_amount

        return True

    # ==================== Access Control ====================

    def check_access(
        self,
        owner_address: str,
        chain_type: str,
    ) -> Dict[str, Any]:
        """Check if an owner has access to a specific chain"""
        nfts = self.get_owner_nfts(owner_address)
        matching_nfts = [n for n in nfts if n.chain_access == chain_type]

        credits = self.get_credits(owner_address)

        if matching_nfts:
            total_power = sum(n.effective_power for n in matching_nfts)
            return {
                "has_access": True,
                "access_tier": AccessTier.BASIC.value,
                "compute_power": total_power,
                "nft_count": len(matching_nfts),
                "credits_available": credits,
            }
        elif credits > 0:
            return {
                "has_access": True,
                "access_tier": AccessTier.FREE.value,
                "compute_power": 10.0,  # Base free tier
                "nft_count": 0,
                "credits_available": credits,
            }
        else:
            return {
                "has_access": False,
                "access_tier": AccessTier.FREE.value,
                "compute_power": 0,
                "nft_count": 0,
                "credits_available": 0,
            }

    def get_stats(self) -> Dict[str, Any]:
        """Get registry statistics"""
        total_power = sum(nft.effective_power for nft in self._nfts.values())
        power_by_chain = {}
        for nft in self._nfts.values():
            chain = nft.chain_access
            power_by_chain[chain] = power_by_chain.get(chain, 0) + nft.effective_power

        return {
            "total_nfts": len(self._nfts),
            "total_builds": len(self._builds),
            "total_owners": len(self._owner_nfts),
            "total_power": total_power,
            "power_by_chain": power_by_chain,
            "total_credits_outstanding": sum(c.remaining for c in self._credits.values()),
        }
