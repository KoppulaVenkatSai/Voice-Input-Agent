"""
Low-latency microphone capture with thread-safe recording buffer and energy measurement.
"""

import time
import queue
import threading
import numpy as np
import sounddevice as sd
from typing import Optional, Callable
from .config import AudioConfig, config

class AudioCapture:
    """
    Captures live audio from the default microphone in small chunks
    and maintains a clean recording buffer while dictation is active.
    """
    def __init__(self, audio_cfg: Optional[AudioConfig] = None):
        self.cfg = audio_cfg or config.audio
        self.chunk_samples = int(self.cfg.sample_rate * self.cfg.chunk_duration_sec)
        
        self.is_running = False
        self.is_active = False  # Controlled by global shortcut / button
        self.stream: Optional[sd.InputStream] = None
        
        # Audio recording buffer for the active speech session
        self.recording_lock = threading.Lock()
        self.recorded_chunks: list[np.ndarray] = []
        self.current_energy: float = 0.0

    def _audio_callback(self, indata, frames, time_info, status):
        """Audio callback triggered continuously by sounddevice."""
        if not self.is_active:
            return

        chunk = indata[:, 0].copy()  # Mono float32 channel
        self.current_energy = float(np.sqrt(np.mean(chunk**2)))

        with self.recording_lock:
            self.recorded_chunks.append(chunk)

    def start_stream(self):
        """Starts the background audio stream."""
        if self.stream is not None:
            return
        
        self.stream = sd.InputStream(
            samplerate=self.cfg.sample_rate,
            channels=self.cfg.channels,
            dtype="float32",
            blocksize=self.chunk_samples,
            callback=self._audio_callback
        )
        self.stream.start()
        self.is_running = True

    def stop_stream(self):
        """Stops the background audio stream."""
        self.is_running = False
        self.is_active = False
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def start_recording(self):
        """Called when dictation is triggered (shortcut or UI button)."""
        with self.recording_lock:
            self.recorded_chunks.clear()
        self.is_active = True

    def stop_recording(self) -> np.ndarray:
        """
        Stops recording and returns the complete, uncompressed audio buffer.
        """
        self.is_active = False
        with self.recording_lock:
            if not self.recorded_chunks:
                return np.array([], dtype=np.float32)
            audio = np.concatenate(self.recorded_chunks)
            self.recorded_chunks.clear()
            return audio

    def get_current_snapshot(self) -> np.ndarray:
        """Returns a snapshot copy of current audio for intermediate preview."""
        with self.recording_lock:
            if not self.recorded_chunks:
                return np.array([], dtype=np.float32)
            return np.concatenate(self.recorded_chunks)
