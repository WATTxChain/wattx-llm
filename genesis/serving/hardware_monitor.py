#!/usr/bin/env python3
"""
GH0ST_B0Y Hardware Monitor
==========================
In Memory of GHOST - April 7, 2025

Monitors hardware resources like NiceHash/Octa.space for distributed LLM.
Tracks CPU, GPU, RAM, Disk, Network availability.
Reports to coordinator for job distribution.

Usage:
    python hardware_monitor.py              # Start monitoring
    python hardware_monitor.py --daemon     # Run as background daemon
    python hardware_monitor.py --report     # One-time report
"""

import json
import os
import platform
import socket
import subprocess
import sys
import time
import threading
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GH0ST_B0Y.HardwareMonitor")

GENESIS_HOME = Path.home() / ".genesis"

# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class CPUInfo:
    """CPU information"""
    model: str
    cores_physical: int
    cores_logical: int
    frequency_mhz: float
    usage_percent: float
    available_percent: float
    temperature_c: Optional[float] = None

@dataclass
class GPUInfo:
    """GPU information"""
    name: str
    memory_total_mb: int
    memory_used_mb: int
    memory_free_mb: int
    usage_percent: float
    temperature_c: Optional[float] = None
    cuda_available: bool = False
    compute_capability: Optional[str] = None

@dataclass
class RAMInfo:
    """RAM information"""
    total_mb: int
    used_mb: int
    free_mb: int
    available_mb: int
    usage_percent: float
    available_percent: float

@dataclass
class DiskInfo:
    """Disk information"""
    mount_point: str
    total_gb: float
    used_gb: float
    free_gb: float
    usage_percent: float

@dataclass
class NetworkInfo:
    """Network information"""
    hostname: str
    local_ip: str
    public_ip: Optional[str]
    bandwidth_mbps: Optional[float]
    latency_ms: Optional[float]

@dataclass
class HardwareReport:
    """Complete hardware report"""
    node_id: str
    timestamp: str
    platform: str
    cpu: CPUInfo
    gpus: List[GPUInfo]
    ram: RAMInfo
    disks: List[DiskInfo]
    network: NetworkInfo
    available_for_compute: bool
    compute_score: float  # 0-100 score of compute availability

# ═══════════════════════════════════════════════════════════════════════════════
# HARDWARE DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

