"""
Speech-to-Text engine using faster-whisper.
Transcribes complete speech utterances with full acoustic context for maximum accuracy.
"""

import time
import numpy as np
from typing import Optional, Callable
from faster_whisper import WhisperModel
from .config import ModelConfig, config

class StreamingSTTEngine:
    """
    Manages local faster-whisper model inference.
    Processes audio segments with full transformer context to ensure high accuracy,
    proper punctuation, and zero word clipping.
    """
    def __init__(self, model_cfg: Optional[ModelConfig] = None):
        self.model_cfg = model_cfg or config.model
        
        print(f"[STT Engine] Loading '{self.model_cfg.model_size}' model ({self.model_cfg.compute_type} on {self.model_cfg.device})...")
        t0 = time.time()
        self.model = WhisperModel(
            self.model_cfg.model_size,
            device=self.model_cfg.device,
            compute_type=self.model_cfg.compute_type
        )
        print(f"[STT Engine] Ready in {time.time() - t0:.2f}s.")

        self.last_preview_time: float = 0.0

    def generate_preview(self, audio_data: np.ndarray) -> Optional[str]:
        """
        Fast intermediate preview while user is speaking.
        Runs every ~350ms once at least 0.5s of audio is recorded.
        """
        now = time.time()
        if now - self.last_preview_time < 0.35:
            return None
        
        duration = len(audio_data) / 16000.0
        if duration < 0.5:
            return None

        self.last_preview_time = now
        try:
            segments, _ = self.model.transcribe(
                audio_data,
                beam_size=1,
                language=self.model_cfg.language,
                vad_filter=True,
                temperature=0.0
            )
            preview_text = " ".join(seg.text.strip() for seg in segments).strip()
            return preview_text if preview_text else None
        except Exception:
            return None

    def transcribe_full(self, audio_data: np.ndarray) -> str:
        """
        Transcribes the complete recorded speech segment with full sentence context.
        Provides maximum accuracy, capitalization, and punctuation.
        """
        if len(audio_data) < int(16000 * 0.25):
            # Ignore audio shorter than 250ms (accidental taps / clicks)
            return ""

        t0 = time.time()
        try:
            segments, info = self.model.transcribe(
                audio_data,
                beam_size=2,
                language=self.model_cfg.language,
                vad_filter=True,
                temperature=0.0
            )

            results = []
            for seg in segments:
                text = seg.text.strip()
                if not text:
                    continue
                # Discard segments marked as no-speech
                if getattr(seg, 'no_speech_prob', 0.0) > 0.6:
                    continue
                # Discard repetition loops
                if getattr(seg, 'compression_ratio', 1.0) > 2.4:
                    continue
                results.append(text)

            final_text = " ".join(results).strip()
            elapsed = time.time() - t0
            audio_duration = len(audio_data) / 16000.0

            if final_text:
                print(f"📝 [Transcribed in {elapsed:.2f}s | Audio: {audio_duration:.1f}s]: \"{final_text}\"")
            return final_text

        except Exception as e:
            print(f"[STT Engine] Transcription error: {e}")
            return ""
