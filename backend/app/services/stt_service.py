import os
import tempfile
import threading
from typing import Optional

_whisper_model = None
_whisper_load_error: Optional[str] = None
_whisper_lock = threading.Lock()


class STTUnavailableError(RuntimeError):
    """Raised when Faster-Whisper dependencies or model initialization fail."""


class STTDecodeError(ValueError):
    """Raised when uploaded audio cannot be decoded by PyAV / 16 kHz pipeline."""


def get_whisper_model():
    """Thread-safe lazy loader for Faster-Whisper base.en (int8 CPU)."""
    global _whisper_model, _whisper_load_error
    if _whisper_model is not None:
        return _whisper_model

    with _whisper_lock:
        if _whisper_model is not None:
            return _whisper_model

        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            _whisper_load_error = f"Missing faster-whisper dependency: {e}"
            raise STTUnavailableError(_whisper_load_error) from e

        try:
            # Prefer local cached model if offline; downloads once if network allows
            _whisper_model = WhisperModel("base.en", device="cpu", compute_type="int8")
            _whisper_load_error = None
            return _whisper_model
        except Exception as e:
            _whisper_load_error = f"Failed to initialize Faster-Whisper model ('base.en'): {e}"
            _whisper_model = None
            raise STTUnavailableError(_whisper_load_error) from e


def _decode_audio_16k_pyav(file_path: str):
    """Decodes uploaded audio container into a mono 16 kHz float32 numpy array via PyAV."""
    import av
    import numpy as np

    with av.open(file_path, mode="r") as container:
        if not any(s.type == "audio" for s in container.streams):
            raise STTDecodeError("Uploaded media contains no audio stream.")

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        chunks = []
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().reshape(-1))
        for resampled in resampler.resample(None):
            chunks.append(resampled.to_ndarray().reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


def transcribe_audio_bytes(audio_bytes: bytes, file_suffix: str = ".webm") -> str:
    """
    Decodes audio at 16 kHz via PyAV and transcribes speech via Faster-Whisper.
    Raises STTDecodeError on unreadable audio and STTUnavailableError if STT engine fails.
    """
    if not audio_bytes:
        raise STTDecodeError("Empty audio payload provided.")

    model = get_whisper_model()

    with tempfile.NamedTemporaryFile(suffix=file_suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        try:
            audio_16k = _decode_audio_16k_pyav(tmp_path)
        except STTDecodeError:
            raise
        except Exception as e:
            raise STTDecodeError(f"Unable to decode audio at 16 kHz via PyAV: {e}") from e

        if audio_16k is None or len(audio_16k) == 0:
            return ""

        segments, _info = model.transcribe(
            audio_16k,
            beam_size=5,
            word_timestamps=False,
            vad_filter=False,
        )
        transcribed_text = " ".join(
            segment.text.strip() for segment in segments if segment.text and segment.text.strip()
        )
        return transcribed_text.strip()
    except (STTDecodeError, STTUnavailableError):
        raise
    except Exception as e:
        raise STTUnavailableError(f"Speech-to-text transcription failed: {e}") from e
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