class HardwareDetector:
    """Detects and monitors hardware resources"""

    def __init__(self):
        self.node_id = self._get_or_create_node_id()

    def _get_or_create_node_id(self) -> str:
        """Get or create persistent node ID"""
        node_id_file = GENESIS_HOME / "node_id"
        if node_id_file.exists():
            return node_id_file.read_text().strip()

        import hashlib
        import uuid
        node_id = hashlib.sha256(str(uuid.getnode()).encode()).hexdigest()[:16]
        node_id_file.parent.mkdir(parents=True, exist_ok=True)
        node_id_file.write_text(node_id)
        return node_id

    def get_cpu_info(self) -> CPUInfo:
        """Get CPU information"""
        try:
            import psutil

            cpu_freq = psutil.cpu_freq()
            cpu_percent = psutil.cpu_percent(interval=0.5)

            # Try to get model name
            model = "Unknown"
            try:
                if platform.system() == "Linux":
                    with open("/proc/cpuinfo") as f:
                        for line in f:
                            if "model name" in line:
                                model = line.split(":")[1].strip()
                                break
                elif platform.system() == "Windows":
                    model = platform.processor()
            except:
                pass

            # Try to get temperature
            temp = None
            try:
                temps = psutil.sensors_temperatures()
                if temps:
                    for name, entries in temps.items():
                        if entries:
                            temp = entries[0].current
                            break
            except:
                pass

            return CPUInfo(
                model=model,
                cores_physical=psutil.cpu_count(logical=False) or 1,
                cores_logical=psutil.cpu_count(logical=True) or 1,
                frequency_mhz=cpu_freq.current if cpu_freq else 0,
                usage_percent=cpu_percent,
                available_percent=100 - cpu_percent,
                temperature_c=temp
            )

        except ImportError:
            # Fallback without psutil
            return CPUInfo(
                model=platform.processor() or "Unknown",
                cores_physical=os.cpu_count() or 1,
                cores_logical=os.cpu_count() or 1,
                frequency_mhz=0,
                usage_percent=0,
                available_percent=100
            )

    def get_gpu_info(self) -> List[GPUInfo]:
        """Get GPU information"""
        gpus = []

        # Try NVIDIA GPUs via nvidia-smi
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    parts = [p.strip() for p in line.split(',')]
                    if len(parts) >= 6:
                        gpus.append(GPUInfo(
                            name=parts[0],
                            memory_total_mb=int(float(parts[1])),
                            memory_used_mb=int(float(parts[2])),
                            memory_free_mb=int(float(parts[3])),
                            usage_percent=float(parts[4]),
                            temperature_c=float(parts[5]) if parts[5] != '[N/A]' else None,
                            cuda_available=True
                        ))
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

        # Try AMD GPUs via rocm-smi
        if not gpus:
            try:
                result = subprocess.run(
                    ["rocm-smi", "--showmeminfo", "vram", "--json"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    # Parse AMD GPU info
                    for card_id, info in data.items():
                        if "vram" in str(info).lower():
                            gpus.append(GPUInfo(
                                name=f"AMD GPU {card_id}",
                                memory_total_mb=0,
                                memory_used_mb=0,
                                memory_free_mb=0,
                                usage_percent=0,
                                cuda_available=False
                            ))
            except:
                pass

        # Fallback: check for integrated graphics
        if not gpus:
            try:
                result = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5)
                if "VGA" in result.stdout or "3D" in result.stdout:
                    gpus.append(GPUInfo(
                        name="Integrated/Unknown GPU",
                        memory_total_mb=0,
                        memory_used_mb=0,
                        memory_free_mb=0,
                        usage_percent=0,
                        cuda_available=False
                    ))
            except:
                pass

        return gpus

    def get_ram_info(self) -> RAMInfo:
        """Get RAM information"""
        try:
            import psutil
            mem = psutil.virtual_memory()
            return RAMInfo(
                total_mb=mem.total // (1024 * 1024),
                used_mb=mem.used // (1024 * 1024),
                free_mb=mem.free // (1024 * 1024),
                available_mb=mem.available // (1024 * 1024),
                usage_percent=mem.percent,
                available_percent=100 - mem.percent
            )
        except ImportError:
            # Linux fallback
            try:
                with open('/proc/meminfo') as f:
                    meminfo = {}
                    for line in f:
                        parts = line.split()
                        if len(parts) >= 2:
                            meminfo[parts[0].rstrip(':')] = int(parts[1])

                total = meminfo.get('MemTotal', 0) // 1024
                free = meminfo.get('MemFree', 0) // 1024
                available = meminfo.get('MemAvailable', free) // 1024
                used = total - available

                return RAMInfo(
                    total_mb=total,
                    used_mb=used,
                    free_mb=free,
                    available_mb=available,
                    usage_percent=(used / total * 100) if total > 0 else 0,
                    available_percent=(available / total * 100) if total > 0 else 0
                )
            except:
                return RAMInfo(0, 0, 0, 0, 0, 0)

    def get_disk_info(self) -> List[DiskInfo]:
        """Get disk information"""
        disks = []
        try:
            import psutil
            for partition in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    disks.append(DiskInfo(
                        mount_point=partition.mountpoint,
                        total_gb=usage.total / (1024 ** 3),
                        used_gb=usage.used / (1024 ** 3),
                        free_gb=usage.free / (1024 ** 3),
                        usage_percent=usage.percent
                    ))
                except:
                    continue
        except ImportError:
            # Fallback using df
            try:
                result = subprocess.run(["df", "-BG"], capture_output=True, text=True)
                for line in result.stdout.strip().split('\n')[1:]:
                    parts = line.split()
                    if len(parts) >= 6:
                        disks.append(DiskInfo(
                            mount_point=parts[5],
                            total_gb=float(parts[1].rstrip('G')),
                            used_gb=float(parts[2].rstrip('G')),
                            free_gb=float(parts[3].rstrip('G')),
                            usage_percent=float(parts[4].rstrip('%'))
                        ))
            except:
                pass

        return disks

    def get_network_info(self) -> NetworkInfo:
        """Get network information"""
        hostname = socket.gethostname()

        # Get local IP
        local_ip = "127.0.0.1"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
        except:
            pass

        # Get public IP (optional)
        public_ip = None
        try:
            import urllib.request
            public_ip = urllib.request.urlopen('https://api.ipify.org', timeout=3).read().decode()
        except:
            pass

        # Simple latency test
        latency = None
        try:
            start = time.time()
            socket.create_connection(("8.8.8.8", 53), timeout=2).close()
            latency = (time.time() - start) * 1000
        except:
            pass

        return NetworkInfo(
            hostname=hostname,
            local_ip=local_ip,
            public_ip=public_ip,
            bandwidth_mbps=None,  # Would need speed test
            latency_ms=latency
        )

    def calculate_compute_score(self, cpu: CPUInfo, gpus: List[GPUInfo],
                                ram: RAMInfo) -> float:
        """Calculate overall compute availability score (0-100)"""
        score = 0

        # CPU contribution (max 30 points)
        cpu_score = cpu.available_percent * 0.3 * (cpu.cores_logical / 8)  # Normalized to 8 cores
        cpu_score = min(30, cpu_score)
        score += cpu_score

        # GPU contribution (max 50 points)
        if gpus:
            gpu_scores = []
            for gpu in gpus:
                if gpu.memory_total_mb > 0:
                    mem_available = (gpu.memory_free_mb / gpu.memory_total_mb) * 100
                    gpu_availability = (100 - gpu.usage_percent + mem_available) / 2
                    # Weight by VRAM (more VRAM = more valuable)
                    vram_weight = min(1.5, gpu.memory_total_mb / 8000)  # 8GB baseline
                    gpu_scores.append(gpu_availability * vram_weight)

            if gpu_scores:
                avg_gpu = sum(gpu_scores) / len(gpu_scores)
                score += min(50, avg_gpu * 0.5)

        # RAM contribution (max 20 points)
        ram_score = ram.available_percent * 0.2 * (ram.total_mb / 16000)  # Normalized to 16GB
        score += min(20, ram_score)

        return min(100, score)

    def get_full_report(self) -> HardwareReport:
        """Generate complete hardware report"""
        cpu = self.get_cpu_info()
        gpus = self.get_gpu_info()
        ram = self.get_ram_info()
        disks = self.get_disk_info()
        network = self.get_network_info()

        compute_score = self.calculate_compute_score(cpu, gpus, ram)

        # Available for compute if score > 20 and RAM available > 2GB
        available = compute_score > 20 and ram.available_mb > 2000

        return HardwareReport(
            node_id=self.node_id,
            timestamp=datetime.utcnow().isoformat(),
            platform=f"{platform.system()} {platform.release()}",
            cpu=cpu,
            gpus=gpus,
            ram=ram,
            disks=disks,
            network=network,
            available_for_compute=available,
            compute_score=round(compute_score, 2)
        )

# ═══════════════════════════════════════════════════════════════════════════════
# MONITORING DAEMON
# ═══════════════════════════════════════════════════════════════════════════════

class HardwareMonitorDaemon:
    """Background daemon that monitors and reports hardware status"""

    def __init__(self, report_interval: int = 60, report_file: Path = None):
        self.detector = HardwareDetector()
        self.report_interval = report_interval
        self.report_file = report_file or (GENESIS_HOME / "hardware_status.json")
        self.running = False
        self.latest_report: Optional[HardwareReport] = None

    def _save_report(self, report: HardwareReport):
        """Save report to file"""
        self.report_file.parent.mkdir(parents=True, exist_ok=True)

        # Convert to dict, handling nested dataclasses
        def to_dict(obj):
            if hasattr(obj, '__dataclass_fields__'):
                return {k: to_dict(v) for k, v in asdict(obj).items()}
            elif isinstance(obj, list):
                return [to_dict(i) for i in obj]
            return obj

        self.report_file.write_text(json.dumps(to_dict(report), indent=2))

    def _monitor_loop(self):
        """Main monitoring loop"""
        while self.running:
            try:
                report = self.detector.get_full_report()
                self.latest_report = report
                self._save_report(report)

                logger.info(
                    f"[{report.node_id}] Score: {report.compute_score:.1f} | "
                    f"CPU: {report.cpu.available_percent:.0f}% free | "
                    f"RAM: {report.ram.available_mb}MB free | "
                    f"Available: {report.available_for_compute}"
                )

            except Exception as e:
                logger.error(f"Monitor error: {e}")

            time.sleep(self.report_interval)

    def start(self):
        """Start the monitoring daemon"""
        self.running = True
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()
        logger.info("Hardware monitor started")

    def stop(self):
        """Stop the monitoring daemon"""
        self.running = False
        if hasattr(self, 'thread'):
            self.thread.join(timeout=5)
        logger.info("Hardware monitor stopped")

    def get_latest_report(self) -> Optional[HardwareReport]:
        """Get the most recent report"""
        return self.latest_report

# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

def print_report(report: HardwareReport):
    """Pretty print a hardware report"""
    print(f"""
╔═══════════════════════════════════════════════════════════════╗
║           GH0ST_B0Y Hardware Report                           ║
╚═══════════════════════════════════════════════════════════════╝

Node ID:    {report.node_id}
Timestamp:  {report.timestamp}
Platform:   {report.platform}

┌─── CPU ────────────────────────────────────────────────────────
│ Model:      {report.cpu.model}
│ Cores:      {report.cpu.cores_physical} physical / {report.cpu.cores_logical} logical
│ Frequency:  {report.cpu.frequency_mhz:.0f} MHz
│ Usage:      {report.cpu.usage_percent:.1f}%
│ Available:  {report.cpu.available_percent:.1f}%
│ Temp:       {f'{report.cpu.temperature_c:.1f}°C' if report.cpu.temperature_c else 'N/A'}
└────────────────────────────────────────────────────────────────
""")

    for i, gpu in enumerate(report.gpus):
        print(f"""┌─── GPU {i} ──────────────────────────────────────────────────────
│ Name:       {gpu.name}
│ VRAM:       {gpu.memory_total_mb}MB total / {gpu.memory_free_mb}MB free
│ Usage:      {gpu.usage_percent:.1f}%
│ Temp:       {f'{gpu.temperature_c:.1f}°C' if gpu.temperature_c else 'N/A'}
│ CUDA:       {'Yes' if gpu.cuda_available else 'No'}
└────────────────────────────────────────────────────────────────
""")

    print(f"""┌─── RAM ────────────────────────────────────────────────────────
│ Total:      {report.ram.total_mb}MB
│ Used:       {report.ram.used_mb}MB ({report.ram.usage_percent:.1f}%)
│ Available:  {report.ram.available_mb}MB ({report.ram.available_percent:.1f}%)
└────────────────────────────────────────────────────────────────

┌─── NETWORK ────────────────────────────────────────────────────
│ Hostname:   {report.network.hostname}
│ Local IP:   {report.network.local_ip}
│ Public IP:  {report.network.public_ip or 'N/A'}
│ Latency:    {f'{report.network.latency_ms:.1f}ms' if report.network.latency_ms else 'N/A'}
└────────────────────────────────────────────────────────────────

╔═══════════════════════════════════════════════════════════════╗
║  COMPUTE SCORE:  {report.compute_score:>5.1f} / 100                              ║
║  AVAILABLE:      {'YES ✓' if report.available_for_compute else 'NO ✗':>6}                                    ║
╚═══════════════════════════════════════════════════════════════╝
""")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="GH0ST_B0Y Hardware Monitor")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--report", action="store_true", help="One-time report")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--interval", type=int, default=60, help="Report interval (seconds)")
    args = parser.parse_args()

    detector = HardwareDetector()

    if args.report or (not args.daemon):
        report = detector.get_full_report()
        if args.json:
            print(json.dumps(asdict(report), indent=2))
        else:
            print_report(report)

    if args.daemon:
        print("""
╔═══════════════════════════════════════════════════════════════╗
║           GH0ST_B0Y Hardware Monitor - Daemon Mode            ║
║           🐕 In Memory of GHOST • April 7, 2025 🐕            ║
╚═══════════════════════════════════════════════════════════════╝

Starting hardware monitoring daemon...
Press Ctrl+C to stop.
""")
        daemon = HardwareMonitorDaemon(report_interval=args.interval)
        daemon.start()

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            daemon.stop()
            print("\nDaemon stopped.")

if __name__ == "__main__":
    main()
