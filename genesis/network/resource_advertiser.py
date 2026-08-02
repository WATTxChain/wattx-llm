#!/usr/bin/env python3
"""
Resource Advertiser - Broadcasts available hardware resources to IPFS pubsub
Each chain type advertises its specific resource availability.

Usage:
    python resource_advertiser.py <chain_type>

Environment:
    IPFS_API - IPFS API endpoint (default: /ip4/127.0.0.1/tcp/5001)
    GENESIS_HOME - Genesis data directory
    NODE_ID - Unique node identifier (default: generated from IPFS peer ID)
"""

import os
import sys
import json
import time
import socket
import hashlib
import asyncio
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict

# Resource monitoring
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

# GPU monitoring
try:
    import pynvml
    pynvml.nvmlInit()
    NVIDIA_AVAILABLE = True
except:
    NVIDIA_AVAILABLE = False


CHAIN_TYPES = ["cpu", "gpu", "memory", "storage", "network", "input", "output"]

# IPFS pubsub topics for each resource type
PUBSUB_TOPICS = {
    "cpu": "virtualboy/resources/cpu",
    "gpu": "virtualboy/resources/gpu",
    "memory": "virtualboy/resources/memory",
    "storage": "virtualboy/resources/storage",
    "network": "virtualboy/resources/network",
    "input": "virtualboy/resources/input",
    "output": "virtualboy/resources/output",
    "discovery": "virtualboy/discovery",  # General peer discovery
}

GENESIS_HASH = "fc2863ac212d5c3b6f4f6d5d0748b31580db92dbb3563dec2953c7f82a4a38d9"


@dataclass
class ResourceAdvertisement:
    """Advertisement of available resources"""
    node_id: str
    peer_id: str
    chain_type: str
    hostname: str
    timestamp: str
    genesis_hash: str
    resources: Dict[str, Any]
    available: bool
    capacity: float  # 0.0 to 1.0 availability
    signature: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    def sign(self) -> str:
        """Create signature hash of the advertisement"""
        data = f"{self.node_id}:{self.chain_type}:{self.timestamp}:{json.dumps(self.resources, sort_keys=True)}"
        self.signature = hashlib.sha256(data.encode()).hexdigest()[:16]
        return self.signature


