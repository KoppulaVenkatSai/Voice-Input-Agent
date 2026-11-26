"""
Main orchestrator for macOS System-Wide Streaming Voice Dictation.
Controls lifecycle: hidden on launch -> appears on shortcut -> stops on button/Enter -> hides.
"""

import sys
import time
import argparse
import threading
import numpy as np
from .config import config
from .audio_capture import AudioCapture
from .stt_engine import StreamingSTTEngine
from .text_injector import TextInjector
from .overlay_ui import StatusOverlay
from .hotkey_manager import HotkeyManager

class DictationApp:
    def __init__(self):
        self.is_active = False
        self.is_running = True
        self.preview_thread = None

        print("=" * 65)
        print(" 🎙️  macOS SYSTEM-WIDE VOICE DICTATION (Wispr Flow style)")
        print("=" * 65)

        # 1. Initialize Subsystems
        self.injector = TextInjector()
        self.overlay = StatusOverlay(
            on_toggle=self.toggle_dictation,
            on_quit=self.stop_app
        )
        self.stt = StreamingSTTEngine()
        self.audio = AudioCapture()

        # 2. Setup Hotkey & Key Listeners
        self.hotkeys = HotkeyManager(
            on_toggle=self.toggle_dictation,
            on_enter=self.handle_enter_key
        )

    def toggle_dictation(self):
        """Toggles between starting and stopping dictation via hotkey or UI button."""
        if not self.is_active:
            self.start_dictation()
        else:
            self.stop_dictation()

    def handle_enter_key(self):
        """Called when Enter is pressed while dictation is actively listening."""
        if self.is_active:
            self.stop_dictation()

    def start_dictation(self):
        """Starts recording audio and displays the floating control pill."""
        if self.is_active:
            return

        self.is_active = True
        self.hotkeys.set_active(True)
        self.audio.start_recording()
        self.overlay.show_listening()

        print("\n🎙️  [Listening...] Speak now. Click [Stop], press Enter, or press shortcut to finish.")

        # Start live preview updater thread
        self.preview_thread = threading.Thread(target=self._preview_loop, daemon=True)
        self.preview_thread.start()

    def _preview_loop(self):
        """Periodically checks current audio and streams live text to the pop-up window."""
        while self.is_active:
            time.sleep(0.3)
            if not self.is_active:
                break
            snapshot = self.audio.get_current_snapshot()
            if len(snapshot) >= int(16000 * 0.5):
                preview = self.stt.generate_preview(snapshot)
                if preview and self.is_active:
                    self.overlay.update_preview(preview)

    def stop_dictation(self):
        """Stops recording, finalizes text, copies to clipboard, and dismisses the pop-up."""
        if not self.is_active:
            return

        self.is_active = False
        self.hotkeys.set_active(False)

        # 1. Grab recorded audio
        audio_data = self.audio.stop_recording()

        # 2. Transcribe complete utterance with full sentence context
        if len(audio_data) >= int(16000 * 0.25):
            print("⏳ Finalizing transcription...")
            final_text = self.stt.transcribe_full(audio_data)

            if final_text:
                print(f"📋 [Copied to Clipboard]: \"{final_text}\"")
                # Copy to macOS clipboard (ready for Cmd+V)
                self.injector.copy_to_clipboard(final_text)
                # Show quick copied confirmation on the floating window
                self.overlay.show_copied(final_text)
                
                # Dismiss pop-up after 0.8s
                def _dismiss():
                    self.overlay.hide()
                threading.Timer(0.8, _dismiss).start()
            else:
                print("⚠️  (No clear speech detected)")
                self._dismiss_immediately()
        else:
            print("⚠️  (Audio too brief, ignored)")
            self._dismiss_immediately()

        print("💤 Ready! Paste with Cmd+V anywhere you want.\n")

    def _dismiss_immediately(self):
        self.overlay.hide()

    def start(self):
        """Starts all background daemon services."""
        self.audio.start_stream()
        self.hotkeys.start()

        # Check accessibility status
        is_trusted = self.hotkeys.is_accessibility_granted(prompt_user=False)
        
        # Floating pill is hidden by default; it only appears when shortcut is pressed
        self.overlay.start(start_visible=False)

        print("\n⚡ Dictation daemon is active in the background!")
        if not is_trusted:
            print("👉 Accessibility permission is needed for shortcuts (System Settings -> Privacy & Security -> Accessibility).")
            print("👉 A floating [ 🎙️ Start ] button has been placed on your screen so you can dictate right now!")
        else:
            print(f"👉 Press '{config.hotkey.toggle_hotkey}' or '{config.hotkey.alternative_hotkey}' to bring up dictation.")
            print("👉 The floating UI will appear while you speak.")
        print("👉 Press Enter or click [ ⏹️ Stop ] to inject text and hide.")
        print("👉 Press Ctrl+C in this terminal to exit.\n")
        print("-" * 65)

        try:
            while self.is_running:
                time.sleep(0.5)
        except KeyboardInterrupt:
            self.stop_app()

    def stop_app(self):
        """Gracefully shuts down all background processes."""
        print("\nStopping dictation app...")
        self.is_running = False
        self.is_active = False
        self.overlay.stop()
        self.hotkeys.stop()
        self.audio.stop_stream()
        print("Goodbye!")
        sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="macOS System-Wide Real-Time Streaming Dictation")
    parser.add_argument("--model", type=str, default="small.en", choices=["tiny.en", "base.en", "small.en", "medium.en"],
                        help="Whisper model size (default: small.en)")
    parser.add_argument("--no-overlay", action="store_true", help="Disable Cocoa floating HUD pill")
    parser.add_argument("--no-sound", action="store_true", help="Disable audio feedback chimes")
    
    args = parser.parse_args()

    config.model.model_size = args.model
    if args.no_overlay:
        config.ui.enable_overlay = False
    if args.no_sound:
        config.ui.enable_sounds = False

    app = DictationApp()
    app.start()

if __name__ == "__main__":
    main()
