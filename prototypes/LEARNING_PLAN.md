# Voice Agent: From-Scratch Learning Plan

A clear, concise roadmap to building a real-time, local voice agent without AI generation tools.

---

## 1. System Architecture

The application combines three independent subsystems into a continuous loop:

```
[ Microphone ]
      │ (16 kHz raw PCM audio stream)
      ▼
[ Voice Activity Detector (VAD) ] ── (RMS energy thresholding + 300ms pre-buffer)
      │
      ▼ (Clean speech audio segment)
[ faster-whisper (STT) ] ─────────── (Base English model, INT8 CPU inference)
      │
      ▼ (Text transcript)
[ Application Logic / LLM ] ──────── (Decides response based on input)
      │
      ▼ (Response text)
[ Kokoro-82M (TTS) ] ─────────────── (Neural speech synthesis generator)
      │
      ▼ (24 kHz audio chunks)
[ Speaker Playback ] ─────────────── (Real-time sounddevice output)
```

---

## 2. Core Dependencies

```bash
pip install sounddevice numpy faster-whisper kokoro soundfile
```

---

## 3. Step-by-Step Implementation Modules

### Module 1: Audio I/O & Continuous VAD
* **Whisper sample rate:** 16,000 Hz, mono, float32 (-1.0 to 1.0).
* **Chunk evaluation:** Evaluate audio every 100 ms (1,600 samples).
* **Speech detection:** Calculate Root-Mean-Square (RMS) energy:
  `RMS = sqrt(mean(chunk^2))`
* **Silence cutoff:** 1.0 to 1.2 seconds of silence ends recording.
* **Pre-roll buffer:** Retains the previous 300 ms so initial consonants are not clipped.

```python
import time
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHUNK_SIZE = int(SAMPLE_RATE * 0.1)  # 100ms chunks = 1600 samples
SILENCE_THRESHOLD = 0.015
SILENCE_DURATION = 1.0  # seconds

def record_speech_segment():
    audio_buffer = []
    has_spoken = False
    silence_start = None

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=CHUNK_SIZE) as stream:
        while True:
            chunk, _ = stream.read(CHUNK_SIZE)
            audio_chunk = chunk.flatten()
            rms = np.sqrt(np.mean(audio_chunk**2))

            if rms > SILENCE_THRESHOLD:
                if not has_spoken:
                    has_spoken = True
                audio_buffer.append(audio_chunk)
                silence_start = None
            else:
                if has_spoken:
                    audio_buffer.append(audio_chunk)
                    if silence_start is None:
                        silence_start = time.time()
                    elif time.time() - silence_start > SILENCE_DURATION:
                        break
                else:
                    audio_buffer.append(audio_chunk)
                    if len(audio_buffer) > 3:  # Keep rolling 300ms pre-buffer
                        audio_buffer.pop(0)

    return np.concatenate(audio_buffer, axis=0)
```

---

### Module 2: In-Memory Speech-to-Text (STT)
* **Model:** `faster-whisper` (`base.en`).
* **Quantization:** `int8` for fast CPU execution with low memory footprint.
* **Direct Buffering:** Passes the in-memory numpy array directly without saving `.wav` files to disk.

```python
from faster_whisper import WhisperModel

# Initialize model once
stt_model = WhisperModel("base.en", device="cpu", compute_type="int8")

def transcribe(audio_data):
    segments, _ = stt_model.transcribe(
        audio_data, 
        beam_size=1, 
        language="en", 
        vad_filter=True
    )
    return " ".join([seg.text.strip() for seg in segments]).strip()
```

---

### Module 3: Streaming Neural Text-to-Speech (TTS)
* **Model:** Kokoro-82M (82 million parameters, runs real-time on CPU).
* **Sample Rate:** 24,000 Hz.
* **Streaming Playback:** Consumes the generator output chunks directly through `sounddevice`.

```python
import sounddevice as sd
import numpy as np
from kokoro import KPipeline

OUTPUT_SAMPLE_RATE = 24000
tts_pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")

def speak(text, voice="af_heart", speed=1.0):
    generator = tts_pipeline(text, voice=voice, speed=speed)
    for _, _, audio in generator:
        audio_np = audio.cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio)
        sd.play(audio_np, OUTPUT_SAMPLE_RATE)
        sd.wait()
```

---

### Module 4: Unified Agent Loop (`agent.py`)

```python
import time
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from kokoro import KPipeline

# Audio settings
IN_RATE = 16000
OUT_RATE = 24000
CHUNK = int(IN_RATE * 0.1)
THRESHOLD = 0.015
PAUSE_LIMIT = 1.0

# Initialize engines
stt = WhisperModel("base.en", device="cpu", compute_type="int8")
tts = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")

def speak(text):
    print(f"\n[Agent]: {text}")
    for _, _, audio in tts(text, voice="af_heart", speed=1.0):
        data = audio.cpu().numpy() if hasattr(audio, "cpu") else np.asarray(audio)
        sd.play(data, OUT_RATE)
        sd.wait()

def listen():
    print("\n[Listening...]")
    buf, spoken, silence_start = [], False, None
    with sd.InputStream(samplerate=IN_RATE, channels=1, dtype="float32", blocksize=CHUNK) as stream:
        while True:
            chunk, _ = stream.read(CHUNK)
            arr = chunk.flatten()
            if np.sqrt(np.mean(arr**2)) > THRESHOLD:
                spoken = True
                buf.append(arr)
                silence_start = None
            elif spoken:
                buf.append(arr)
                if silence_start is None:
                    silence_start = time.time()
                elif time.time() - silence_start > PAUSE_LIMIT:
                    break
            else:
                buf.append(arr)
                if len(buf) > 3:
                    buf.pop(0)
    return np.concatenate(buf, axis=0)

def main():
    speak("Voice agent ready.")
    while True:
        try:
            audio = listen()
            segments, _ = stt.transcribe(audio, beam_size=1, language="en", vad_filter=True)
            user_text = " ".join([s.text.strip() for s in segments]).strip()

            if not user_text:
                continue

            print(f"[User]: {user_text}")
            if user_text.lower() in ["exit", "quit", "stop"]:
                speak("Goodbye!")
                break

            response = f"I received your request: {user_text}"
            speak(response)

        except KeyboardInterrupt:
            print("\nExiting.")
            break

if __name__ == "__main__":
    main()
```

---

## 4. Key Rules to Avoid Bugs

1. **Half-Duplex Operation:** Never keep the microphone stream active while playing synthesized audio. Doing so will cause the agent to hear itself and enter a feedback loop.
2. **Sample Rate Mismatches:** Keep recording strictly at 16,000 Hz (Whisper requirement) and playback strictly at 24,000 Hz (Kokoro requirement).
3. **In-Memory Buffers:** Avoid saving audio to temporary `.wav` files. Passing in-memory float32 numpy arrays eliminates disk I/O overhead.

---

## 5. Learning Milestones

| Step | Goal | Verification |
| :--- | :--- | :--- |
| **1. Audio Basics** | Mic capture & playback | Run `sd.rec()` and `sd.play()`. |
| **2. VAD Detection** | Continuous thresholding | Print speech events when talking into mic. |
| **3. STT Integration** | Local Whisper transcription | Transcribe spoken words without pressing buttons. |
| **4. Neural TTS** | Kokoro speech synthesis | Stream audio chunks using `af_heart` or `am_adam`. |
| **5. Full Agent** | Complete conversational loop | Speak, receive an answer, and repeat automatically. |
