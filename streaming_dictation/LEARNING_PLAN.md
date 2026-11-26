# Streaming Dictation: From-Scratch Learning Plan

A clear, concise engineering roadmap to building a system-wide macOS streaming dictation tool (Wispr Flow style) without using AI generation tools.

---

## 1. System Architecture

The application operates as a background macOS daemon connecting 5 core subsystems:

```
[ Global Hotkey Listener ] (pynput + macOS Accessibility API)
             │
             ├── Triggers start/stop dictation
             ▼
[ Audio Capture Stream ] ── (sounddevice background thread + thread-safe buffer)
             │
             ├── Every ~350ms: snapshots audio
             ▼
[ Streaming STT Engine ] ── (faster-whisper preview & final sentence transcribe)
             │
             ├── Sends live preview text
             ▼
[ Native Floating HUD ] ─── (PyObjC Cocoa NSPanel floating above all apps)
             │
             └── On speech completion
             ▼
[ Text Injector & Clipboard ] (pynput synthetic keystrokes + NSPasteboard sync)
```

---

## 2. Core Dependencies & macOS Permissions

```bash
pip install sounddevice numpy faster-whisper pynput pyobjc-framework-Cocoa
```

### Required macOS Permissions:
1. **Microphone**: Needed for `sounddevice` to capture input.
2. **Accessibility**: (`System Settings -> Privacy & Security -> Accessibility`). Required for `pynput` to detect global shortcuts outside the active terminal and simulate keystrokes at the cursor.

---

## 3. Step-by-Step Implementation Modules

### Module 1: Global Shortcut Listener (`hotkey_manager.py`)
* Uses `pynput.keyboard.GlobalHotKeys` to register system-wide shortcuts (e.g., `Cmd + Shift + D` or `Option + Space`).
* Uses `ApplicationServices.AXIsProcessTrusted()` to verify macOS Accessibility permissions.
* Also listens for the `Enter` key while recording to quickly finish dictation.

```python
from pynput import keyboard
import ApplicationServices

def check_accessibility():
    return ApplicationServices.AXIsProcessTrusted()

class ShortcutListener:
    def __init__(self, toggle_callback, stop_callback):
        self.toggle_cb = toggle_callback
        self.stop_cb = stop_callback
        self.is_recording = False

        # Custom GlobalHotKeys handling macOS Option+Space
        self.hotkeys = keyboard.GlobalHotKeys({
            '<cmd>+<shift>+d': self.toggle_cb,
            '<alt>+<space>': self.toggle_cb
        })
        self.key_listener = keyboard.Listener(on_press=self._on_press)

    def _on_press(self, key):
        if self.is_recording and key == keyboard.Key.enter:
            self.stop_cb()

    def start(self):
        self.hotkeys.start()
        self.key_listener.start()
```

---

### Module 2: Thread-Safe Audio Capture (`audio_capture.py`)
* Keeps an audio stream running in the background.
* When active, continuously appends 16 kHz mono float32 chunks into a thread-safe list protected by a mutex lock.
* Provides a non-destructive `.get_snapshot()` method so intermediate STT can inspect current audio without halting recording.

```python
import threading
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHUNK_SIZE = int(SAMPLE_RATE * 0.1)  # 100ms

class AudioRecorder:
    def __init__(self):
        self.is_active = False
        self.lock = threading.Lock()
        self.chunks = []
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=CHUNK_SIZE,
            callback=self._callback
        )
        self.stream.start()

    def _callback(self, indata, frames, time_info, status):
        if not self.is_active:
            return
        chunk = indata[:, 0].copy()
        with self.lock:
            self.chunks.append(chunk)

    def start(self):
        with self.lock:
            self.chunks.clear()
        self.is_active = True

    def stop(self) -> np.ndarray:
        self.is_active = False
        with self.lock:
            if not self.chunks:
                return np.array([], dtype=np.float32)
            audio = np.concatenate(self.chunks)
            self.chunks.clear()
            return audio

    def get_snapshot(self) -> np.ndarray:
        with self.lock:
            if not self.chunks:
                return np.array([], dtype=np.float32)
            return np.concatenate(self.chunks)
```

---

### Module 3: Dual-Mode Transcription (`stt_engine.py`)
* **Live Preview Mode**: Runs every ~350 ms on the snapshot buffer with `beam_size=1` to stream intermediate text to the UI.
* **Final Transcribe Mode**: Runs when the user stops talking with `beam_size=2`, repetition filtering, and full sentence punctuation context.

