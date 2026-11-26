"""
System-wide global hotkey and Enter key listener.
Triggers dictation on shortcut, and stops on shortcut or Enter key.
"""

from typing import Callable, Optional
import ApplicationServices

# Pre-warm HIServices attribute to prevent PyObjC multithreading race condition (KeyError: AXIsProcessTrusted)
try:
    import HIServices
    _ = getattr(HIServices, "AXIsProcessTrusted", None)
except Exception:
    pass

from pynput import keyboard
from .config import HotkeyConfig, config

class HotkeyManager:
    """
    Listens for global shortcuts across macOS to activate/deactivate dictation.
    Also listens for the Enter key while dictation is actively listening to stop.
    """
    def __init__(
        self,
        on_toggle: Callable[[], None],
        on_enter: Optional[Callable[[], None]] = None,
        hotkey_cfg: Optional[HotkeyConfig] = None
    ):
        self.cfg = hotkey_cfg or config.hotkey
        self.on_toggle_callback = on_toggle
        self.on_enter_callback = on_enter
        
        self.hotkey_listener: Optional[keyboard.GlobalHotKeys] = None
        self.key_listener: Optional[keyboard.Listener] = None
        self.is_active = False
        self._is_running = False

    def is_accessibility_granted(self, prompt_user: bool = True) -> bool:
        """Checks if macOS Accessibility permission is granted."""
        try:
            if prompt_user:
                return ApplicationServices.AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
            return ApplicationServices.AXIsProcessTrusted()
        except Exception:
            return False

    def _normalize_hotkey(self, hotkey_str: str) -> str:
        """Converts raw shortcut strings like '<alt>+space' to '<alt>+<space>'."""
        parts = hotkey_str.split("+")
        normalized_parts = []
        for part in parts:
            part = part.strip()
            if part.lower() in ["space", "cmd", "alt", "ctrl", "shift", "tab", "enter", "esc"]:
                normalized_parts.append(f"<{part.lower()}>")
            else:
                normalized_parts.append(part)
        return "+".join(normalized_parts)

    def set_active(self, active: bool):
        """Updates the active recording state."""
        self.is_active = active

    def _on_key_press(self, key):
        """Listens for the Enter key when dictation is active."""
        if not self.is_active:
            return

        if key == keyboard.Key.enter:
            if self.on_enter_callback:
                self.on_enter_callback()

    def start(self):
        """Starts listening for global shortcuts and Enter key."""
        if self._is_running:
            return

        # Check macOS Accessibility permission
        trusted = self.is_accessibility_granted(prompt_user=True)
        if not trusted:
            print("\n⚠️  [Accessibility Notice]: macOS requires Accessibility permission for background shortcuts.")
            print("👉 Please ensure your Terminal (e.g. Terminal, iTerm, or Cursor) is toggled ON under:")
            print("   System Settings -> Privacy & Security -> Accessibility\n")

        class MacGlobalHotKeys(keyboard.GlobalHotKeys):
            def canonical(self, key):
                # Fix macOS Option+Space emitting \xa0 (non-breaking space) with vk=49
                if isinstance(key, keyboard.KeyCode):
                    if key.vk == 49 or key.char in (' ', '\xa0'):
                        return keyboard.KeyCode.from_vk(49)
                    if key.char is not None:
                        return keyboard.KeyCode.from_char(key.char.lower())
                elif isinstance(key, keyboard.Key) and key == keyboard.Key.space:
                    return keyboard.KeyCode.from_vk(49)
                return super().canonical(key)

        def _handle_hotkey(sc_name):
            print(f"\n⚡ Shortcut [{sc_name}] triggered!")
            if self.on_toggle_callback:
                self.on_toggle_callback()

        shortcuts = [
            self._normalize_hotkey(self.cfg.toggle_hotkey),
            self._normalize_hotkey(self.cfg.alternative_hotkey),
        ]
        
        valid_map = {}
        for sc in shortcuts:
            try:
                keyboard.HotKey.parse(sc)
                valid_map[sc] = (lambda name=sc: _handle_hotkey(name))
            except Exception as e:
                print(f"[Hotkey] Warning: Could not parse '{sc}': {e}")

        try:
            self.hotkey_listener = MacGlobalHotKeys(valid_map)
            self.hotkey_listener.start()

            # Global listener for Enter key to stop recording
            self.key_listener = keyboard.Listener(on_press=self._on_key_press)
            self.key_listener.start()

            self._is_running = True
            registered = "', '".join(valid_map.keys())
            print(f"[Hotkey] Listening for shortcuts: '{registered}'")
            print("[Hotkey] Pressing Enter while listening will also stop dictation.")
        except Exception as e:
            print(f"\n⚠️  [Hotkey Error]: Unable to register global shortcut: {e}")

    def stop(self):
        """Stops the hotkey listeners."""
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        if self.key_listener is not None:
            self.key_listener.stop()
            self.key_listener = None
        self._is_running = False
