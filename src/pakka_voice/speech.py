"""Optional local speech recognition with faster-whisper. Audio never leaves the computer."""

from __future__ import annotations

import io
import threading

PROMPT = (
    "Appointment, dentist, kal, parso, subah, shaam, baje, saade teen, haan, nahi, mera number."
)


class SpeechUnavailable(RuntimeError):
    pass


class Recognizer:
    def __init__(self, model: str = "base"):
        self.model_name = model
        self._model = None
        self._lock = threading.Lock()

    def transcribe(self, audio: bytes) -> str:
        with self._lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError:
                    raise SpeechUnavailable(
                        "Speech needs the optional package: uv sync --extra speech"
                    ) from None
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
            segments, _ = self._model.transcribe(
                io.BytesIO(audio),
                language="en",
                initial_prompt=PROMPT,
                beam_size=5,
                vad_filter=True,
            )
            return " ".join(segment.text.strip() for segment in segments)
