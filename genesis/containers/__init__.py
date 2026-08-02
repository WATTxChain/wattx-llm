"""
Genesis Containers - Virtual Hardware Component Containers

Each hardware component (CPU, GPU, Memory, Storage, Network, Input, Output)
runs in its own isolated container, all orchestrated within a unified "PC Case".

This is the virtual machine architecture for WATTxLLM:

    ┌─────────────────────────────────────────────────────────────────┐
    │                    PC CASE CONTAINER                             │
    │  ┌─────────────────────────────────────────────────────────────┐ │
    │  │                    CONTROL BUS                               │ │
    │  └─────────────────────────────────────────────────────────────┘ │
    │                                                                  │
    │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐               │
    │  │   CPU   │ │   GPU   │ │ MEMORY  │ │ STORAGE │               │
    │  │Container│ │Container│ │Container│ │Container│               │
    │  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘               │
    │       │           │           │           │                     │
    │  ┌────┴───────────┴───────────┴───────────┴────┐               │
    │  │              INTERNAL BUS                    │               │
    │  └────┬───────────┬───────────┬────────────────┘               │
    │       │           │           │                                 │
    │  ┌────┴────┐ ┌────┴────┐ ┌────┴────┐                           │
    │  │ NETWORK │ │  INPUT  │ │ OUTPUT  │                           │
    │  │Container│ │Container│ │Container│                           │
    │  └─────────┘ └─────────┘ └─────────┘                           │
    └─────────────────────────────────────────────────────────────────┘

Each container:
- Has its own blockchain (one of the 7 chains)
- Stores data encrypted with AES-256-GCM
- Communicates via the internal bus
- Can be deployed anywhere via RPC or full node
"""

from genesis.containers.component_container import ComponentContainer, ContainerState
from genesis.containers.pc_case import PCCase, CaseConfig

__all__ = [
    "ComponentContainer",
    "ContainerState",
    "PCCase",
    "CaseConfig",
]
