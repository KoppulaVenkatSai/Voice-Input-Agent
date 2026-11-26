"""
Configuration settings for macOS System-Wide Streaming Dictation.
"""

from dataclasses import dataclass, field
import os

@dataclass
class AudioConfig:
    sample_rate: int = 16000          # 16kHz required by Whisper
    channels: int = 1                 # Mono
    chunk_duration_sec: float = 0.08  # 80ms chunks for responsive audio capture
    silence_threshold: float = 0.026  # RMS energy to distinguish speech from room silence
    silence_duration: float = 0.85    # Seconds of silence after speech before finalization
    min_speech_duration: float = 0.3  # Ignore sounds shorter than 300ms

@dataclass
class ModelConfig:
    model_size: str = "small.en"      # "small.en" (93-95% accuracy), "base.en", or "medium.en"
    device: str = "cpu"               # Apple Silicon optimized CPU execution
    compute_type: str = "int8"        # Int8 quantization for 4x speedup
    beam_size: int = 1                # Greedy decoding for ultra-low latency
    language: str = "en"
    condition_on_previous_text: bool = False

@dataclass
class StreamingConfig:
    inference_interval_sec: float = 0.25  # Run transcription every ~250ms when speaking
    max_rolling_window_sec: float = 12.0  # Slide or commit window if continuous speaking > 12s
    holdback_trailing_word: bool = True   # Hold back the last unconfirmed word until next audio chunk or silence

@dataclass
class InjectionConfig:
    type_keystrokes: bool = False         # Disabled: do not inject synthetic keystrokes
    sync_clipboard: bool = True           # Enabled: copy final transcript to macOS clipboard
    auto_space: bool = True
    capitalize_sentences: bool = True
    typing_delay_sec: float = 0.002

@dataclass
class HotkeyConfig:
    toggle_hotkey: str = "<cmd>+<shift>+d"  # Default global shortcut
    alternative_hotkey: str = "<alt>+<space>"  # Alternative option (Option + Space)
    push_to_talk: bool = False               # False = toggle on/off, True = hold while speaking

@dataclass
class UIConfig:
    enable_overlay: bool = True              # Floating Cocoa status pill
    enable_sounds: bool = False              # Disabled: 100% silent operation, no clicks or chimes
    sound_start: str = "/System/Library/Sounds/Tink.aiff"
    sound_stop: str = "/System/Library/Sounds/Pop.aiff"

@dataclass
class AppConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    streaming: StreamingConfig = field(default_factory=StreamingConfig)
    injection: InjectionConfig = field(default_factory=InjectionConfig)
    hotkey: HotkeyConfig = field(default_factory=HotkeyConfig)
    ui: UIConfig = field(default_factory=UIConfig)

# Global default instance
config = AppConfig()

