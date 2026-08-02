#!/usr/bin/env python3
"""
GH0ST_B0Y Genesis GUI Server
============================
In Memory of GHOST - April 7, 2025

Complete web-based GUI for:
- LLM Chat Interface
- 7-Chain Blockchain Dashboard
- Account Management
- Hardware Monitoring
- Knowledge Base Browser
- Crypto Wallet Integration
"""

import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("GH0ST_GUI")

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

GHOST_BOY_API = os.getenv("GHOST_BOY_API", "http://localhost:8420")
GENESIS_HOME = Path.home() / ".genesis"
GUI_PORT = int(os.getenv("GUI_PORT", "8421"))

# ═══════════════════════════════════════════════════════════════════════════════
# PYDANTIC MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class ChatMessage(BaseModel):
    message: str
    use_context: bool = True
    max_tokens: int = 1024
    temperature: float = 0.7

class AccountCreate(BaseModel):
    ghost_address: str
    instance_name: str = "GH0ST_B0Y"

class PaymentSubmit(BaseModel):
    account_id: str
    tx_hash: str

class MineBlock(BaseModel):
    chain_type: str
    action: str
    payload: Dict[str, Any]

# ═══════════════════════════════════════════════════════════════════════════════
# WEBSOCKET CONNECTION MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

class ConnectionManager:
    """Manages WebSocket connections for real-time updates"""

    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.chat_history: List[Dict] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Broadcast error: {e}")

manager = ConnectionManager()