class ResourceMonitor:
    """Monitors local hardware resources"""

    def __init__(self, chain_type: str):
        self.chain_type = chain_type

    def get_resources(self) -> Dict[str, Any]:
        """Get current resource availability based on chain type"""
        if self.chain_type == "cpu":
            return self._get_cpu_resources()
        elif self.chain_type == "gpu":
            return self._get_gpu_resources()
        elif self.chain_type == "memory":
            return self._get_memory_resources()
        elif self.chain_type == "storage":
            return self._get_storage_resources()
        elif self.chain_type == "network":
            return self._get_network_resources()
        elif self.chain_type == "input":
            return self._get_input_resources()
        elif self.chain_type == "output":
            return self._get_output_resources()
        return {}

    def get_capacity(self) -> float:
        """Get available capacity (0.0-1.0)"""
        resources = self.get_resources()
        return resources.get("available_ratio", 0.5)

    def _get_cpu_resources(self) -> Dict[str, Any]:
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.0}

        cpu_percent = psutil.cpu_percent(interval=0.1)
        cpu_count = psutil.cpu_count()
        cpu_freq = psutil.cpu_freq()
        load_avg = os.getloadavg() if hasattr(os, 'getloadavg') else (0, 0, 0)

        return {
            "cores": cpu_count,
            "frequency_mhz": cpu_freq.current if cpu_freq else 0,
            "usage_percent": cpu_percent,
            "load_1m": load_avg[0],
            "load_5m": load_avg[1],
            "load_15m": load_avg[2],
            "available_cores": max(0, cpu_count - (load_avg[0] if load_avg else 0)),
            "available_ratio": max(0.0, (100 - cpu_percent) / 100),
        }

    def _get_gpu_resources(self) -> Dict[str, Any]:
        if not NVIDIA_AVAILABLE:
            return {"available": False, "error": "No NVIDIA GPU", "available_ratio": 0.0}

        try:
            device_count = pynvml.nvmlDeviceGetCount()
            gpus = []
            total_memory = 0
            total_free = 0
            total_utilization = 0

            for i in range(device_count):
                handle = pynvml.nvmlDeviceGetHandleByIndex(i)
                name = pynvml.nvmlDeviceGetName(handle)
                if isinstance(name, bytes):
                    name = name.decode('utf-8')
                memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
                utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)

                gpus.append({
                    "index": i,
                    "name": name,
                    "memory_total_mb": memory.total // (1024 * 1024),
                    "memory_free_mb": memory.free // (1024 * 1024),
                    "memory_used_mb": memory.used // (1024 * 1024),
                    "gpu_utilization": utilization.gpu,
                    "memory_utilization": utilization.memory,
                })
                total_memory += memory.total
                total_free += memory.free
                total_utilization += utilization.gpu

            avg_utilization = total_utilization / device_count if device_count > 0 else 100

            return {
                "available": True,
                "device_count": device_count,
                "gpus": gpus,
                "total_memory_mb": total_memory // (1024 * 1024),
                "total_free_mb": total_free // (1024 * 1024),
                "avg_utilization": avg_utilization,
                "available_ratio": max(0.0, (100 - avg_utilization) / 100),
            }
        except Exception as e:
            return {"available": False, "error": str(e), "available_ratio": 0.0}

    def _get_memory_resources(self) -> Dict[str, Any]:
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.0}

        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()

        return {
            "total_mb": mem.total // (1024 * 1024),
            "available_mb": mem.available // (1024 * 1024),
            "used_mb": mem.used // (1024 * 1024),
            "percent_used": mem.percent,
            "swap_total_mb": swap.total // (1024 * 1024),
            "swap_used_mb": swap.used // (1024 * 1024),
            "available_ratio": mem.available / mem.total if mem.total > 0 else 0.0,
        }

    def _get_storage_resources(self) -> Dict[str, Any]:
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.0}

        # Check main data partition
        data_path = os.environ.get("GENESIS_HOME", os.path.expanduser("~/.genesis"))

        try:
            disk = psutil.disk_usage(data_path)
            io_counters = psutil.disk_io_counters()

            return {
                "path": data_path,
                "total_gb": disk.total / (1024 ** 3),
                "free_gb": disk.free / (1024 ** 3),
                "used_gb": disk.used / (1024 ** 3),
                "percent_used": disk.percent,
                "read_bytes": io_counters.read_bytes if io_counters else 0,
                "write_bytes": io_counters.write_bytes if io_counters else 0,
                "available_ratio": disk.free / disk.total if disk.total > 0 else 0.0,
            }
        except Exception as e:
            return {"error": str(e), "available_ratio": 0.0}

    def _get_network_resources(self) -> Dict[str, Any]:
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.5}

        try:
            net_io = psutil.net_io_counters()
            connections = len(psutil.net_connections())

            return {
                "bytes_sent": net_io.bytes_sent,
                "bytes_recv": net_io.bytes_recv,
                "packets_sent": net_io.packets_sent,
                "packets_recv": net_io.packets_recv,
                "active_connections": connections,
                "available_ratio": 0.8,  # Network is generally available
            }
        except Exception as e:
            return {"error": str(e), "available_ratio": 0.5}

    def _get_input_resources(self) -> Dict[str, Any]:
        """Input chain - data ingestion capacity"""
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.5}

        # Input capacity based on network receive and memory
        net_io = psutil.net_io_counters()
        mem = psutil.virtual_memory()

        return {
            "bytes_received": net_io.bytes_recv,
            "receive_rate_estimate": "variable",
            "buffer_available_mb": mem.available // (1024 * 1024),
            "available_ratio": min(1.0, mem.available / mem.total + 0.2),
        }

    def _get_output_resources(self) -> Dict[str, Any]:
        """Output chain - data distribution capacity"""
        if not PSUTIL_AVAILABLE:
            return {"error": "psutil not available", "available_ratio": 0.5}

        net_io = psutil.net_io_counters()

        return {
            "bytes_sent": net_io.bytes_sent,
            "send_rate_estimate": "variable",
            "available_ratio": 0.8,
        }


