import sys
import time
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000  # Whisper expects 16kHz audio
SILENCE_THRESHOLD = 0.015  # Energy threshold to distinguish speech from ambient silence
SILENCE_DURATION = 1.2  # Seconds of silence after speech before triggering transcription
CHUNK_DURATION = 0.1  # Check audio in 100ms chunks
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION)

def is_speaking(audio_chunk, threshold=SILENCE_THRESHOLD):
    """Calculate root-mean-square (RMS) energy to detect speech."""
    rms = np.sqrt(np.mean(audio_chunk**2))
    return rms > threshold

def record_speech_segment():
    """Continuously listens to the microphone and records until the user stops speaking."""
    print("\n🎧 Listening... (start speaking into your mic)")
    audio_buffer = []
    has_spoken = False
    silence_start_time = None

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=CHUNK_SIZE) as stream:
        while True:
            chunk, _ = stream.read(CHUNK_SIZE)
            audio_chunk = chunk.flatten()
            speaking = is_speaking(audio_chunk)

            if speaking:
                if not has_spoken:
                    print("🎙️  [Detecting voice... recording]")
                    has_spoken = True
                audio_buffer.append(audio_chunk)
                silence_start_time = None
            else:
                if has_spoken:
                    audio_buffer.append(audio_chunk)
                    if silence_start_time is None:
                        silence_start_time = time.time()
                    elif time.time() - silence_start_time > SILENCE_DURATION:
                        print("⏳ [Silence detected - processing speech...]")
                        break
                else:
                    # Still waiting for initial speech; keep last 0.3s as buffer
                    audio_buffer.append(audio_chunk)
                    if len(audio_buffer) > 3:
                        audio_buffer.pop(0)

    return np.concatenate(audio_buffer, axis=0)

def main():
    print("=" * 65)
    print(" 🎙️  FASTER-WHISPER LOCAL SPEECH-TO-TEXT (STT)")
    print("=" * 65)
    print("Loading optimized 'base.en' Whisper model on CPU...")
    
    # Int8 quantization enables 4x speedup with minimal memory
    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    print("✅ Model loaded and ready!")
    print("\nHow it works:")
    print("  1. Speak naturally into your microphone.")
    print("  2. When you pause for 1 second, it automatically transcribes.")
    print("  3. Press Ctrl+C anytime to exit.\n")
    print("=" * 65)

    while True:
        try:
            audio_data = record_speech_segment()
            
            # Transcribe with faster-whisper
            start_time = time.time()
            segments, info = model.transcribe(
                audio_data, 
                beam_size=1, 
                language="en", 
                vad_filter=True
            )
            
            text = " ".join([segment.text.strip() for segment in segments]).strip()
            duration = time.time() - start_time

            if text:
                print(f"📝 Transcript : \"{text}\"")
                print(f"⚡ Transcribed in: {duration:.2f}s (Audio duration: {len(audio_data)/SAMPLE_RATE:.1f}s)")
            else:
                print("⚠️  (No clear speech recognized, please try again)")
                
        except KeyboardInterrupt:
            print("\nExiting STT listener. Goodbye!")
            break

if __name__ == "__main__":
    main()