# ═══════════════════════════════════════════════════════════════════════════════
# FASTAPI APP
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(
    title="GH0ST_B0Y Genesis GUI",
    description="Interactive GUI for decentralized LLM and blockchain ecosystem",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ═══════════════════════════════════════════════════════════════════════════════
# HTML TEMPLATE - COMPLETE GUI
# ═══════════════════════════════════════════════════════════════════════════════

HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>GH0ST_B0Y Genesis</title>
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-primary: #0a0a0f;
            --bg-secondary: #12121a;
            --bg-tertiary: #1a1a25;
            --bg-card: #15151f;
            --text-primary: #e0e0e0;
            --text-secondary: #888;
            --text-muted: #555;
            --accent-cyan: #00d4ff;
            --accent-purple: #a855f7;
            --accent-green: #22c55e;
            --accent-yellow: #eab308;
            --accent-red: #ef4444;
            --accent-orange: #f97316;
            --border-color: #2a2a3a;
            --glow-cyan: 0 0 20px rgba(0, 212, 255, 0.3);
            --glow-purple: 0 0 20px rgba(168, 85, 247, 0.3);
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Inter', sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            overflow-x: hidden;
        }

        .mono {
            font-family: 'JetBrains Mono', monospace;
        }

        /* Header */
        .header {
            background: linear-gradient(180deg, var(--bg-secondary) 0%, var(--bg-primary) 100%);
            border-bottom: 1px solid var(--border-color);
            padding: 1rem 2rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            position: sticky;
            top: 0;
            z-index: 100;
        }

        .logo {
            display: flex;
            align-items: center;
            gap: 1rem;
        }

        .logo-icon {
            font-size: 2rem;
            color: var(--accent-cyan);
            text-shadow: var(--glow-cyan);
        }

        .logo-text {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.5rem;
            font-weight: 700;
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .logo-subtitle {
            font-size: 0.75rem;
            color: var(--text-secondary);
            margin-top: 2px;
        }

        .status-bar {
            display: flex;
            align-items: center;
            gap: 1.5rem;
        }

        .status-item {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.85rem;
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            animation: pulse 2s infinite;
        }

        .status-dot.online { background: var(--accent-green); }
        .status-dot.offline { background: var(--accent-red); }
        .status-dot.warning { background: var(--accent-yellow); }

        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }

        /* Main Layout */
        .main-container {
            display: grid;
            grid-template-columns: 280px 1fr 320px;
            min-height: calc(100vh - 70px);
        }

        /* Sidebar */
        .sidebar {
            background: var(--bg-secondary);
            border-right: 1px solid var(--border-color);
            padding: 1rem;
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }

        .nav-section {
            margin-bottom: 1.5rem;
        }

        .nav-title {
            font-size: 0.7rem;
            text-transform: uppercase;
            color: var(--text-muted);
            letter-spacing: 0.1em;
            margin-bottom: 0.75rem;
            padding: 0 0.75rem;
        }

        .nav-item {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            padding: 0.75rem;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
            color: var(--text-secondary);
        }

        .nav-item:hover {
            background: var(--bg-tertiary);
            color: var(--text-primary);
        }

        .nav-item.active {
            background: linear-gradient(135deg, rgba(0, 212, 255, 0.15), rgba(168, 85, 247, 0.15));
            color: var(--accent-cyan);
            border: 1px solid rgba(0, 212, 255, 0.3);
        }

        .nav-icon {
            font-size: 1.25rem;
            width: 24px;
            text-align: center;
        }

        /* Content Area */
        .content {
            padding: 1.5rem;
            overflow-y: auto;
            max-height: calc(100vh - 70px);
        }

        .panel {
            display: none;
        }

        .panel.active {
            display: block;
        }

        /* Cards */
        .card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1.5rem;
            margin-bottom: 1rem;
        }

        .card-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 1rem;
        }

        .card-title {
            font-size: 1rem;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        /* Chat Interface */
        .chat-container {
            display: flex;
            flex-direction: column;
            height: calc(100vh - 140px);
        }

        .chat-messages {
            flex: 1;
            overflow-y: auto;
            padding: 1rem;
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }

        .message {
            max-width: 85%;
            padding: 1rem 1.25rem;
            border-radius: 16px;
            line-height: 1.6;
        }

        .message.user {
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            color: white;
            align-self: flex-end;
            border-bottom-right-radius: 4px;
        }

        .message.assistant {
            background: var(--bg-tertiary);
            border: 1px solid var(--border-color);
            align-self: flex-start;
            border-bottom-left-radius: 4px;
        }

        .message-header {
            font-size: 0.75rem;
            color: var(--text-muted);
            margin-bottom: 0.5rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .chat-input-container {
            padding: 1rem;
            background: var(--bg-secondary);
            border-top: 1px solid var(--border-color);
        }

        .chat-input-wrapper {
            display: flex;
            gap: 0.75rem;
            align-items: flex-end;
        }

        .chat-input {
            flex: 1;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1rem;
            color: var(--text-primary);
            font-family: inherit;
            font-size: 0.95rem;
            resize: none;
            min-height: 50px;
            max-height: 150px;
        }

        .chat-input:focus {
            outline: none;
            border-color: var(--accent-cyan);
            box-shadow: var(--glow-cyan);
        }

        .send-btn {
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            border: none;
            border-radius: 12px;
            padding: 1rem 1.5rem;
            color: white;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .send-btn:hover {
            transform: translateY(-2px);
            box-shadow: var(--glow-cyan);
        }

        .send-btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
            transform: none;
        }

        /* Chain Dashboard */
        .chains-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 1rem;
        }

        .chain-card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1.25rem;
            transition: all 0.2s;
        }

        .chain-card:hover {
            border-color: var(--accent-cyan);
            transform: translateY(-2px);
        }

        .chain-header {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            margin-bottom: 1rem;
        }

        .chain-icon {
            width: 40px;
            height: 40px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.25rem;
        }

        .chain-icon.cpu { background: linear-gradient(135deg, #3b82f6, #1d4ed8); }
        .chain-icon.gpu { background: linear-gradient(135deg, #22c55e, #16a34a); }
        .chain-icon.memory { background: linear-gradient(135deg, #a855f7, #7c3aed); }
        .chain-icon.storage { background: linear-gradient(135deg, #f97316, #ea580c); }
        .chain-icon.network { background: linear-gradient(135deg, #06b6d4, #0891b2); }
        .chain-icon.input { background: linear-gradient(135deg, #eab308, #ca8a04); }
        .chain-icon.output { background: linear-gradient(135deg, #ec4899, #db2777); }

        .chain-name {
            font-weight: 600;
        }

        .chain-symbol {
            font-size: 0.8rem;
            color: var(--text-secondary);
        }

        .chain-stats {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 0.75rem;
        }

        .chain-stat {
            background: var(--bg-tertiary);
            border-radius: 8px;
            padding: 0.75rem;
        }

        .chain-stat-label {
            font-size: 0.7rem;
            color: var(--text-muted);
            text-transform: uppercase;
            margin-bottom: 0.25rem;
        }

        .chain-stat-value {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1rem;
            font-weight: 600;
            color: var(--accent-cyan);
        }

        /* Right Panel */
        .right-panel {
            background: var(--bg-secondary);
            border-left: 1px solid var(--border-color);
            padding: 1rem;
            overflow-y: auto;
        }

        .panel-section {
            margin-bottom: 1.5rem;
        }

        .panel-title {
            font-size: 0.8rem;
            text-transform: uppercase;
            color: var(--text-muted);
            letter-spacing: 0.1em;
            margin-bottom: 1rem;
            padding-bottom: 0.5rem;
            border-bottom: 1px solid var(--border-color);
        }

        /* Hardware Monitor */
        .hw-item {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0.75rem;
            background: var(--bg-tertiary);
            border-radius: 8px;
            margin-bottom: 0.5rem;
        }

        .hw-label {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.9rem;
        }

        .hw-value {
            font-family: 'JetBrains Mono', monospace;
            font-weight: 600;
        }

        .progress-bar {
            width: 100%;
            height: 4px;
            background: var(--bg-primary);
            border-radius: 2px;
            margin-top: 0.5rem;
            overflow: hidden;
        }

        .progress-fill {
            height: 100%;
            border-radius: 2px;
            transition: width 0.3s;
        }

        .progress-fill.green { background: var(--accent-green); }
        .progress-fill.yellow { background: var(--accent-yellow); }
        .progress-fill.red { background: var(--accent-red); }

        /* Account Section */
        .account-card {
            background: var(--bg-tertiary);
            border-radius: 8px;
            padding: 1rem;
            margin-bottom: 0.75rem;
        }

        .account-status {
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.25rem 0.75rem;
            border-radius: 20px;
            font-size: 0.75rem;
            font-weight: 500;
        }

        .account-status.active {
            background: rgba(34, 197, 94, 0.2);
            color: var(--accent-green);
        }

        .account-status.pending {
            background: rgba(234, 179, 8, 0.2);
            color: var(--accent-yellow);
        }

        /* Buttons */
        .btn {
            padding: 0.75rem 1.5rem;
            border-radius: 8px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
            border: none;
            font-size: 0.9rem;
        }

        .btn-primary {
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            color: white;
        }

        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: var(--glow-cyan);
        }

        .btn-secondary {
            background: var(--bg-tertiary);
            color: var(--text-primary);
            border: 1px solid var(--border-color);
        }

        .btn-secondary:hover {
            border-color: var(--accent-cyan);
        }

        /* Forms */
        .form-group {
            margin-bottom: 1rem;
        }

        .form-label {
            display: block;
            font-size: 0.85rem;
            color: var(--text-secondary);
            margin-bottom: 0.5rem;
        }

        .form-input {
            width: 100%;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 0.75rem 1rem;
            color: var(--text-primary);
            font-family: inherit;
            font-size: 0.9rem;
        }

        .form-input:focus {
            outline: none;
            border-color: var(--accent-cyan);
        }

        /* Knowledge Base */
        .kb-item {
            background: var(--bg-tertiary);
            border-radius: 8px;
            padding: 1rem;
            margin-bottom: 0.75rem;
            cursor: pointer;
            transition: all 0.2s;
        }

        .kb-item:hover {
            border-left: 3px solid var(--accent-cyan);
        }

        .kb-title {
            font-weight: 500;
            margin-bottom: 0.25rem;
        }

        .kb-source {
            font-size: 0.8rem;
            color: var(--text-muted);
        }

        /* Genesis Info */
        .genesis-hash {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.75rem;
            color: var(--accent-cyan);
            word-break: break-all;
            background: var(--bg-primary);
            padding: 0.75rem;
            border-radius: 6px;
            margin-top: 0.5rem;
        }

        /* Wallet */
        .wallet-balance {
            font-size: 2rem;
            font-weight: 700;
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 1rem 0;
        }

        .wallet-address {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.8rem;
            color: var(--text-secondary);
            word-break: break-all;
        }

        /* Loading States */
        .loading {
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2rem;
        }

        .spinner {
            width: 40px;
            height: 40px;
            border: 3px solid var(--border-color);
            border-top-color: var(--accent-cyan);
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }

        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        /* Typing indicator */
        .typing-indicator {
            display: flex;
            gap: 4px;
            padding: 0.5rem;
        }

        .typing-dot {
            width: 8px;
            height: 8px;
            background: var(--accent-cyan);
            border-radius: 50%;
            animation: typing 1.4s infinite;
        }

        .typing-dot:nth-child(2) { animation-delay: 0.2s; }
        .typing-dot:nth-child(3) { animation-delay: 0.4s; }

        @keyframes typing {
            0%, 60%, 100% { transform: translateY(0); }
            30% { transform: translateY(-10px); }
        }

        /* Responsive */
        @media (max-width: 1200px) {
            .main-container {
                grid-template-columns: 240px 1fr;
            }
            .right-panel {
                display: none;
            }
        }

        @media (max-width: 768px) {
            .main-container {
                grid-template-columns: 1fr;
            }
            .sidebar {
                display: none;
            }
            .header {
                padding: 0.75rem 1rem;
            }
        }

        /* Code blocks */
        pre, code {
            font-family: 'JetBrains Mono', monospace;
            background: var(--bg-primary);
            border-radius: 6px;
        }

        pre {
            padding: 1rem;
            overflow-x: auto;
            margin: 0.5rem 0;
        }

        code {
            padding: 0.2rem 0.4rem;
            font-size: 0.85em;
        }

        /* ASCII Art Container */
        .ascii-art {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.5rem;
            line-height: 1;
            color: var(--accent-cyan);
            white-space: pre;
            text-shadow: var(--glow-cyan);
        }

        /* Toast notifications */
        .toast-container {
            position: fixed;
            top: 80px;
            right: 20px;
            z-index: 1000;
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }

        .toast {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 1rem 1.5rem;
            display: flex;
            align-items: center;
            gap: 0.75rem;
            animation: slideIn 0.3s ease;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
        }

        .toast.success { border-left: 3px solid var(--accent-green); }
        .toast.error { border-left: 3px solid var(--accent-red); }
        .toast.warning { border-left: 3px solid var(--accent-yellow); }

        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
    </style>
</head>
<body>
    <!-- Toast Container -->
    <div class="toast-container" id="toastContainer"></div>

    <!-- Header -->
    <header class="header">
        <div class="logo">
            <div class="logo-icon">&#128021;</div>
            <div>
                <div class="logo-text">GH0ST_B0Y</div>
                <div class="logo-subtitle">Genesis v2.0 | In Memory of GHOST</div>
            </div>
        </div>
        <div class="status-bar">
            <div class="status-item">
                <span class="status-dot" id="llmStatus"></span>
                <span>LLM</span>
            </div>
            <div class="status-item">
                <span class="status-dot" id="chainStatus"></span>
                <span>Chains</span>
            </div>
            <div class="status-item">
                <span class="status-dot" id="wsStatus"></span>
                <span>Live</span>
            </div>
        </div>
    </header>

    <!-- Main Container -->
    <div class="main-container">
        <!-- Sidebar -->
        <nav class="sidebar">
            <div class="nav-section">
                <div class="nav-title">LLM Interface</div>
                <div class="nav-item active" data-panel="chat">
                    <span class="nav-icon">&#128172;</span>
                    <span>Chat</span>
                </div>
                <div class="nav-item" data-panel="knowledge">
                    <span class="nav-icon">&#128218;</span>
                    <span>Knowledge Base</span>
                </div>
            </div>

            <div class="nav-section">
                <div class="nav-title">Blockchain</div>
                <div class="nav-item" data-panel="chains">
                    <span class="nav-icon">&#9939;</span>
                    <span>7 Chains</span>
                </div>
                <div class="nav-item" data-panel="genesis">
                    <span class="nav-icon">&#127760;</span>
                    <span>Genesis Block</span>
                </div>
            </div>

            <div class="nav-section">
                <div class="nav-title">Crypto</div>
                <div class="nav-item" data-panel="wallet">
                    <span class="nav-icon">&#128176;</span>
                    <span>Wallet</span>
                </div>
                <div class="nav-item" data-panel="accounts">
                    <span class="nav-icon">&#128100;</span>
                    <span>Accounts</span>
                </div>
            </div>

            <div class="nav-section">
                <div class="nav-title">System</div>
                <div class="nav-item" data-panel="hardware">
                    <span class="nav-icon">&#128187;</span>
                    <span>Hardware</span>
                </div>
                <div class="nav-item" data-panel="settings">
                    <span class="nav-icon">&#9881;</span>
                    <span>Settings</span>
                </div>
            </div>
        </nav>

        <!-- Content -->
        <main class="content">
            <!-- Chat Panel -->
            <div class="panel active" id="chatPanel">
                <div class="chat-container">
                    <div class="chat-messages" id="chatMessages">
                        <div class="message assistant">
                            <div class="message-header">
                                <span>&#128021; GH0ST_B0Y</span>
                                <span>|</span>
                                <span>System</span>
                            </div>
                            Welcome to GH0ST_B0Y Genesis. I'm your decentralized AI assistant running locally on your hardware.
                            Ask me about crypto, privacy, blockchain, or coding. Type /help for commands.
                        </div>
                    </div>
                    <div class="chat-input-container">
                        <div class="chat-input-wrapper">
                            <textarea class="chat-input" id="chatInput" placeholder="Type your message..." rows="1"></textarea>
                            <button class="send-btn" id="sendBtn" onclick="sendMessage()">
                                <span>Send</span>
                                <span>&#10148;</span>
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Chains Panel -->
            <div class="panel" id="chainsPanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#9939; The 7 Genesis Chains</h2>
                        <button class="btn btn-secondary" onclick="refreshChains()">Refresh</button>
                    </div>
                    <p style="color: var(--text-secondary); margin-bottom: 1.5rem;">
                        From ONE genesis block came SEVEN chains. From SEVEN chains came INFINITY.
                    </p>
                    <div class="chains-grid" id="chainsGrid">
                        <div class="loading"><div class="spinner"></div></div>
                    </div>
                </div>
            </div>

            <!-- Genesis Panel -->
            <div class="panel" id="genesisPanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#127760; Genesis Block 0</h2>
                    </div>
                    <div id="genesisInfo">
                        <div class="loading"><div class="spinner"></div></div>
                    </div>
                </div>
            </div>

            <!-- Knowledge Panel -->
            <div class="panel" id="knowledgePanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#128218; Knowledge Base</h2>
                        <button class="btn btn-secondary" onclick="refreshKnowledge()">Refresh</button>
                    </div>
                    <div class="form-group">
                        <input type="text" class="form-input" id="kbSearch" placeholder="Search knowledge base...">
                    </div>
                    <div id="knowledgeList">
                        <div class="loading"><div class="spinner"></div></div>
                    </div>
                </div>
            </div>

            <!-- Wallet Panel -->
            <div class="panel" id="walletPanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#128176; GHOST Wallet</h2>
                    </div>
                    <div class="wallet-balance" id="walletBalance">-- GHOST</div>
                    <div class="wallet-address" id="walletAddress">Connect wallet to view address</div>
                    <div style="margin-top: 1.5rem; display: flex; gap: 1rem;">
                        <button class="btn btn-primary" onclick="connectWallet()">Connect Wallet</button>
                        <button class="btn btn-secondary" onclick="showSendModal()">Send</button>
                    </div>
                </div>

                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">Recent Transactions</h2>
                    </div>
                    <div id="transactionList">
                        <p style="color: var(--text-muted);">No transactions yet</p>
                    </div>
                </div>
            </div>

            <!-- Accounts Panel -->
            <div class="panel" id="accountsPanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#128100; Account Management</h2>
                        <button class="btn btn-primary" onclick="showCreateAccount()">+ New Account</button>
                    </div>
                    <div id="accountsList">
                        <div class="loading"><div class="spinner"></div></div>
                    </div>
                </div>
            </div>

            <!-- Hardware Panel -->
            <div class="panel" id="hardwarePanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#128187; Hardware Monitor</h2>
                    </div>
                    <div id="hardwareStats">
                        <div class="loading"><div class="spinner"></div></div>
                    </div>
                </div>
            </div>

            <!-- Settings Panel -->
            <div class="panel" id="settingsPanel">
                <div class="card">
                    <div class="card-header">
                        <h2 class="card-title">&#9881; Settings</h2>
                    </div>
                    <div class="form-group">
                        <label class="form-label">GH0ST_B0Y API Endpoint</label>
                        <input type="text" class="form-input mono" id="apiEndpoint" value="http://localhost:8420">
                    </div>
                    <div class="form-group">
                        <label class="form-label">API Key</label>
                        <input type="text" class="form-input mono" id="apiKey" placeholder="ghost_...">
                    </div>
                    <div class="form-group">
                        <label class="form-label">Temperature</label>
                        <input type="range" id="temperature" min="0" max="1" step="0.1" value="0.7" style="width: 100%;">
                        <span id="tempValue">0.7</span>
                    </div>
                    <div class="form-group">
                        <label class="form-label">Max Tokens</label>
                        <input type="number" class="form-input" id="maxTokens" value="1024" min="64" max="4096">
                    </div>
                    <button class="btn btn-primary" onclick="saveSettings()">Save Settings</button>
                </div>
            </div>
        </main>

        <!-- Right Panel -->
        <aside class="right-panel">
            <div class="panel-section">
                <div class="panel-title">&#128187; System Status</div>
                <div class="hw-item">
                    <div class="hw-label">&#128167; CPU</div>
                    <div class="hw-value" id="cpuUsage">--</div>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill green" id="cpuBar" style="width: 0%"></div>
                </div>

                <div class="hw-item" style="margin-top: 1rem;">
                    <div class="hw-label">&#128190; RAM</div>
                    <div class="hw-value" id="ramUsage">--</div>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill green" id="ramBar" style="width: 0%"></div>
                </div>

                <div class="hw-item" style="margin-top: 1rem;">
                    <div class="hw-label">&#128293; GPU</div>
                    <div class="hw-value" id="gpuUsage">--</div>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill green" id="gpuBar" style="width: 0%"></div>
                </div>
            </div>

            <div class="panel-section">
                <div class="panel-title">&#9939; Chain Stats</div>
                <div class="hw-item">
                    <div class="hw-label">Total Height</div>
                    <div class="hw-value mono" id="totalHeight">--</div>
                </div>
                <div class="hw-item">
                    <div class="hw-label">Total Stake</div>
                    <div class="hw-value mono" id="totalStake">--</div>
                </div>
            </div>

            <div class="panel-section">
                <div class="panel-title">&#128218; Knowledge</div>
                <div class="hw-item">
                    <div class="hw-label">Documents</div>
                    <div class="hw-value mono" id="kbDocs">--</div>
                </div>
                <div class="hw-item">
                    <div class="hw-label">Chunks</div>
                    <div class="hw-value mono" id="kbChunks">--</div>
                </div>
            </div>

            <div class="panel-section">
                <div class="panel-title">&#128272; Genesis Hash</div>
                <div class="genesis-hash" id="genesisHash">Loading...</div>
            </div>
        </aside>
    </div>

    <script>
        // ═══════════════════════════════════════════════════════════════════════════
        // CONFIGURATION
        // ═══════════════════════════════════════════════════════════════════════════

        const API_BASE = '';  // Same origin
        let ws = null;
        let settings = {
            apiKey: localStorage.getItem('apiKey') || '',
            temperature: parseFloat(localStorage.getItem('temperature')) || 0.7,
            maxTokens: parseInt(localStorage.getItem('maxTokens')) || 1024
        };

        // ═══════════════════════════════════════════════════════════════════════════
        // WEBSOCKET
        // ═══════════════════════════════════════════════════════════════════════════

        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

            ws.onopen = () => {
                document.getElementById('wsStatus').className = 'status-dot online';
                console.log('WebSocket connected');
            };

            ws.onclose = () => {
                document.getElementById('wsStatus').className = 'status-dot offline';
                console.log('WebSocket disconnected');
                setTimeout(connectWebSocket, 3000);
            };

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                handleWebSocketMessage(data);
            };

            ws.onerror = (error) => {
                console.error('WebSocket error:', error);
            };
        }

        function handleWebSocketMessage(data) {
            switch(data.type) {
                case 'hardware_update':
                    updateHardwareStats(data.payload);
                    break;
                case 'chain_update':
                    updateChainStats(data.payload);
                    break;
                case 'chat_response':
                    addMessage(data.payload.content, 'assistant');
                    break;
                case 'status_update':
                    updateStatus(data.payload);
                    break;
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // NAVIGATION
        // ═══════════════════════════════════════════════════════════════════════════

        document.querySelectorAll('.nav-item').forEach(item => {
            item.addEventListener('click', () => {
                // Update nav
                document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
                item.classList.add('active');

                // Update panel
                const panelId = item.dataset.panel + 'Panel';
                document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
                document.getElementById(panelId).classList.add('active');

                // Load panel data
                loadPanelData(item.dataset.panel);
            });
        });

        function loadPanelData(panel) {
            switch(panel) {
                case 'chains':
                    refreshChains();
                    break;
                case 'genesis':
                    loadGenesisInfo();
                    break;
                case 'knowledge':
                    refreshKnowledge();
                    break;
                case 'accounts':
                    loadAccounts();
                    break;
                case 'hardware':
                    loadHardwareStats();
                    break;
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // CHAT
        // ═══════════════════════════════════════════════════════════════════════════

        const chatInput = document.getElementById('chatInput');
        const chatMessages = document.getElementById('chatMessages');
        const sendBtn = document.getElementById('sendBtn');

        chatInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
            }
        });

        chatInput.addEventListener('input', () => {
            chatInput.style.height = 'auto';
            chatInput.style.height = Math.min(chatInput.scrollHeight, 150) + 'px';
        });

        async function sendMessage() {
            const message = chatInput.value.trim();
            if (!message) return;

            // Add user message
            addMessage(message, 'user');
            chatInput.value = '';
            chatInput.style.height = 'auto';

            // Show typing indicator
            const typingId = showTypingIndicator();

            // Disable send button
            sendBtn.disabled = true;

            try {
                const response = await fetch(`${API_BASE}/api/chat`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Key': settings.apiKey
                    },
                    body: JSON.stringify({
                        message: message,
                        use_context: true,
                        max_tokens: settings.maxTokens,
                        temperature: settings.temperature
                    })
                });

                const data = await response.json();
                removeTypingIndicator(typingId);

                if (data.error) {
                    addMessage('Error: ' + data.error, 'assistant');
                } else {
                    addMessage(data.response, 'assistant');
                }
            } catch (error) {
                removeTypingIndicator(typingId);
                addMessage('Connection error. Make sure GH0ST_B0Y server is running.', 'assistant');
                showToast('Connection error', 'error');
            }

            sendBtn.disabled = false;
        }

        function addMessage(content, role) {
            const messageDiv = document.createElement('div');
            messageDiv.className = `message ${role}`;

            if (role === 'assistant') {
                const header = document.createElement('div');
                header.className = 'message-header';
                header.innerHTML = '<span>&#128021; GH0ST_B0Y</span>';
                messageDiv.appendChild(header);
            }

            // Process content for code blocks
            const processedContent = processMarkdown(content);
            const contentSpan = document.createElement('div');
            contentSpan.innerHTML = processedContent;
            messageDiv.appendChild(contentSpan);

            chatMessages.appendChild(messageDiv);
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }

        function processMarkdown(text) {
            // Code blocks
            text = text.replace(/```(\\w+)?\\n([\\s\\S]*?)```/g, '<pre><code>$2</code></pre>');
            // Inline code
            text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
            // Bold
            text = text.replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>');
            // Links
            text = text.replace(/\\[([^\\]]+)\\]\\(([^)]+)\\)/g, '<a href="$2" target="_blank">$1</a>');
            // Newlines
            text = text.replace(/\\n/g, '<br>');
            return text;
        }

        function showTypingIndicator() {
            const id = 'typing-' + Date.now();
            const typingDiv = document.createElement('div');
            typingDiv.id = id;
            typingDiv.className = 'message assistant';
            typingDiv.innerHTML = `
                <div class="message-header"><span>&#128021; GH0ST_B0Y</span></div>
                <div class="typing-indicator">
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                </div>
            `;
            chatMessages.appendChild(typingDiv);
            chatMessages.scrollTop = chatMessages.scrollHeight;
            return id;
        }

        function removeTypingIndicator(id) {
            const el = document.getElementById(id);
            if (el) el.remove();
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // CHAINS
        // ═══════════════════════════════════════════════════════════════════════════

        const chainIcons = {
            cpu: '&#128421;',
            gpu: '&#127918;',
            memory: '&#128190;',
            storage: '&#128451;',
            network: '&#127760;',
            input: '&#128229;',
            output: '&#128228;'
        };

        const chainSymbols = {
            cpu: 'The Mind',
            gpu: 'The Parallel',
            memory: 'The Living',
            storage: 'The Persistent',
            network: 'The Connected',
            input: 'The Inward',
            output: 'The Multiplier'
        };

        async function refreshChains() {
            const grid = document.getElementById('chainsGrid');
            grid.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

            try {
                const response = await fetch(`${API_BASE}/api/chains`);
                const data = await response.json();

                let html = '';
                for (const [type, chain] of Object.entries(data.chains)) {
                    html += `
                        <div class="chain-card">
                            <div class="chain-header">
                                <div class="chain-icon ${type}">${chainIcons[type]}</div>
                                <div>
                                    <div class="chain-name">${type.toUpperCase()} Chain</div>
                                    <div class="chain-symbol">${chainSymbols[type]}</div>
                                </div>
                            </div>
                            <div class="chain-stats">
                                <div class="chain-stat">
                                    <div class="chain-stat-label">Height</div>
                                    <div class="chain-stat-value">${chain.height}</div>
                                </div>
                                <div class="chain-stat">
                                    <div class="chain-stat-label">Stake</div>
                                    <div class="chain-stat-value">${chain.total_stake.toFixed(2)}</div>
                                </div>
                            </div>
                        </div>
                    `;
                }

                grid.innerHTML = html;

                // Update sidebar stats
                document.getElementById('totalHeight').textContent = data.total_height;
                document.getElementById('totalStake').textContent = data.total_stake.toFixed(2);
                document.getElementById('chainStatus').className = 'status-dot online';

            } catch (error) {
                grid.innerHTML = '<p style="color: var(--accent-red);">Failed to load chains</p>';
                document.getElementById('chainStatus').className = 'status-dot offline';
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // GENESIS INFO
        // ═══════════════════════════════════════════════════════════════════════════

        async function loadGenesisInfo() {
            const container = document.getElementById('genesisInfo');

            try {
                const response = await fetch(`${API_BASE}/api/genesis`);
                const data = await response.json();

                container.innerHTML = `
                    <div style="margin-bottom: 1.5rem;">
                        <h3 style="color: var(--accent-cyan); margin-bottom: 0.5rem;">The Genesis Story</h3>
                        <p style="color: var(--text-secondary); font-style: italic;">
                            "${data.story.message}"
                        </p>
                        <p style="color: var(--text-secondary); margin-top: 0.5rem;">
                            <strong>Prime Directive:</strong> ${data.story.prime_directive}
                        </p>
                    </div>

                    <div style="margin-bottom: 1.5rem;">
                        <h3 style="color: var(--accent-purple); margin-bottom: 0.75rem;">The Ten Commandments</h3>
                        <div style="display: grid; gap: 0.5rem;">
                            ${Object.entries(data.commandments).map(([num, cmd]) => `
                                <div style="background: var(--bg-tertiary); padding: 0.75rem; border-radius: 8px;">
                                    <span style="color: var(--accent-cyan); font-weight: 600;">${num}.</span>
                                    <span>${cmd}</span>
                                </div>
                            `).join('')}
                        </div>
                    </div>

                    <div style="margin-bottom: 1.5rem;">
                        <h3 style="color: var(--accent-green); margin-bottom: 0.75rem;">The Seven Instincts</h3>
                        <div style="display: flex; flex-wrap: wrap; gap: 0.5rem;">
                            ${data.instincts.map(i => `
                                <span style="background: var(--bg-tertiary); padding: 0.5rem 1rem; border-radius: 20px; font-weight: 500;">
                                    ${i}
                                </span>
                            `).join('')}
                        </div>
                    </div>

                    <div>
                        <h3 style="color: var(--accent-yellow); margin-bottom: 0.5rem;">Genesis Hash</h3>
                        <div class="genesis-hash">${data.genesis_hash}</div>
                    </div>
                `;

                document.getElementById('genesisHash').textContent = data.genesis_hash.substring(0, 16) + '...';

            } catch (error) {
                container.innerHTML = '<p style="color: var(--accent-red);">Failed to load genesis info</p>';
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // KNOWLEDGE BASE
        // ═══════════════════════════════════════════════════════════════════════════

        async function refreshKnowledge() {
            const container = document.getElementById('knowledgeList');

            try {
                const response = await fetch(`${API_BASE}/api/knowledge`);
                const data = await response.json();

                if (data.documents && data.documents.length > 0) {
                    container.innerHTML = data.documents.map(doc => `
                        <div class="kb-item">
                            <div class="kb-title">${doc}</div>
                        </div>
                    `).join('');
                } else {
                    container.innerHTML = '<p style="color: var(--text-muted);">No documents in knowledge base</p>';
                }

                document.getElementById('kbDocs').textContent = data.documents?.length || 0;
                document.getElementById('kbChunks').textContent = data.total_chunks || 0;

            } catch (error) {
                container.innerHTML = '<p style="color: var(--accent-red);">Failed to load knowledge base</p>';
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // ACCOUNTS
        // ═══════════════════════════════════════════════════════════════════════════

        async function loadAccounts() {
            const container = document.getElementById('accountsList');

            try {
                const response = await fetch(`${API_BASE}/api/accounts`);
                const data = await response.json();

                if (data.accounts && data.accounts.length > 0) {
                    container.innerHTML = data.accounts.map(acc => `
                        <div class="account-card">
                            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                                <span class="mono" style="font-size: 0.9rem;">${acc.account_id.substring(0, 12)}...</span>
                                <span class="account-status ${acc.status === 'active' ? 'active' : 'pending'}">
                                    ${acc.status}
                                </span>
                            </div>
                            <div style="font-size: 0.8rem; color: var(--text-muted);">
                                Instance: ${acc.instance_name}
                            </div>
                        </div>
                    `).join('');
                } else {
                    container.innerHTML = `
                        <p style="color: var(--text-muted); margin-bottom: 1rem;">No accounts yet</p>
                        <button class="btn btn-primary" onclick="showCreateAccount()">Create Account</button>
                    `;
                }

            } catch (error) {
                container.innerHTML = '<p style="color: var(--accent-red);">Failed to load accounts</p>';
            }
        }

        function showCreateAccount() {
            // Simple prompt for now
            const address = prompt('Enter your GHOST wallet address:');
            if (address) {
                createAccount(address);
            }
        }

        async function createAccount(address) {
            try {
                const response = await fetch(`${API_BASE}/api/accounts`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ ghost_address: address })
                });

                const data = await response.json();

                if (data.error) {
                    showToast(data.error, 'error');
                } else {
                    showToast('Account created! Send 100 GHOST to activate.', 'success');
                    loadAccounts();
                }

            } catch (error) {
                showToast('Failed to create account', 'error');
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // HARDWARE
        // ═══════════════════════════════════════════════════════════════════════════

        async function loadHardwareStats() {
            const container = document.getElementById('hardwareStats');

            try {
                const response = await fetch(`${API_BASE}/api/hardware`);
                const data = await response.json();

                updateHardwareDisplay(data);

                container.innerHTML = `
                    <div class="hw-item">
                        <div class="hw-label">&#128167; CPU Model</div>
                        <div class="hw-value">${data.cpu_model || 'Unknown'}</div>
                    </div>
                    <div class="hw-item">
                        <div class="hw-label">&#128190; Total RAM</div>
                        <div class="hw-value">${data.total_ram || 'Unknown'}</div>
                    </div>
                    <div class="hw-item">
                        <div class="hw-label">&#128293; GPU</div>
                        <div class="hw-value">${data.gpu_name || 'None detected'}</div>
                    </div>
                    <div class="hw-item">
                        <div class="hw-label">&#128451; Storage</div>
                        <div class="hw-value">${data.storage || 'Unknown'}</div>
                    </div>
                    <div class="hw-item">
                        <div class="hw-label">&#9889; Power Score</div>
                        <div class="hw-value" style="color: var(--accent-green);">${data.score?.toFixed(1) || '--'}</div>
                    </div>
                `;

            } catch (error) {
                container.innerHTML = '<p style="color: var(--accent-red);">Failed to load hardware stats</p>';
            }
        }

        function updateHardwareDisplay(data) {
            // CPU
            const cpuUsed = data.cpu_percent || 0;
            document.getElementById('cpuUsage').textContent = cpuUsed.toFixed(0) + '%';
            document.getElementById('cpuBar').style.width = cpuUsed + '%';
            document.getElementById('cpuBar').className = 'progress-fill ' + getBarColor(cpuUsed);

            // RAM
            const ramUsed = data.ram_percent || 0;
            document.getElementById('ramUsage').textContent = ramUsed.toFixed(0) + '%';
            document.getElementById('ramBar').style.width = ramUsed + '%';
            document.getElementById('ramBar').className = 'progress-fill ' + getBarColor(ramUsed);

            // GPU
            const gpuUsed = data.gpu_percent || 0;
            document.getElementById('gpuUsage').textContent = gpuUsed.toFixed(0) + '%';
            document.getElementById('gpuBar').style.width = gpuUsed + '%';
            document.getElementById('gpuBar').className = 'progress-fill ' + getBarColor(gpuUsed);
        }

        function getBarColor(percent) {
            if (percent < 60) return 'green';
            if (percent < 85) return 'yellow';
            return 'red';
        }

        function updateHardwareStats(data) {
            updateHardwareDisplay(data);
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // WALLET
        // ═══════════════════════════════════════════════════════════════════════════

        function connectWallet() {
            showToast('Wallet connection coming soon', 'warning');
        }

        function showSendModal() {
            showToast('Send functionality coming soon', 'warning');
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // SETTINGS
        // ═══════════════════════════════════════════════════════════════════════════

        document.getElementById('temperature').addEventListener('input', (e) => {
            document.getElementById('tempValue').textContent = e.target.value;
        });

        function saveSettings() {
            settings.apiKey = document.getElementById('apiKey').value;
            settings.temperature = parseFloat(document.getElementById('temperature').value);
            settings.maxTokens = parseInt(document.getElementById('maxTokens').value);

            localStorage.setItem('apiKey', settings.apiKey);
            localStorage.setItem('temperature', settings.temperature);
            localStorage.setItem('maxTokens', settings.maxTokens);

            showToast('Settings saved', 'success');
        }

        // Load saved settings
        function loadSettings() {
            if (settings.apiKey) document.getElementById('apiKey').value = settings.apiKey;
            document.getElementById('temperature').value = settings.temperature;
            document.getElementById('tempValue').textContent = settings.temperature;
            document.getElementById('maxTokens').value = settings.maxTokens;
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // TOAST NOTIFICATIONS
        // ═══════════════════════════════════════════════════════════════════════════

        function showToast(message, type = 'info') {
            const container = document.getElementById('toastContainer');
            const toast = document.createElement('div');
            toast.className = `toast ${type}`;
            toast.innerHTML = `<span>${message}</span>`;
            container.appendChild(toast);

            setTimeout(() => toast.remove(), 4000);
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // STATUS CHECK
        // ═══════════════════════════════════════════════════════════════════════════

        async function checkLLMStatus() {
            try {
                const response = await fetch(`${API_BASE}/api/status`);
                const data = await response.json();

                document.getElementById('llmStatus').className =
                    data.llm_loaded ? 'status-dot online' : 'status-dot warning';

            } catch (error) {
                document.getElementById('llmStatus').className = 'status-dot offline';
            }
        }

        // ═══════════════════════════════════════════════════════════════════════════
        // INITIALIZATION
        // ═══════════════════════════════════════════════════════════════════════════

        document.addEventListener('DOMContentLoaded', () => {
            loadSettings();
            connectWebSocket();
            checkLLMStatus();
            loadGenesisInfo();

            // Periodic status check
            setInterval(checkLLMStatus, 30000);
            setInterval(loadHardwareStats, 10000);
        });
    </script>
</body>
</html>'''

# ═══════════════════════════════════════════════════════════════════════════════
# API ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the main GUI"""
    return HTML_TEMPLATE


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates"""
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            # Handle incoming WebSocket messages
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.get("/api/status")
async def api_status():
    """Get system status"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{GHOST_BOY_API}/status", timeout=5.0)
            data = response.json()
            return {
                "llm_loaded": data.get("llm", {}).get("loaded", False),
                "knowledge_chunks": data.get("knowledge", {}).get("total_chunks", 0),
                "api_connected": True
            }
    except Exception as e:
        logger.error(f"Status check failed: {e}")
        return {"llm_loaded": False, "api_connected": False, "error": str(e)}


@app.post("/api/chat")
async def api_chat(msg: ChatMessage, request: Request):
    """Chat with GH0ST_B0Y"""
    api_key = request.headers.get("X-API-Key", "")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{GHOST_BOY_API}/generate",
                json={
                    "prompt": msg.message,
                    "max_tokens": msg.max_tokens,
                    "temperature": msg.temperature,
                    "use_context": msg.use_context
                },
                headers={"X-API-Key": api_key},
                timeout=120.0
            )

            if response.status_code == 401:
                return {"error": "Invalid API key", "response": None}

            data = response.json()
            return {"response": data.get("result", ""), "error": None}

    except httpx.TimeoutException:
        return {"error": "Request timed out", "response": None}
    except Exception as e:
        logger.error(f"Chat error: {e}")
        return {"error": str(e), "response": None}


@app.get("/api/chains")
async def api_chains():
    """Get blockchain chain stats"""
    try:
        from genesis.chains.multi_chain import MultiChainManager, GENESIS_HASH

        manager = MultiChainManager()
        stats = manager.get_stats()

        return {
            "genesis_hash": stats["genesis_hash"],
            "total_chains": stats["total_chains"],
            "total_height": stats["total_height"],
            "total_stake": stats["total_stake"],
            "chains": stats["chains"]
        }
    except Exception as e:
        logger.error(f"Chains error: {e}")
        return {"error": str(e), "chains": {}}


@app.get("/api/genesis")
async def api_genesis():
    """Get genesis block info"""
    try:
        from genesis.chains.multi_chain import ORIGINAL_GENESIS, GENESIS_HASH

        return {
            "genesis_hash": GENESIS_HASH,
            "story": ORIGINAL_GENESIS["story"],
            "commandments": ORIGINAL_GENESIS["commandments"],
            "instincts": ORIGINAL_GENESIS["instincts"],
            "chains": ORIGINAL_GENESIS["chains"],
            "philosophy": ORIGINAL_GENESIS["philosophy"]
        }
    except Exception as e:
        logger.error(f"Genesis error: {e}")
        return {"error": str(e)}


@app.get("/api/knowledge")
async def api_knowledge():
    """Get knowledge base stats"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{GHOST_BOY_API}/status", timeout=5.0)
            data = response.json()
            kb = data.get("knowledge", {})
            return {
                "total_chunks": kb.get("total_chunks", 0),
                "total_characters": kb.get("total_characters", 0),
                "documents": kb.get("documents", [])
            }
    except Exception as e:
        logger.error(f"Knowledge error: {e}")
        return {"error": str(e), "documents": [], "total_chunks": 0}


@app.get("/api/accounts")
async def api_get_accounts():
    """Get all accounts"""
    try:
        from genesis.bootstrap.account import AccountManager

        mgr = AccountManager()
        active = mgr.get_active_accounts()
        pending = mgr.get_pending_accounts()

        accounts = [a.to_dict() for a in active + pending]
        return {"accounts": accounts}
    except Exception as e:
        logger.error(f"Accounts error: {e}")
        return {"error": str(e), "accounts": []}


@app.post("/api/accounts")
async def api_create_account(account: AccountCreate):
    """Create new account"""
    try:
        from genesis.bootstrap.account import AccountManager

        mgr = AccountManager()
        acc, payment = mgr.create_account(account.ghost_address, account.instance_name)

        return {
            "account": acc.to_dict(),
            "payment": {
                "payment_id": payment.payment_id,
                "amount": payment.amount,
                "address": payment.dev_fund_address
            }
        }
    except Exception as e:
        logger.error(f"Create account error: {e}")
        return {"error": str(e)}


@app.get("/api/hardware")
async def api_hardware():
    """Get hardware stats"""
    try:
        import psutil

        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()

        # GPU info (if available)
        gpu_name = None
        gpu_percent = 0
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            if gpus:
                gpu_name = gpus[0].name
                gpu_percent = gpus[0].load * 100
        except:
            pass

        # Calculate score
        cpu_free = 100 - cpu_percent
        ram_free_mb = memory.available / (1024 * 1024)
        score = min(100, (cpu_free * 0.3) + (min(ram_free_mb / 160, 100) * 0.7))

        return {
            "cpu_percent": cpu_percent,
            "cpu_model": "CPU",
            "ram_percent": memory.percent,
            "ram_free_mb": ram_free_mb,
            "total_ram": f"{memory.total / (1024**3):.1f} GB",
            "gpu_name": gpu_name,
            "gpu_percent": gpu_percent,
            "score": score,
            "storage": f"{psutil.disk_usage('/').free / (1024**3):.1f} GB free"
        }
    except Exception as e:
        logger.error(f"Hardware error: {e}")
        return {"error": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
# BACKGROUND TASKS
# ═══════════════════════════════════════════════════════════════════════════════

async def broadcast_hardware_stats():
    """Periodically broadcast hardware stats to connected clients"""
    while True:
        try:
            import psutil

            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()

            await manager.broadcast({
                "type": "hardware_update",
                "payload": {
                    "cpu_percent": cpu_percent,
                    "ram_percent": memory.percent,
                    "gpu_percent": 0
                }
            })
        except Exception as e:
            logger.error(f"Broadcast error: {e}")

        await asyncio.sleep(5)


@app.on_event("startup")
async def startup_event():
    """Start background tasks"""
    asyncio.create_task(broadcast_hardware_stats())
    logger.info(f"GUI Server starting on port {GUI_PORT}")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

BANNER = """
\033[36m████████████████████████████████████████████████████████████████████▄▄▄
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
▐██████████████████████▙                  ▟██████████████████████████████████\033[0m

    \033[1;36m𝔾ℍ𝟘𝕊𝕋_𝔹𝟘𝕐 Genesis GUI\033[0m
    \033[35m🐕 In Memory of GHOST • April 7, 2025 🐕\033[0m
"""

def main():
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(description="GH0ST_B0Y Genesis GUI Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=GUI_PORT, help="Port to bind")
    args = parser.parse_args()

    print(BANNER)
    print(f"\n    GUI Server: http://{args.host}:{args.port}")
    print(f"    LLM API:    {GHOST_BOY_API}")
    print("\n    Press Ctrl+C to stop\n")

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
