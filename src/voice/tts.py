"""Text to speech with Piper: one German and one English voice, both run locally.

Voices download once to models/voices/ (not in git). Download them ahead with:
python -m src.voice.tts
"""
import io
import time
import wave
from pathlib import Path

from src.config import ROOT

VOICE_DIR = ROOT / "models" / "voices"
VOICES = {"de": "de_DE-thorsten-medium", "en": "en_US-lessac-medium"}


def download_voices(directory: Path = VOICE_DIR) -> None:
    from piper.download_voices import download_voice

    directory.mkdir(parents=True, exist_ok=True)
    for name in VOICES.values():
        download_voice(name, directory)


class TextToSpeech:
    def __init__(self, directory: Path = VOICE_DIR):
        from piper import PiperVoice

        missing = [name for name in VOICES.values() if not (directory / f"{name}.onnx").exists()]
        if missing:
            download_voices(directory)
        self.voices = {lang: PiperVoice.load(directory / f"{name}.onnx") for lang, name in VOICES.items()}

    def synthesize(self, text: str, language: str) -> dict:
        """Return {"wav": bytes, "seconds": float}."""
        start = time.perf_counter()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            self.voices.get(language, self.voices["en"]).synthesize_wav(text, wav_file)
        return {"wav": buffer.getvalue(), "seconds": round(time.perf_counter() - start, 2)}


if __name__ == "__main__":
    download_voices()
    print(f"Voices ready in {VOICE_DIR}")
