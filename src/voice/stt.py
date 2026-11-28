"""Speech to text with faster-whisper, German or English only.

Settings: VOICE_STT_MODEL (default 'small'; 'base' is faster but often mishears German and
'Mozzarella'), VOICE_STT_DEVICE ('auto', 'cuda' or 'cpu'; auto tries the GPU, then the CPU).
On the GPU it needs the nvidia-cublas-cu12 and nvidia-cudnn-cu12 packages
(requirements-voice.txt). The model downloads on first use to the Hugging Face cache.
"""
import io
import logging
import os
import time
from pathlib import Path

import numpy as np

LANGUAGES = ("de", "en")
# Words the recogniser should expect in this kitchen.
VOCABULARY = (
    "Pizzeria, Gäste, Buchungen, Reservierungen, Mozzarella, Basilikum, Teigkugeln, Lieferung, "
    "guests, bookings, reservations, dough balls, delivery, kilos."
)
SAMPLE_RATE = 16000
MIN_SECONDS = 0.3  # shorter than this is a tap on the button, not speech
MIN_PEAK = 0.002  # quieter than this is a muted or wrong microphone

logger = logging.getLogger(__name__)


def _add_cuda_dlls() -> None:
    """Let CTranslate2 find cuBLAS and cuDNN from the nvidia pip packages on Windows."""
    try:
        import nvidia.cublas
        import nvidia.cudnn
    except ImportError:
        return
    for package in (nvidia.cublas, nvidia.cudnn):
        for root in package.__path__:
            folder = Path(root) / "bin"
            if folder.is_dir():
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(folder))
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


class SpeechToText:
    def __init__(self, model_size: str | None = None, device: str | None = None):
        from faster_whisper import WhisperModel  # heavy import, only when voice is used

        size = model_size or os.environ.get("VOICE_STT_MODEL", "small")
        device = device or os.environ.get("VOICE_STT_DEVICE", "auto")
        self.model = None
        if device in ("auto", "cuda"):
            _add_cuda_dlls()
            try:
                self.model = WhisperModel(size, device="cuda", compute_type="int8_float16")
                self._run(np.zeros(SAMPLE_RATE, dtype=np.float32), "en")  # fails here if a DLL is missing
                self.device = "cuda"
            except (RuntimeError, ValueError) as error:
                if device == "cuda":
                    raise
                logger.warning("Speech recognition falls back to the CPU: %s", error)
                self.model = None
        if self.model is None:
            self.model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 0)
            self.device = "cpu"

    def _run(self, samples, language: str | None, vad: bool = True):
        segments, info = self.model.transcribe(
            samples, language=language, beam_size=1, vad_filter=vad, initial_prompt=VOCABULARY,
            condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip(), info

    def transcribe(self, audio: bytes | str | Path) -> dict:
        """Return {"text", "language", "seconds", "heard_seconds", "peak", "reason"}.

        audio: file bytes (wav, webm, ogg) or a path. reason is "" when text was found, else
        "too_short" (under MIN_SECONDS), "silent" (no signal) or "no_speech".
        """
        from faster_whisper.audio import decode_audio

        start = time.perf_counter()
        source = io.BytesIO(audio) if isinstance(audio, (bytes, bytearray)) else str(audio)
        samples = decode_audio(source, sampling_rate=SAMPLE_RATE)
        seconds = len(samples) / SAMPLE_RATE
        peak = float(np.abs(samples).max()) if len(samples) else 0.0
        result = {"text": "", "language": "en", "heard_seconds": round(seconds, 2), "peak": round(peak, 4),
                  "reason": ""}
        if seconds < MIN_SECONDS:
            result["reason"] = "too_short"
        elif peak < MIN_PEAK:
            result["reason"] = "silent"
        else:
            text, language = self._transcribe(samples)
            if not text:
                # The voice filter can drop a quiet microphone completely: try again without it,
                # with the volume raised.
                text, language = self._transcribe(_normalise(samples), vad=False)
            result["text"], result["language"] = text, language
            result["reason"] = "" if text else "no_speech"
        result["seconds"] = round(time.perf_counter() - start, 2)
        return result

    def _transcribe(self, samples, vad: bool = True) -> tuple[str, str]:
        text, info = self._run(samples, None, vad)
        language = info.language
        if language not in LANGUAGES:  # heard as another language: redo as the likelier of de / en
            scores = dict(info.all_language_probs or [])
            language = max(LANGUAGES, key=lambda code: scores.get(code, 0.0))
            text, _ = self._run(samples, language, vad)
        return text, language


def _normalise(samples):
    """Raise a quiet recording to a normal level, at most 30 times louder."""
    peak = float(np.abs(samples).max())
    return samples if peak == 0 else (samples * min(0.9 / peak, 30.0)).astype(np.float32)
