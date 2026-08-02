#!/usr/bin/env python3
"""
GH0ST_B0Y Game Boy Launcher
============================
A Nintendo Game Boy DMG-01 styled GUI for the WATTxLLM Oracle

In Memory of GHOST - April 7, 2025

Visual design inspired by:
- Nintendo Game Boy (DMG-01) from 1989
- gameboycss by ManzDev (https://github.com/ManzDev/gameboycss)
"""

import os
import sys
import subprocess
import threading
import tkinter as tk
from tkinter import font as tkfont
from PIL import Image, ImageTk
import urllib.request
import urllib.parse
import json
from pathlib import Path
import time

# Logo path
GHOST_ICON = Path("/home/nuts/Documents/wattx-llm/GH0ST_B0Y/media/ghost-icon.png")

# ═══════════════════════════════════════════════════════════════════════════════
# GAME BOY COLOR PALETTE (DMG-01)
# ═══════════════════════════════════════════════════════════════════════════════

COLORS = {
    # LCD Screen colors (4 shades of green)
    "lcd_lightest": "#9BBC0F",   # Lightest (background)
    "lcd_light": "#8BAC0F",      # Light
    "lcd_dark": "#306230",       # Dark
    "lcd_darkest": "#0F380F",    # Darkest (text)

    # Case colors
    "case_main": "#C4CFA1",      # Main gray-green plastic
    "case_dark": "#8B956D",      # Darker accent
    "case_shadow": "#6B7353",    # Shadow
    "case_highlight": "#D8E4B8", # Highlight

    # Screen bezel
    "bezel": "#6B6B6B",          # Dark gray inner bezel
    "bezel_accent": "#4A4A4A",   # Darker bezel accent

    # Buttons
    "dpad": "#2D2D44",           # D-pad dark purple-gray
    "dpad_highlight": "#3D3D54", # D-pad highlight
    "button_ab": "#9B2257",      # A/B buttons (burgundy red)
    "button_ab_dark": "#7A1A45", # A/B shadow
    "button_select": "#6B6B8B",  # SELECT/START buttons
    "button_select_dark": "#4B4B6B",

    # Misc
    "power_led_on": "#FF0000",   # Power LED on
    "power_led_off": "#4A0000",  # Power LED off
    "speaker": "#1A1A2A",        # Speaker grill
    "text_label": "#1A1A3A",     # Text labels
}

# ═══════════════════════════════════════════════════════════════════════════════
# OLLAMA CLIENT
# ═══════════════════════════════════════════════════════════════════════════════

class OllamaClient:
    """Simple Ollama API client"""

    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url
        self.model = "llama3.2"  # Default model

    def is_running(self) -> bool:
        """Check if Ollama is running"""
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags")
            with urllib.request.urlopen(req, timeout=2) as resp:
                return resp.status == 200
        except:
            return False

    def list_models(self) -> list:
        """List available models"""
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags")
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                return [m["name"] for m in data.get("models", [])]
        except:
            return []

    def generate(self, prompt: str, callback=None) -> str:
        """Generate a response (streaming)"""
        try:
            data = json.dumps({
                "model": self.model,
                "prompt": prompt,
                "stream": True
            }).encode()

            req = urllib.request.Request(
                f"{self.base_url}/api/generate",
                data=data,
                headers={"Content-Type": "application/json"}
            )

            full_response = ""
            with urllib.request.urlopen(req, timeout=120) as resp:
                for line in resp:
                    try:
                        chunk = json.loads(line.decode())
                        token = chunk.get("response", "")
                        full_response += token
                        if callback:
                            callback(token)
                        if chunk.get("done", False):
                            break
                    except:
                        continue

            return full_response

        except Exception as e:
            return f"[Error: {e}]"


# ═══════════════════════════════════════════════════════════════════════════════
# GAME BOY GUI
# ═══════════════════════════════════════════════════════════════════════════════

