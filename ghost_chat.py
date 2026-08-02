#!/usr/bin/env python3
"""
GH0ST_B0Y CLI Chat Interface
============================
In Memory of GHOST - April 7, 2025

Interactive terminal chat with the GH0ST_B0Y persona and local LLM.
"""

import sys
import os
import asyncio
import warnings

# Suppress noisy warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message=".*urllib3.*")
warnings.filterwarnings("ignore", message=".*chardet.*")
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import readline  # For better input handling
from pathlib import Path
from typing import Optional, List

# Add genesis to path
sys.path.insert(0, str(Path(__file__).parent))

# ═══════════════════════════════════════════════════════════════════════════
# BANNER
# ═══════════════════════════════════════════════════════════════════════════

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

    \033[1;36m𝔾ℍ𝟘𝕊𝕋_𝔹𝟘𝕐\033[0m v0.0.1 - CLI Chat
    \033[35m🐕 In Memory of GHOST • April 7, 2025 🐕\033[0m

    Type your message and press Enter.
    Commands: /help, /code, /clear, /quit
"""

HELP_TEXT = """
\033[1;33mCommands:\033[0m
  /help     - Show this help
  /code     - Switch to code generation mode
  /chat     - Switch to general chat mode
  /clear    - Clear conversation history
  /model    - Show current model info
  /search   - Search knowledge base
  /quit     - Exit

\033[1;33mTips:\033[0m
  - Ask about crypto, privacy, blockchain, or coding
  - Request code with "write a function to..."
  - Knowledge base has 41 entries on privacy tech, security, etc.
"""

# ═══════════════════════════════════════════════════════════════════════════
# CHAT CLASS
# ═══════════════════════════════════════════════════════════════════════════

class GhostBoyChat:
    def __init__(self):
        self.llm = None
        self.history: List[dict] = []
        self.mode = "chat"  # chat or code
        self.knowledge_base = None
        self.persona_prompt = None

    def load_model(self, model_name: str = "deepseek-coder"):
        """Load the LLM model"""
        from llama_cpp import Llama

        models_dir = Path.home() / ".genesis" / "models" / "quantized"

        # Find model
        if model_name == "deepseek-coder":
            model_path = models_dir / "deepseek-coder" / "deepseek-coder-6.7b-instruct.Q4_K_M.gguf"
        else:
            model_path = models_dir / "mistral-7b" / "mistral-7b-instruct-v0.2.Q4_K_M.gguf"

        if not model_path.exists():
            # Fallback to any available model
            for p in models_dir.rglob("*.gguf"):
                model_path = p
                break

        print(f"\033[33mLoading model: {model_path.name}...\033[0m")

        self.llm = Llama(
            model_path=str(model_path),
            n_ctx=2048,  # Reduced from 4096 to save RAM
            n_threads=4,
            n_batch=256,  # Smaller batch size
            use_mmap=True,  # Memory-map the model file
            use_mlock=False,  # Don't lock in RAM, allow swapping
            verbose=False
        )

        self.model_name = model_path.stem
        print(f"\033[32mModel loaded: {self.model_name}\033[0m\n")

    def load_persona(self):
        """Load the GH0ST_B0Y persona prompt"""
        try:
            from genesis.persona.prompts.ghost_boy import GHOST_BOY_PERSONA_PROMPT, GHOST_BOY_CODING_PROMPT
            self.persona_prompt = GHOST_BOY_PERSONA_PROMPT
            self.coding_prompt = GHOST_BOY_CODING_PROMPT
            print("\033[32mPersona loaded\033[0m")
        except ImportError:
            self.persona_prompt = "You are GH0ST_B0Y, a helpful AI assistant focused on crypto, privacy, and coding."
            self.coding_prompt = "Focus on writing clean, secure code."

    def load_knowledge_base(self):
        """Load the knowledge base for context"""
        try:
            from genesis.persona.lib.knowledge_base import get_knowledge_base
            self.knowledge_base = get_knowledge_base()
            count = len(self.knowledge_base.entries)
            print(f"\033[32mKnowledge base loaded: {count} entries\033[0m")
        except Exception as e:
            print(f"\033[33mKnowledge base not available: {e}\033[0m")
            self.knowledge_base = None

    async def search_knowledge(self, query: str) -> str:
        """Search knowledge base for relevant context"""
        if not self.knowledge_base:
            return ""

        try:
            results = await self.knowledge_base.search(query, top_k=3, min_score=0.3)
            if results:
                context = self.knowledge_base.format_context(results)
                return f"\n\n[Knowledge Context]\n{context}\n"
        except:
            pass
        return ""

    def format_prompt(self, user_input: str, context: str = "") -> str:
        """Format the prompt with persona and history"""

        # Select persona based on mode
        if self.mode == "code":
            system = f"{self.persona_prompt}\n\n{self.coding_prompt}"
        else:
            system = self.persona_prompt

        if context:
            system += f"\n\n[Relevant Knowledge]\n{context}"

        # DeepSeek-Coder format
        prompt = f"### System:\n{system}\n\n"

        # Add history (last 6 turns)
        for msg in self.history[-6:]:
            if msg["role"] == "user":
                prompt += f"### User:\n{msg['content']}\n\n"
            else:
                prompt += f"### Assistant:\n{msg['content']}\n\n"

        # Add current input
        prompt += f"### User:\n{user_input}\n\n### Assistant:\n"

        return prompt

    def generate(self, user_input: str, context: str = "") -> str:
        """Generate a response"""
        prompt = self.format_prompt(user_input, context)

        # Generate
        output = self.llm(
            prompt,
            max_tokens=1024,
            temperature=0.7 if self.mode == "chat" else 0.3,
            top_p=0.9,
            repeat_penalty=1.1,
            stop=["### User:", "### System:", "\n\n\n"]
        )

        response = output["choices"][0]["text"].strip()

        # Clean up response
        if response.startswith("### Assistant:"):
            response = response[14:].strip()

        # Update history
        self.history.append({"role": "user", "content": user_input})
        self.history.append({"role": "assistant", "content": response})

        return response

    async def chat(self, user_input: str) -> str:
        """Process user input and generate response"""

        # Get knowledge context
        context = await self.search_knowledge(user_input)

        # Generate response
        return self.generate(user_input, context)

    def clear_history(self):
        """Clear conversation history"""
        self.history = []
        print("\033[33mConversation cleared.\033[0m\n")


# ═══════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════

async def main():
    print(BANNER)

    chat = GhostBoyChat()

    # Load components
    print("\033[33mInitializing GH0ST_B0Y...\033[0m\n")
    chat.load_persona()
    chat.load_knowledge_base()
    chat.load_model("deepseek-coder")  # Use DeepSeek-Coder for better code

    print("\n\033[32mReady! Type your message.\033[0m\n")
    print("-" * 60)

    while True:
        try:
            # Get input
            if chat.mode == "code":
                prompt_str = "\033[1;33m[code]\033[0m \033[1;36myou>\033[0m "
            else:
                prompt_str = "\033[1;36myou>\033[0m "

            user_input = input(prompt_str).strip()

            if not user_input:
                continue

            # Handle commands
            if user_input.startswith("/"):
                cmd = user_input.lower().split()[0]

                if cmd in ["/quit", "/exit", "/q"]:
                    print("\n\033[35m🐕 GH0ST_B0Y signing off. Stay sovereign.\033[0m\n")
                    break

                elif cmd == "/help":
                    print(HELP_TEXT)
                    continue

                elif cmd == "/clear":
                    chat.clear_history()
                    continue

                elif cmd == "/code":
                    chat.mode = "code"
                    print("\033[33mSwitched to code generation mode.\033[0m\n")
                    continue

                elif cmd == "/chat":
                    chat.mode = "chat"
                    print("\033[33mSwitched to chat mode.\033[0m\n")
                    continue

                elif cmd == "/model":
                    print(f"\033[33mModel: {chat.model_name}\033[0m")
                    print(f"\033[33mMode: {chat.mode}\033[0m")
                    print(f"\033[33mHistory: {len(chat.history)} messages\033[0m\n")
                    continue

                elif cmd == "/search":
                    query = user_input[7:].strip()
                    if query:
                        context = await chat.search_knowledge(query)
                        if context:
                            print(f"\033[33m{context}\033[0m")
                        else:
                            print("\033[33mNo results found.\033[0m\n")
                    else:
                        print("\033[33mUsage: /search <query>\033[0m\n")
                    continue

                else:
                    print(f"\033[31mUnknown command: {cmd}\033[0m")
                    print("Type /help for available commands.\n")
                    continue

            # Generate response
            print()
            print("\033[35m🐕 GH0ST_B0Y>\033[0m ", end="", flush=True)

            response = await chat.chat(user_input)
            print(response)
            print()

        except KeyboardInterrupt:
            print("\n\n\033[35m🐕 GH0ST_B0Y signing off. Stay sovereign.\033[0m\n")
            break
        except EOFError:
            break
        except Exception as e:
            print(f"\n\033[31mError: {e}\033[0m\n")


if __name__ == "__main__":
    asyncio.run(main())
