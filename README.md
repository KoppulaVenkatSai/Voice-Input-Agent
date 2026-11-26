# Voice Input Agent

A lightweight, local macOS system-wide voice dictation utility (Wispr Flow style) powered by `faster-whisper`, plus standalone speech-to-text and text-to-speech prototypes.

---

## Features

- **Everywhere Dictation**: Works across VS Code, Cursor, Chrome, Slack, Notes, Terminal, or any active text input.
- **Real-Time Live Preview**: Streams intermediate transcripts to a floating macOS Cocoa HUD pill while you speak, then copies the finalized transcript to the clipboard (`pbcopy` / `NSPasteboard`) for instant pasting with `Cmd + V`.
- **Fast Local Inference**: Runs `faster-whisper` (`small.en` by default, or `tiny.en` / `base.en` / `medium.en` with `int8` CPU quantization) optimized for Apple Silicon. Zero audio leaves your machine.
- **Global Hotkeys**:
  - `Cmd + Shift + D` (Default)
  - `Option + Space` (Alternative)
  - `Enter` (Stop and finalize while listening)
- **Non-Activating Floating HUD Pill**: Cocoa `NSPanel` overlay showing live status and preview text without stealing focus from your active app.

---

## Quick Start

### 1. Launch via `run.sh` or `voiceinput`

From the repository root:
```bash
./run.sh
```

Or using the global launcher (if symlinked into your `PATH`, e.g. `~/.local/bin/voiceinput`):
```bash
voiceinput
```

Customize with CLI flags:
```bash
# Use the faster tiny.en or base.en model
./run.sh --model tiny.en

# Run without floating UI pill (terminal only)
./run.sh --no-overlay

# Run without audio chimes
./run.sh --no-sound
```

---

## macOS Permissions Setup

To allow global hotkeys and system-wide text interaction:
1. **Microphone Access**:
   - On first launch, allow microphone access for your terminal app.
2. **Accessibility Access**:
   - Open **System Settings** -> **Privacy & Security** -> **Accessibility** and enable your terminal app (e.g. **Terminal**, **iTerm**, or **Cursor**) so global hotkeys work across applications.

---

## Project Structure

```text
Voice-Input-Agent/
├── README.md                     # Project overview and usage
├── .gitignore
├── voiceinput                    # Symlink-aware global CLI launcher
├── run.sh                        # Local launcher script
├── streaming_dictation/          # Main macOS system-wide dictation package
│   ├── __init__.py
│   ├── config.py                 # Audio, Whisper model, hotkey, and UI settings
│   ├── audio_capture.py          # Low-latency 16kHz thread-safe audio capture
│   ├── stt_engine.py             # Dual-mode faster-whisper preview & final STT
│   ├── text_injector.py          # Keystroke injection & NSPasteboard clipboard sync
│   ├── overlay_ui.py             # Floating HUD subprocess manager & audio cues
│   ├── floating_pill.py          # Native PyObjC Cocoa NSPanel status pill
│   ├── hotkey_manager.py         # Global macOS keyboard listener (pynput)
│   ├── main.py                   # Main CLI daemon and orchestrator
│   ├── verify.py                 # Core module verification script
│   └── LEARNING_PLAN.md          # Engineering roadmap for streaming dictation
└── prototypes/                   # Early standalone STT & TTS experiments
    ├── stt_test.py               # Standalone VAD + faster-whisper CLI test
    ├── kokoro_test.py            # Standalone Kokoro-82M neural TTS CLI test
    └── LEARNING_PLAN.md          # From-scratch voice agent learning plan
```

---

## Configuration

Edit `streaming_dictation/config.py` to tune:
- `audio.silence_threshold` and `audio.silence_duration`
- `model.model_size` (`tiny.en`, `base.en`, `small.en`, `medium.en`)
- `hotkey.toggle_hotkey` and `hotkey.alternative_hotkey`
- `injection.type_keystrokes` and `injection.sync_clipboard`
