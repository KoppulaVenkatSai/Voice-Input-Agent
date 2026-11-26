import warnings
warnings.filterwarnings("ignore")

import sys
import numpy as np
import sounddevice as sd
from kokoro import KPipeline

SAMPLE_RATE = 24000

VOICES = {
    "1": ("af_heart", "American Female (Warm & Natural - Most Popular)", "a"),
    "2": ("af_bella", "American Female (Bright & Expressive)", "a"),
    "3": ("af_nicole", "American Female (Calm & Conversational)", "a"),
    "4": ("af_sky", "American Female (Youthful & Dynamic)", "a"),
    "5": ("am_adam", "American Male (Narrator & Deep)", "a"),
    "6": ("am_michael", "American Male (Casual & Warm)", "a"),
    "7": ("am_echo", "American Male (Clear & Resonant)", "a"),
    "8": ("bf_emma", "British Female (Articulate & Elegant)", "b"),
    "9": ("bf_isabella", "British Female (Soft & Pleasant)", "b"),
    "10": ("bm_george", "British Male (Classic BBC Style)", "b"),
    "11": ("bm_lewis", "British Male (Dynamic & Contemporary)", "b"),
}

EXPRESSIVE_PARAGRAPH = (
    "Wait... did you hear that? I could have sworn someone just whispered my name from across the hallway! "
    "Oh, wow... look at that sunset outside! Have you ever seen colors like that before? "
    "It's like—I don't know—amber, deep violet, and molten gold, all swirling together in the evening sky. "
    "Honestly, life can get so frantic sometimes, you know? "
    "One second you're stuck in bumper-to-bumper traffic, spilling hot coffee all over your favorite shirt... "
    "and the next, you just pause, take a deep breath... and think: wow, it really is a fascinating world. "
    "Isn't that wild? Anyway, enough daydreaming from me—tell me, what's on your mind today?"
)

def play_audio(audio_tensor):
    """Play audio directly through system speakers without writing to disk."""
    if hasattr(audio_tensor, "cpu"):
        audio_data = audio_tensor.cpu().numpy()
    else:
        audio_data = np.asarray(audio_tensor)
    sd.play(audio_data, SAMPLE_RATE)
    sd.wait()

def speak_text(pipeline, text, voice, speed=1.0):
    """Synthesize and immediately stream audio to speakers."""
    print(f"\n🗣️  Speaking with [{voice}]...")
    generator = pipeline(text, voice=voice, speed=speed)
    for _, _, audio in generator:
        play_audio(audio)

def choose_voice(pipeline_cache):
    """Prompt user to select a voice, offering real-time audio previews."""
    print("\n" + "=" * 65)
    print(" 🎙️  AVAILABLE VOICES")
    print("=" * 65)
    for key, (voice_id, desc, _) in VOICES.items():
        print(f"  [{key:>2}] {voice_id:<12} - {desc}")
    print("=" * 65)

    while True:
        choice = input("\nSelect a voice number (1-11) to preview and select: ").strip()
        if choice in VOICES:
            voice_id, desc, lang = VOICES[choice]
            if lang not in pipeline_cache:
                print(f"Loading {lang.upper()} language pipeline...")
                pipeline_cache[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
            
            pipeline = pipeline_cache[lang]
            preview_text = f"Hello there! I'm {voice_id.replace('_', ' ')}. This is a quick sample of my voice."
            print(f"Playing sample for {voice_id} ({desc})...")
            speak_text(pipeline, preview_text, voice_id)

            confirm = input(f"Use '{voice_id}'? ([y]es / [n]o to try another): ").strip().lower()
            if confirm in ["y", "yes", ""]:
                return voice_id, lang
        else:
            print("Invalid selection. Please choose a number between 1 and 11.")

def main():
    print("\n🚀 Initializing Kokoro Neural Speech Synthesizer...")
    pipeline_cache = {
        "a": KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    }

    current_voice, current_lang = choose_voice(pipeline_cache)
    speed = 1.0

    print("\n" + "=" * 65)
    print(f"✅ Voice Selected: {current_voice} (Speed: {speed}x)")
    print("Commands:")
    print("  - Type any text and press [Enter] to speak it immediately.")
    print("  - Type '/sample' to speak the expressive human test paragraph.")
    print("  - Type '/voice' to preview and switch voices.")
    print("  - Type '/speed <value>' (e.g. /speed 1.1) to change pace.")
    print("  - Type 'exit' or 'quit' to close.")
    print("=" * 65 + "\n")

    while True:
        try:
            user_input = input(f"[{current_voice}] Say > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting voice synthesizer. Goodbye!")
            break

        if not user_input:
            continue

        if user_input.lower() in ["exit", "quit"]:
            print("Exiting voice synthesizer. Goodbye!")
            break

        if user_input == "/voice":
            current_voice, current_lang = choose_voice(pipeline_cache)
            print(f"\n✅ Active voice switched to: {current_voice}\n")
            continue

        if user_input.startswith("/speed"):
            parts = user_input.split()
            if len(parts) > 1:
                try:
                    speed = float(parts[1])
                    print(f"Speed updated to {speed}x\n")
                except ValueError:
                    print("Invalid speed value. Example: /speed 1.0\n")
            else:
                print(f"Current speed is {speed}x. Example: /speed 1.1\n")
            continue

        if user_input == "/sample":
            print("\n--- Speaking Expressive Human Sample Paragraph ---")
            pipeline = pipeline_cache[current_lang]
            speak_text(pipeline, EXPRESSIVE_PARAGRAPH, current_voice, speed=speed)
            print("--- Finished Sample ---\n")
            continue

        pipeline = pipeline_cache[current_lang]
        speak_text(pipeline, user_input, current_voice, speed=speed)

if __name__ == "__main__":
    main()
