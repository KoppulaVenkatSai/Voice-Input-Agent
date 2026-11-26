"""
Floating macOS Cocoa HUD status pill manager and tactile audio cues.
Spawns and communicates with the floating pill UI subprocess.
"""

import os
import sys
import subprocess
import threading
from typing import Optional, Callable
from .config import UIConfig, config

class AudioCues:
    """Plays subtle macOS system sound effects for tactile auditory feedback."""
    def __init__(self, ui_cfg: Optional[UIConfig] = None):
        self.cfg = ui_cfg or config.ui

    def play_start(self):
        """Silent: audio chimes disabled."""
        if getattr(self.cfg, 'enable_sounds', False) and os.path.exists(getattr(self.cfg, 'sound_start', '')):
            subprocess.Popen(
                ["afplay", self.cfg.sound_start],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

    def play_stop(self):
        """Silent: audio chimes disabled."""
        if getattr(self.cfg, 'enable_sounds', False) and os.path.exists(getattr(self.cfg, 'sound_stop', '')):
            subprocess.Popen(
                ["afplay", self.cfg.sound_stop],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )


class StatusOverlay:
    """
    Manages the floating HUD pill with a clickable Stop button.
    Window is hidden by default and only shows during active recording.
    """
    def __init__(
        self,
        on_toggle: Optional[Callable[[], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
        ui_cfg: Optional[UIConfig] = None
    ):
        self.cfg = ui_cfg or config.ui
        self.cues = AudioCues(self.cfg)
        self.on_toggle = on_toggle
        self.on_quit = on_quit
        self.proc: Optional[subprocess.Popen] = None
        self._is_running = False

    def start(self, start_visible: bool = False):
        """Spawns the floating pill UI process."""
        if not self.cfg.enable_overlay or self.proc is not None:
            return

        try:
            pill_script = os.path.join(os.path.dirname(__file__), "floating_pill.py")
            python_bin = sys.executable or "/opt/homebrew/bin/python3.12"
            
            env = os.environ.copy()
            workspace_dir = os.path.dirname(os.path.dirname(__file__))
            env["PYTHONPATH"] = workspace_dir + ":" + env.get("PYTHONPATH", "")

            args = [python_bin, pill_script]
            if start_visible:
                args.append("--visible")

            self.proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=None,
                text=True,
                env=env
            )
            self._is_running = True

            threading.Thread(target=self._reader_loop, daemon=True).start()
        except Exception as e:
            print(f"[OverlayUI] Notice: Could not launch floating pill UI: {e}")
            self.cfg.enable_overlay = False

    def _reader_loop(self):
        """Listens for user interaction from the floating pill process."""
        if not self.proc or not self.proc.stdout:
            return

        for line in self.proc.stdout:
            cmd = line.strip()
            if cmd == "READY":
                continue
            elif cmd in ["STOP", "TOGGLE", "START"]:
                if self.on_toggle:
                    self.on_toggle()
            elif cmd == "QUIT":
                if self.on_quit:
                    self.on_quit()
                break

    def _send_cmd(self, command: str):
        """Sends a command to the floating pill."""
        if self.proc and self.proc.stdin and self._is_running:
            try:
                self.proc.stdin.write(command + "\n")
                self.proc.stdin.flush()
            except Exception:
                pass

    def show_listening(self):
        """Displays the floating pill on screen and plays activation chime."""
        self.cues.play_start()
        self._send_cmd("SHOW")

    def show_idle(self):
        """Displays idle state on the pill."""
        self._send_cmd("SHOW_IDLE")

    def show_copied(self, text: str):
        """Shows copied notification on the pill and plays stop chime."""
        self.cues.play_stop()
        clean = text.replace("\n", " ").strip()
        display = clean if len(clean) <= 45 else clean[:42] + "..."
        self._send_cmd(f"COPIED:{display}")

    def hide(self):
        """Hides the floating pill from the screen and plays completion chime."""
        self.cues.play_stop()
        self._send_cmd("HIDE")

    def update_preview(self, text: str):
        """Updates the live preview text in real time."""
        clean = text.replace("\n", " ").strip()
        self._send_cmd(f"PREVIEW:{clean}")

    def stop(self):
        """Terminates the floating pill process."""
        self._is_running = False
        if self.proc:
            try:
                self._send_cmd("QUIT")
                self.proc.terminate()
                self.proc.wait(timeout=1.0)
            except Exception:
                pass
            self.proc = None