```python
import time
import numpy as np
from faster_whisper import WhisperModel

class DictationSTT:
    def __init__(self):
        self.model = WhisperModel("base.en", device="cpu", compute_type="int8")
        self.last_preview = 0.0

    def generate_preview(self, audio: np.ndarray):
        now = time.time()
        # Rate limit intermediate previews to save CPU
        if now - self.last_preview < 0.35 or len(audio) < int(16000 * 0.5):
            return None
        self.last_preview = now
        segments, _ = self.model.transcribe(audio, beam_size=1, language="en", vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def transcribe_final(self, audio: np.ndarray) -> str:
        if len(audio) < int(16000 * 0.25):  # Ignore taps under 250ms
            return ""
        segments, _ = self.model.transcribe(audio, beam_size=2, language="en", vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()
```

---

### Module 4: Text Injection & macOS Clipboard Sync (`text_injector.py`)
* Injects text directly into the focused window (VS Code, Chrome, Slack, Terminal) via synthetic keyboard events.
* Synchronizes instantly with the macOS clipboard (`NSPasteboard` or `pbcopy`) for immediate pasting with `Cmd + V`.

```python
import time
from pynput.keyboard import Controller
from AppKit import NSPasteboard, NSStringPboardType

class Injector:
    def __init__(self):
        self.keyboard = Controller()

    def copy_to_clipboard(self, text: str):
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(text, NSStringPboardType)

    def type_at_cursor(self, text: str, delay: float = 0.002):
        if not text:
            return
        for char in text:
            self.keyboard.type(char)
            if delay > 0:
                time.sleep(delay)
```

---

### Module 5: Floating Cocoa HUD Pill (`overlay_ui.py`)
* Created using Apple's native AppKit via PyObjC.
* Configured as an `NSPanel` with `NSWindowStyleMaskNonactivatingPanel` and `NSFloatingWindowLevel` so it floats above all other apps without stealing focus from the active text cursor.
* Communicates with the main Python process via an isolated subprocess pipe (`stdin`/`stdout`).

---

### Module 6: Main Daemon Loop (`main.py`)

```python
import time
import threading

audio = AudioRecorder()
stt = DictationSTT()
injector = Injector()
is_recording = False

def preview_worker():
    while is_recording:
        time.sleep(0.3)
        snapshot = audio.get_snapshot()
        preview = stt.generate_preview(snapshot)
        if preview:
            print(f"\r[Preview]: {preview}", end="", flush=True)

def toggle():
    global is_recording
    if not is_recording:
        print("\n[Started Dictation...]")
        is_recording = True
        audio.start()
        threading.Thread(target=preview_worker, daemon=True).start()
    else:
        print("\n[Finalizing...]")
        is_recording = False
        data = audio.stop()
        final_text = stt.transcribe_final(data)
        if final_text:
            print(f"\n[Result]: {final_text}")
            injector.copy_to_clipboard(final_text)
            injector.type_at_cursor(final_text + " ")

listener = ShortcutListener(toggle_callback=toggle, stop_callback=toggle)
listener.start()

print("Dictation daemon active. Press Cmd+Shift+D anywhere to dictate.")
while True:
    time.sleep(1)
```

---

## 4. Key Rules to Avoid Bugs

1. **Non-Activating Window Mask:** The floating UI window must have the `NSWindowStyleMaskNonactivatingPanel` style flag set; otherwise, clicking it or showing it steals keyboard focus from the user's text editor.
2. **Rate Limiting Live STT:** Never run Whisper on every 100ms chunk. Run intermediate previews only every 300 to 400 ms on snapshots to prevent CPU spikes.
3. **Thread-Safe Audio Buffers:** The audio callback runs inside an OS audio driver thread. Always protect shared chunk arrays with a mutex lock.
4. **Option+Space Normalization:** macOS translates Option+Space to character code `\xa0` (non-breaking space). Your hotkey listener must map this to standard space virtual keycode `49`.

---

## 5. Learning Milestones

| Step | Goal | Verification |
| :--- | :--- | :--- |
| **1. Accessibility & Hotkeys** | Intercept global keys | Detect `Cmd+Shift+D` inside any application. |
| **2. Background Audio Stream** | Continuous capture | Buffer audio into memory without dropping samples. |
| **3. Dual-Mode STT** | Fast preview + final pass | Benchmark preview latency (~150ms) vs final (~300ms). |
| **4. Keystroke Injection** | Type into target apps | Auto-type text directly at cursor in Chrome or Notes. |
| **5. Native Cocoa Pill** | Floating HUD without focus steal | Display live words in a floating overlay above all apps. |