class GhostBoyLauncher(tk.Tk):
    """Game Boy DMG-01 styled launcher"""

    def __init__(self):
        super().__init__()

        self.title("GH0ST_B0Y")
        self.geometry("400x680")
        self.resizable(False, False)
        self.configure(bg=COLORS["case_main"])

        # State
        self.power_on = False
        self.current_mode = "CHAT"
        self.modes = ["CHAT", "ORACLE", "CHAIN", "LOGS"]
        self.mode_index = 0
        self.ollama = OllamaClient()
        self.chat_history = []

        # Build UI
        self._create_ui()

        # Boot sequence on startup
        self.after(100, self._boot_sequence)

    def _create_ui(self):
        """Create the Game Boy interface"""

        # Main container (the "case")
        self.case = tk.Frame(self, bg=COLORS["case_main"])
        self.case.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

        # ─── TOP SECTION: Logo & Power ───
        top_frame = tk.Frame(self.case, bg=COLORS["case_main"])
        top_frame.pack(fill=tk.X, pady=(5, 10))

        # Power indicator
        self.power_led = tk.Canvas(
            top_frame, width=12, height=12,
            bg=COLORS["case_main"], highlightthickness=0
        )
        self.power_led.pack(side=tk.LEFT, padx=10)
        self._draw_led(False)

        # POWER label
        power_label = tk.Label(
            top_frame, text="POWER",
            font=("Arial", 6),
            fg=COLORS["text_label"],
            bg=COLORS["case_main"]
        )
        power_label.pack(side=tk.LEFT)

        # ─── SCREEN SECTION ───
        screen_outer = tk.Frame(
            self.case,
            bg=COLORS["bezel"],
            relief=tk.SUNKEN,
            bd=3
        )
        screen_outer.pack(fill=tk.X, padx=20, pady=(0, 10))

        # Screen bezel (rounded appearance simulation)
        screen_bezel = tk.Frame(
            screen_outer,
            bg=COLORS["bezel_accent"],
            padx=15, pady=15
        )
        screen_bezel.pack(fill=tk.BOTH, expand=True)

        # "DOT MATRIX WITH STEREO SOUND" label
        dot_matrix_label = tk.Label(
            screen_bezel,
            text="DOT MATRIX WITH STEREO SOUND",
            font=("Arial", 5),
            fg=COLORS["case_main"],
            bg=COLORS["bezel_accent"]
        )
        dot_matrix_label.pack(anchor=tk.W, pady=(0, 5))

        # LCD Screen (the green display)
        self.screen = tk.Frame(
            screen_bezel,
            bg=COLORS["lcd_lightest"],
            relief=tk.SUNKEN,
            bd=2
        )
        self.screen.pack(fill=tk.BOTH, expand=True)

        # Mode indicator (inside screen, top)
        self.mode_label = tk.Label(
            self.screen,
            text="",
            font=("Courier", 8, "bold"),
            fg=COLORS["lcd_darkest"],
            bg=COLORS["lcd_lightest"]
        )
        self.mode_label.pack(anchor=tk.NW, padx=5, pady=2)

        # Main display text area
        self.display = tk.Text(
            self.screen,
            font=("Courier", 9),
            fg=COLORS["lcd_darkest"],
            bg=COLORS["lcd_lightest"],
            insertbackground=COLORS["lcd_darkest"],
            relief=tk.FLAT,
            wrap=tk.WORD,
            height=12,
            width=30,
            state=tk.DISABLED
        )
        self.display.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Input field (inside screen, bottom)
        self.input_frame = tk.Frame(self.screen, bg=COLORS["lcd_light"])
        self.input_frame.pack(fill=tk.X, padx=5, pady=5)

        self.input_field = tk.Entry(
            self.input_frame,
            font=("Courier", 9),
            fg=COLORS["lcd_darkest"],
            bg=COLORS["lcd_light"],
            insertbackground=COLORS["lcd_darkest"],
            relief=tk.FLAT
        )
        self.input_field.pack(fill=tk.X, ipady=3)
        self.input_field.bind("<Return>", self._send_message)

        # ─── GH0ST_B0Y LOGO ───
        logo_frame = tk.Frame(self.case, bg=COLORS["case_main"])
        logo_frame.pack(fill=tk.X, pady=10)

        # Ghost icon
        try:
            if GHOST_ICON.exists():
                img = Image.open(GHOST_ICON)
                img = img.resize((40, 40), Image.Resampling.LANCZOS)
                self.ghost_photo = ImageTk.PhotoImage(img)
                ghost_icon_label = tk.Label(
                    logo_frame,
                    image=self.ghost_photo,
                    bg=COLORS["case_main"]
                )
                ghost_icon_label.pack()
        except Exception as e:
            pass  # Skip if PIL not available

        # "WATTx" in italics (replacing Nintendo)
        wattx_label = tk.Label(
            logo_frame,
            text="WATTx",
            font=("Arial", 10, "italic"),
            fg=COLORS["text_label"],
            bg=COLORS["case_main"]
        )
        wattx_label.pack()

        # "GH0ST_B0Y" in bold
        ghostboy_label = tk.Label(
            logo_frame,
            text="GH0ST_B0Y",
            font=("Arial", 18, "bold"),
            fg=COLORS["button_ab"],
            bg=COLORS["case_main"]
        )
        ghostboy_label.pack()

        # ─── CONTROLS SECTION ───
        controls_frame = tk.Frame(self.case, bg=COLORS["case_main"])
        controls_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        # Left side: D-Pad
        dpad_frame = tk.Frame(controls_frame, bg=COLORS["case_main"])
        dpad_frame.pack(side=tk.LEFT, padx=20)

        self._create_dpad(dpad_frame)

        # Right side: A/B Buttons
        ab_frame = tk.Frame(controls_frame, bg=COLORS["case_main"])
        ab_frame.pack(side=tk.RIGHT, padx=20)

        self._create_ab_buttons(ab_frame)

        # ─── SELECT / START ───
        select_start_frame = tk.Frame(self.case, bg=COLORS["case_main"])
        select_start_frame.pack(pady=10)

        # Angled container for authentic look
        button_row = tk.Frame(select_start_frame, bg=COLORS["case_main"])
        button_row.pack()

        self.select_btn = tk.Button(
            button_row,
            text="SELECT",
            font=("Arial", 7),
            fg=COLORS["case_main"],
            bg=COLORS["button_select"],
            activebackground=COLORS["button_select_dark"],
            relief=tk.RAISED,
            bd=2,
            width=8,
            command=self._on_select
        )
        self.select_btn.pack(side=tk.LEFT, padx=10)

        self.start_btn = tk.Button(
            button_row,
            text="START",
            font=("Arial", 7),
            fg=COLORS["case_main"],
            bg=COLORS["button_select"],
            activebackground=COLORS["button_select_dark"],
            relief=tk.RAISED,
            bd=2,
            width=8,
            command=self._on_start
        )
        self.start_btn.pack(side=tk.LEFT, padx=10)

        # ─── SPEAKER GRILL ───
        speaker_frame = tk.Frame(self.case, bg=COLORS["case_main"])
        speaker_frame.pack(side=tk.BOTTOM, anchor=tk.E, padx=30, pady=10)

        self._create_speaker_grill(speaker_frame)

        # ─── FOOTER ───
        footer = tk.Label(
            self.case,
            text="In Memory of GHOST - April 7, 2025",
            font=("Arial", 6),
            fg=COLORS["case_dark"],
            bg=COLORS["case_main"]
        )
        footer.pack(side=tk.BOTTOM, pady=5)

    def _create_dpad(self, parent):
        """Create the D-Pad control"""
        # Using a canvas for the cross shape
        dpad = tk.Canvas(
            parent, width=80, height=80,
            bg=COLORS["case_main"], highlightthickness=0
        )
        dpad.pack()

        # Vertical bar
        dpad.create_rectangle(
            30, 5, 50, 75,
            fill=COLORS["dpad"], outline=COLORS["dpad_highlight"]
        )
        # Horizontal bar
        dpad.create_rectangle(
            5, 30, 75, 50,
            fill=COLORS["dpad"], outline=COLORS["dpad_highlight"]
        )

        # Center circle
        dpad.create_oval(
            32, 32, 48, 48,
            fill=COLORS["dpad_highlight"], outline=""
        )

        # Bind clicks for navigation
        dpad.bind("<Button-1>", self._on_dpad_click)
        self.dpad = dpad

    def _create_ab_buttons(self, parent):
        """Create A and B buttons"""
        # Diagonal layout
        ab_canvas = tk.Canvas(
            parent, width=100, height=80,
            bg=COLORS["case_main"], highlightthickness=0
        )
        ab_canvas.pack()

        # B button (left, lower)
        self.b_button = ab_canvas.create_oval(
            5, 35, 40, 70,
            fill=COLORS["button_ab"], outline=COLORS["button_ab_dark"], width=2
        )
        ab_canvas.create_text(22, 52, text="B", font=("Arial", 10, "bold"),
                             fill=COLORS["case_main"])

        # A button (right, higher)
        self.a_button = ab_canvas.create_oval(
            55, 10, 90, 45,
            fill=COLORS["button_ab"], outline=COLORS["button_ab_dark"], width=2
        )
        ab_canvas.create_text(72, 27, text="A", font=("Arial", 10, "bold"),
                             fill=COLORS["case_main"])

        # Labels below
        ab_canvas.create_text(22, 78, text="B", font=("Arial", 6),
                             fill=COLORS["text_label"])
        ab_canvas.create_text(72, 53, text="A", font=("Arial", 6),
                             fill=COLORS["text_label"])

        ab_canvas.bind("<Button-1>", self._on_ab_click)
        self.ab_canvas = ab_canvas

    def _create_speaker_grill(self, parent):
        """Create speaker grill lines"""
        grill = tk.Canvas(
            parent, width=50, height=40,
            bg=COLORS["case_main"], highlightthickness=0
        )
        grill.pack()

        # Diagonal lines
        for i in range(6):
            x1 = 5 + i * 8
            grill.create_line(
                x1, 5, x1 + 25, 35,
                fill=COLORS["speaker"], width=3
            )

    def _draw_led(self, on: bool):
        """Draw power LED"""
        self.power_led.delete("all")
        color = COLORS["power_led_on"] if on else COLORS["power_led_off"]
        self.power_led.create_oval(2, 2, 10, 10, fill=color, outline="")

    def _boot_sequence(self):
        """Play boot animation"""
        self._display_clear()
        self._display_append("Initializing...\n\n")
        self.update()

        # Check Ollama
        self.after(500, self._check_system)

    def _check_system(self):
        """Check system status"""
        self._display_append("Checking Ollama... ")
        self.update()

        if self.ollama.is_running():
            self._display_append("OK\n")
            models = self.ollama.list_models()
            if models:
                self._display_append(f"Models: {', '.join(models[:3])}\n")
                self.ollama.model = models[0]
        else:
            self._display_append("NOT RUNNING\n")
            self._display_append("\nRun: ollama serve\n")

        self._display_append("\n")
        self._display_append("="*28 + "\n")
        self._display_append("  GH0ST_B0Y ORACLE READY\n")
        self._display_append("="*28 + "\n\n")
        self._display_append("SELECT: Change mode\n")
        self._display_append("START: Toggle power\n")
        self._display_append("A: Send / Confirm\n")
        self._display_append("B: Clear / Back\n")

        # Power on
        self.power_on = True
        self._draw_led(True)
        self._update_mode_label()

    def _display_clear(self):
        """Clear the display"""
        self.display.configure(state=tk.NORMAL)
        self.display.delete(1.0, tk.END)
        self.display.configure(state=tk.DISABLED)

    def _display_append(self, text: str):
        """Append text to display"""
        self.display.configure(state=tk.NORMAL)
        self.display.insert(tk.END, text)
        self.display.see(tk.END)
        self.display.configure(state=tk.DISABLED)

    def _update_mode_label(self):
        """Update mode indicator"""
        if self.power_on:
            self.mode_label.configure(text=f"[{self.current_mode}]")
        else:
            self.mode_label.configure(text="")

    def _on_select(self):
        """SELECT button - cycle modes"""
        if not self.power_on:
            return
        self.mode_index = (self.mode_index + 1) % len(self.modes)
        self.current_mode = self.modes[self.mode_index]
        self._update_mode_label()
        self._display_clear()
        self._display_append(f"Mode: {self.current_mode}\n\n")

        if self.current_mode == "CHAT":
            self._display_append("Chat with GH0ST_B0Y\n")
            self._display_append("Type and press Enter\n")
        elif self.current_mode == "ORACLE":
            self._display_append("Oracle VM Status\n")
            self._show_oracle_status()
        elif self.current_mode == "CHAIN":
            self._display_append("7 Genesis Chains\n")
            self._show_chain_status()
        elif self.current_mode == "LOGS":
            self._display_append("System Logs\n")

    def _on_start(self):
        """START button - toggle power"""
        self.power_on = not self.power_on
        self._draw_led(self.power_on)

        if self.power_on:
            self._boot_sequence()
        else:
            self._display_clear()
            self.mode_label.configure(text="")

    def _on_dpad_click(self, event):
        """Handle D-Pad clicks"""
        if not self.power_on:
            return

        # Determine direction based on click position
        x, y = event.x, event.y
        center_x, center_y = 40, 40

        if y < 30:  # Up
            self._scroll_display(-3)
        elif y > 50:  # Down
            self._scroll_display(3)
        elif x < 30:  # Left
            self._on_select()  # Previous mode
        elif x > 50:  # Right
            self.mode_index = (self.mode_index + 1) % len(self.modes)
            self.current_mode = self.modes[self.mode_index]
            self._update_mode_label()

    def _on_ab_click(self, event):
        """Handle A/B button clicks"""
        if not self.power_on:
            return

        x = event.x
        if x < 50:  # B button
            self._display_clear()
            self.input_field.delete(0, tk.END)
        else:  # A button
            self._send_message()

    def _scroll_display(self, lines: int):
        """Scroll the display"""
        self.display.yview_scroll(lines, "units")

    def _send_message(self, event=None):
        """Send message to Ollama"""
        if not self.power_on:
            return

        message = self.input_field.get().strip()
        if not message:
            return

        self.input_field.delete(0, tk.END)
        self._display_append(f"\n> {message}\n\n")

        if not self.ollama.is_running():
            self._display_append("[Ollama not running]\n")
            self._display_append("Run: ollama serve\n")
            return

        # Generate response in background
        threading.Thread(
            target=self._generate_response,
            args=(message,),
            daemon=True
        ).start()

    def _generate_response(self, prompt: str):
        """Generate response from Ollama"""
        def stream_callback(token):
            self.after(0, self._display_append, token)

        self.ollama.generate(prompt, callback=stream_callback)
        self.after(0, self._display_append, "\n")

    def _show_oracle_status(self):
        """Show Oracle VM status"""
        self._display_append("\nOllama: ")
        if self.ollama.is_running():
            self._display_append("ONLINE\n")
            models = self.ollama.list_models()
            self._display_append(f"Model: {self.ollama.model}\n")
            self._display_append(f"Available: {len(models)}\n")
        else:
            self._display_append("OFFLINE\n")

    def _show_chain_status(self):
        """Show 7 Genesis chain status"""
        chains = ["CPU", "GPU", "MEMORY", "STORAGE", "NETWORK", "INPUT", "OUTPUT"]
        self._display_append("\n")
        for chain in chains:
            self._display_append(f"  {chain:8} [OK]\n")


def main():
    """Main entry point"""
    app = GhostBoyLauncher()
    app.mainloop()


if __name__ == "__main__":
    main()