class IPFSPubSub:
    """IPFS pubsub interface for resource advertisement"""

    def __init__(self, api_endpoint: str = None):
        self.api_endpoint = api_endpoint or os.environ.get(
            "IPFS_API", "/ip4/127.0.0.1/tcp/5001"
        )
        self.peer_id = None
        self._get_peer_id()

    def _get_peer_id(self):
        """Get local IPFS peer ID"""
        try:
            result = subprocess.run(
                ["ipfs", "id", "-f", "<id>"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                self.peer_id = result.stdout.strip()
        except Exception as e:
            print(f"Warning: Could not get IPFS peer ID: {e}")
            self.peer_id = "unknown"

    def publish(self, topic: str, message: str) -> bool:
        """Publish message to IPFS pubsub topic"""
        try:
            result = subprocess.run(
                ["ipfs", "pubsub", "pub", topic],
                input=message,
                capture_output=True, text=True, timeout=30
            )
            return result.returncode == 0
        except Exception as e:
            print(f"Publish error: {e}")
            return False

    def subscribe(self, topic: str):
        """Subscribe to IPFS pubsub topic (returns process)"""
        return subprocess.Popen(
            ["ipfs", "pubsub", "sub", topic],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )


class ResourceAdvertiser:
    """Main advertiser that broadcasts resource availability"""

    def __init__(self, chain_type: str, interval: int = 30):
        if chain_type not in CHAIN_TYPES:
            raise ValueError(f"Invalid chain type: {chain_type}")

        self.chain_type = chain_type
        self.interval = interval
        self.monitor = ResourceMonitor(chain_type)
        self.pubsub = IPFSPubSub()
        self.node_id = self._generate_node_id()
        self.running = False

    def _generate_node_id(self) -> str:
        """Generate unique node ID"""
        hostname = socket.gethostname()
        peer_id = self.pubsub.peer_id or "unknown"
        unique = f"{hostname}:{peer_id}:{self.chain_type}"
        return hashlib.sha256(unique.encode()).hexdigest()[:16]

    def create_advertisement(self) -> ResourceAdvertisement:
        """Create a resource advertisement"""
        resources = self.monitor.get_resources()
        capacity = self.monitor.get_capacity()

        ad = ResourceAdvertisement(
            node_id=self.node_id,
            peer_id=self.pubsub.peer_id or "unknown",
            chain_type=self.chain_type,
            hostname=socket.gethostname(),
            timestamp=datetime.now(timezone.utc).isoformat(),
            genesis_hash=GENESIS_HASH,
            resources=resources,
            available=capacity > 0.1,
            capacity=capacity,
        )
        ad.sign()
        return ad

    def advertise_once(self) -> bool:
        """Send a single advertisement"""
        ad = self.create_advertisement()
        topic = PUBSUB_TOPICS.get(self.chain_type, PUBSUB_TOPICS["discovery"])

        success = self.pubsub.publish(topic, ad.to_json())

        # Also publish to general discovery topic
        self.pubsub.publish(PUBSUB_TOPICS["discovery"], ad.to_json())

        return success

    async def run(self):
        """Run the advertiser loop"""
        self.running = True
        print(f"[{self.chain_type.upper()}] Resource Advertiser started")
        print(f"  Node ID: {self.node_id}")
        print(f"  Peer ID: {self.pubsub.peer_id}")
        print(f"  Interval: {self.interval}s")
        print(f"  Topic: {PUBSUB_TOPICS.get(self.chain_type)}")
        print()

        while self.running:
            try:
                ad = self.create_advertisement()
                topic = PUBSUB_TOPICS.get(self.chain_type)

                # Publish to chain-specific topic
                success = self.pubsub.publish(topic, ad.to_json())

                # Also publish to discovery topic
                self.pubsub.publish(PUBSUB_TOPICS["discovery"], ad.to_json())

                status = "✓" if success else "✗"
                print(f"[{time.strftime('%H:%M:%S')}] {status} {self.chain_type}: "
                      f"capacity={ad.capacity:.1%} available={ad.available}")

                if ad.resources:
                    # Print key metrics based on chain type
                    if self.chain_type == "cpu":
                        print(f"    cores={ad.resources.get('cores', '?')} "
                              f"usage={ad.resources.get('usage_percent', 0):.1f}%")
                    elif self.chain_type == "gpu":
                        print(f"    gpus={ad.resources.get('device_count', 0)} "
                              f"util={ad.resources.get('avg_utilization', 0):.1f}%")
                    elif self.chain_type == "memory":
                        print(f"    available={ad.resources.get('available_mb', 0)}MB "
                              f"used={ad.resources.get('percent_used', 0):.1f}%")
                    elif self.chain_type == "storage":
                        print(f"    free={ad.resources.get('free_gb', 0):.1f}GB "
                              f"used={ad.resources.get('percent_used', 0):.1f}%")

            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] Error: {e}")

            await asyncio.sleep(self.interval)

    def stop(self):
        self.running = False


def main():
    if len(sys.argv) < 2:
        print("""
╔═══════════════════════════════════════════════════════════════════════════╗
║                    Resource Advertiser                                     ║
╚═══════════════════════════════════════════════════════════════════════════╝

Usage: python resource_advertiser.py <chain_type> [interval_seconds]

Chain types:
  cpu     - Advertise CPU compute availability
  gpu     - Advertise GPU compute availability
  memory  - Advertise memory/RAM availability
  storage - Advertise disk storage availability
  network - Advertise network bandwidth availability
  input   - Advertise data ingestion capacity
  output  - Advertise data distribution capacity
""")
        sys.exit(1)

    chain_type = sys.argv[1].lower()
    interval = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    advertiser = ResourceAdvertiser(chain_type, interval)

    try:
        asyncio.run(advertiser.run())
    except KeyboardInterrupt:
        print("\nShutting down...")
        advertiser.stop()


if __name__ == "__main__":
    main()
