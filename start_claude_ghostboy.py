#!/usr/bin/env python3
"""
Launch Claude terminal session in /home/nuts/Documents/wattx-llm/ at exactly 12:21 AM CST
on January 21, 2026 and give it the initial instructions.
"""
import datetime
import time
import subprocess
import zoneinfo
import textwrap  # ← Added this import

# Target time: Jan 21, 2026 00:21 CST (Central Standard Time = America/Chicago)
TARGET_DT = datetime.datetime(
    2026, 1, 21, 0, 21, 0,
    tzinfo=zoneinfo.ZoneInfo("America/Chicago")
)

# Current time with timezone awareness
now = datetime.datetime.now(zoneinfo.ZoneInfo("America/Chicago"))

if now >= TARGET_DT:
    print("Target time has already passed. Launching immediately.")
    delay_seconds = 0
else:
    delay_seconds = (TARGET_DT - now).total_seconds()
    print(f"Waiting {delay_seconds:.0f} seconds until 12:21 AM CST on Jan 21, 2026...")
    time.sleep(delay_seconds)

# ────────────────────────────────────────────────
# Now launch the terminal with Claude inside the project folder
# ────────────────────────────────────────────────
PROJECT_DIR = "/home/nuts/Documents/wattx-llm"

# Dedented heredoc content (ensures no leading spaces on EOF line)
heredoc_prompt = textwrap.dedent("""\
    First, carefully study and fully digest this research paper:
    https://arxiv.org/pdf/2601.12837

    Take your time to understand the core ideas, especially anything related to lightweight oracles, bandwidth-conscious inference, local resource-constrained LLM execution, or anything that could relate to a "Lightweight Core" or "Oracle VM" component.

    Once you have internalized the paper, do the following:

    1. Read **all** Python files, configuration files, markdowns, text files, and any other relevant source files in this directory and in **all subfolders** of /home/nuts/Documents/wattx-llm/

    2. Build a complete mental model of the current GH0ST_B0Y implementation.

    3. Begin redesigning / re-implementing GH0ST_B0Y so that the chat interface visually resembles an **original Nintendo Game Boy** (DMG-01 style):
       - Classic greenish-gray background
       - Darker green pixel font for text
       - Thick bezel with correct proportions
       - D-pad on left, A/B buttons on right
       - SELECT + START buttons below the screen
       - The **Mode** indicator / current mode name should appear **inside the display window** (not outside)
       - Keep all existing functionality (Oracle integration, idle rewards, local hardware usage, English-only mode, etc.)

    4. The final GUI should appear **after** the GH0ST_B0Y loading / boot animation when the user flips the virtual power switch in the GH0ST_B0Y.Desktop launcher.

    5. Suggest concrete next steps: which files to modify/create first, what UI library or rendering approach to use (pygame? custom tkinter canvas? curses with pixel font? something else?), color palette, button layout coordinates, etc.

    Start working now. Show your reasoning step-by-step.
""")

initial_commands = [
    f"cd {PROJECT_DIR}",
    f"claude << 'EOF'\n{heredoc_prompt}EOF"   # No newline after last EOF — bash doesn't need it
]

# Join commands with && so they run sequentially in one shell
command_chain = " && ".join(initial_commands)

# Launch with xfce4-terminal (confirmed working on your system)
terminal_cmd = [
    "xfce4-terminal",
    "--working-directory", PROJECT_DIR,
    "-e", f"bash -c '{command_chain}; exec bash'"
]

# Launch it!
try:
    subprocess.Popen(terminal_cmd)
    print("Terminal launched with Claude instructions.")
except FileNotFoundError as e:
    print("Error: Could not find the terminal emulator.")
    print("Tried:", terminal_cmd[0])
    print("Please edit the script to use a terminal you have installed.")
    exit(1)
except Exception as e:
    print("Launch failed:", e)
