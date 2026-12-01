"""
Voice Interface - Optional speech-to-text and text-to-speech support.

All dependencies are optional. When they are missing the interface reports
exactly what to install instead of failing.

  • Recording : sounddevice (+ numpy for the microphone stream)
  • STT       : faster-whisper or openai-whisper
  • TTS       : pyttsx3, falling back to the system `espeak`/`say` binary
"""

import os
import shutil
import subprocess
import tempfile
import wave
from typing import Dict, List, Optional

DEFAULT_SAMPLE_RATE = 16000
DEFAULT_DURATION = 5


class VoiceInterface:
    """Record, transcribe and speak using optional local dependencies."""

    def __init__(self, model: str = "base", sample_rate: int = DEFAULT_SAMPLE_RATE):
        self.model = model
        self.sample_rate = sample_rate

    def capabilities(self) -> Dict:
        """Report which voice components are available."""
        return {
            "recording": self._has_recorder(),
            "stt": self._stt_backend(),
            "tts": self._tts_backend(),
        }

    def summary(self) -> str:
        """Human readable capability report."""
        capabilities = self.capabilities()
        lines = [
            "Voice Interface",
            f"   Recording : {'✅ available' if capabilities['recording'] else '❌ sounddevice not installed'}",
            f"   Speech→Text: {capabilities['stt'] or '❌ no STT backend installed'}",
            f"   Text→Speech: {capabilities['tts'] or '❌ no TTS backend installed'}",
            "",
            "Install optional extras with:",
            "   pip install sounddevice numpy faster-whisper pyttsx3",
        ]
        return "\n".join(lines)

    @staticmethod
    def _has_recorder() -> bool:
        """Return True when a microphone recorder is usable."""
        try:
            import sounddevice  # noqa: F401

            return True
        except ImportError:
            return False

    def _stt_backend(self) -> Optional[str]:
        """Return the available speech-to-text backend name."""
        try:
            import faster_whisper  # noqa: F401

            return "faster-whisper"
        except ImportError:
            pass
        try:
            import whisper  # noqa: F401

            return "openai-whisper"
        except ImportError:
            return None

    def _tts_backend(self) -> Optional[str]:
        """Return the available text-to-speech backend name."""
        try:
            import pyttsx3  # noqa: F401

            return "pyttsx3"
        except ImportError:
            pass
        for binary in ("espeak", "espeak-ng", "say"):
            if shutil.which(binary):
                return binary
        return None

    def record(self, duration: int = DEFAULT_DURATION, output_path: str = None) -> Optional[str]:
        """Record audio from the microphone and return the WAV file path."""
        if not self._has_recorder():
            return None

        try:
            import numpy as np
            import sounddevice as sd
        except ImportError:
            return None

        output_path = output_path or os.path.join(tempfile.gettempdir(), "aegisstack-voice.wav")

        frames = int(self.sample_rate * max(1, duration))
        try:
            recording = sd.rec(frames, samplerate=self.sample_rate, channels=1, dtype="int16")
            sd.wait()
        except Exception:
            return None

        data = np.squeeze(recording)
        with wave.open(output_path, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(self.sample_rate)
            handle.writeframes(data.tobytes())

        return output_path

    def transcribe(self, audio_path: str) -> Optional[str]:
        """Transcribe a WAV file to text."""
        backend = self._stt_backend()
        if not backend:
            return None
        if not os.path.isfile(audio_path):
            return None

        try:
            if backend == "faster-whisper":
                from faster_whisper import WhisperModel

                model = WhisperModel(self.model, device="cpu", compute_type="int8")
                segments, _ = model.transcribe(audio_path)
                return " ".join(segment.text.strip() for segment in segments).strip()

            import whisper

            model = whisper.load_model(self.model)
            result = model.transcribe(audio_path)
            return str(result.get("text", "")).strip()
        except Exception:
            return None

    def listen(self, duration: int = DEFAULT_DURATION) -> Optional[str]:
        """Record from the microphone and return the transcribed text."""
        audio_path = self.record(duration=duration)
        if not audio_path:
            return None
        return self.transcribe(audio_path)

    def speak(self, text: str) -> bool:
        """Speak the given text aloud."""
        if not text or not text.strip():
            return False

        backend = self._tts_backend()
        if not backend:
            return False

        try:
            if backend == "pyttsx3":
                import pyttsx3

                engine = pyttsx3.init()
                engine.say(text)
                engine.runAndWait()
                return True

            subprocess.run([backend, text], capture_output=True, text=True, timeout=60)
            return True
        except Exception:
            return False

    def speak_lines(self, lines: List[str]) -> bool:
        """Speak a list of lines one after another."""
        spoken = False
        for line in lines:
            spoken = self.speak(line) or spoken
        return spoken
