"""
Automated validation script for streaming_dictation core modules.
"""

import sys
import time
import numpy as np
import subprocess

def test_config():
    print("Testing config module...", end=" ")
    from streaming_dictation.config import config
    assert config.audio.sample_rate == 16000
    assert config.model.model_size == "small.en"
    print("✅ Passed")

def test_text_injector():
    print("Testing text_injector module & clipboard sync...", end=" ")
    from streaming_dictation.text_injector import TextInjector
    injector = TextInjector()
    # Test clipboard sync
    test_phrase = f"DictationTest_{int(time.time())}"
    injector.copy_to_clipboard(test_phrase)
    time.sleep(0.2)
    # Check pbpaste
    proc = subprocess.run(["pbpaste"], capture_output=True, text=True)
    assert test_phrase in proc.stdout, f"Clipboard mismatch: {proc.stdout} vs {test_phrase}"
    print("✅ Passed (pbcopy & clipboard synced)")

def test_stt_engine():
    print("Testing STT engine with synthetic audio...", end=" ")
    from streaming_dictation.stt_engine import StreamingSTTEngine
    stt = StreamingSTTEngine()
    
    # Test transcribe_full with 1s of audio
    dummy_audio = np.zeros(16000, dtype=np.float32)
    result = stt.transcribe_full(dummy_audio)
    assert isinstance(result, str)
    print("✅ Passed (Model loaded and inference completed)")

def test_hotkey_manager():
    print("Testing hotkey manager initialization...", end=" ")
    from streaming_dictation.hotkey_manager import HotkeyManager
    def dummy_cb(): pass
    mgr = HotkeyManager(on_toggle=dummy_cb)
    print("✅ Passed")

def test_audio_capture():
    print("Testing audio capture initialization...", end=" ")
    from streaming_dictation.audio_capture import AudioCapture
    audio = AudioCapture()
    audio.start_recording()
    recorded = audio.stop_recording()
    assert isinstance(recorded, np.ndarray)
    print("✅ Passed")

def main():
    print("\n🔍 Running streaming_dictation core modules verification...\n")
    try:
        test_config()
        test_text_injector()
        test_stt_engine()
        test_hotkey_manager()
        test_audio_capture()
        print("\n🎉 ALL CORE MODULE TESTS PASSED SUCCESSFULLY!\n")
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
