"""
System-wide live keystroke injection and macOS clipboard synchronization.
"""

import time
import subprocess
from typing import Optional
from pynput.keyboard import Controller, Key
from .config import InjectionConfig, config

class TextInjector:
    """
    Simulates keyboard input into whichever window/application currently has focus,
    and maintains synchronization with the macOS clipboard.
    """
    def __init__(self, injection_cfg: Optional[InjectionConfig] = None):
        self.cfg = injection_cfg or config.injection
        self.keyboard = Controller()
        self.last_char_typed: Optional[str] = None
        self.session_transcript: list[str] = []

    def type_text(self, text: str, is_new_segment: bool = False):
        """
        Types the given text into the active cursor position.
        Handles spacing and formatting intelligently.
        """
        if not text or not self.cfg.type_keystrokes:
            return

        # Intelligent leading space formatting:
        # If we previously typed characters and this text starts with an alphanumeric
        # and doesn't have a leading space, insert a space.
        if (
            self.cfg.auto_space
            and self.last_char_typed
            and not self.last_char_typed.isspace()
            and not text.startswith(" ")
            and text[0] not in ",.!?;:'\"-)]}"
        ):
            text = " " + text

        # Sentence capitalization at the start of a turn or after sentence-ending punctuation
        if (
            self.cfg.capitalize_sentences
            and (is_new_segment or self.last_char_typed in [None, ".", "!", "?", "\n"])
            and len(text) > 0
        ):
            # Find first alphanumeric char to capitalize
            for i, c in enumerate(text):
                if c.isalpha():
                    text = text[:i] + c.upper() + text[i+1:]
                    break

        # Type using pynput keyboard controller
        for char in text:
            self.keyboard.type(char)
            if self.cfg.typing_delay_sec > 0:
                time.sleep(self.cfg.typing_delay_sec)

        if text:
            self.last_char_typed = text[-1]
            self.session_transcript.append(text)

    def reset_segment(self):
        """Called when a speech turn finishes."""
        self.last_char_typed = " "

    def copy_to_clipboard(self, text: str):
        """
        Copies text to the macOS clipboard using pbcopy or NSPasteboard.
        """
        if not self.cfg.sync_clipboard or not text:
            return

        try:
            # First try native Cocoa NSPasteboard for zero-latency in-memory sync
            from AppKit import NSPasteboard, NSStringPboardType
            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.setString_forType_(text, NSStringPboardType)
        except Exception:
            # Fallback to macOS pbcopy CLI
            try:
                subprocess.run(
                    ["pbcopy"],
                    input=text.encode("utf-8"),
                    check=True,
                    timeout=1.0
                )
            except Exception as e:
                print(f"[TextInjector] Clipboard sync error: {e}")

    def get_full_transcript(self) -> str:
        """Returns the full accumulated transcript from this session."""
        return "".join(self.session_transcript).strip()
