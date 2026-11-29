"""Local transcription with faster-whisper (CUDA when available, CPU otherwise)."""

from __future__ import annotations

import importlib.util
import logging
import os
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf

log = logging.getLogger(__name__)

SILENCE_RMS = 1e-4  # tracks quieter than this are skipped entirely


def _register_cuda_dlls() -> None:
    """Expose cuBLAS/cuDNN DLLs to CTranslate2 on Windows.

    They come either from the nvidia-* pip wheels (source install) or from the copy the app
    downloads into CUDA_DIR (installed .exe, see cuda_libs.py).
    """
    if sys.platform != "win32":
        return
    from .cuda_libs import register
    register()
    for pkg in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_runtime"):
        try:
            spec = importlib.util.find_spec(pkg)
        except ModuleNotFoundError:
            continue
        for loc in (spec.submodule_search_locations or []) if spec else []:
            bin_dir = Path(loc) / "bin"
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


_register_cuda_dlls()

import ctranslate2  # noqa: E402  (must follow DLL registration)
from faster_whisper import WhisperModel  # noqa: E402


@dataclass
class Segment:
    start: float
    end: float
    speaker: str  # "me" | "other"
    text: str


@dataclass
class Transcript:
    segments: list[Segment]
    language: str
    model: str
    device: str


ProgressCallback = Callable[[float], None]  # 0.0 – 1.0


def is_cached(model: str) -> bool:
    from faster_whisper.utils import download_model

    try:
        download_model(model, local_files_only=True)
        return True
    except Exception:
        return False


def download(model: str, attempts: int = 3) -> str:
    """Fetch the model into the Hugging Face cache (no-op when cached) and return its local path."""
    from faster_whisper.utils import download_model

    for attempt in range(1, attempts + 1):
        try:
            return download_model(model)
        except Exception:
            if attempt == attempts:
                raise
            log.warning("Model download failed (attempt %d/%d), retrying", attempt, attempts, exc_info=True)
    raise AssertionError("unreachable")


def load_audio(path: Path) -> np.ndarray:
    """Read any libsndfile-supported file (wav, flac, ogg, mp3) as 16 kHz mono float32."""
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    if sr != 16_000 and mono.size:
        positions = np.arange(0, mono.size, sr / 16_000)
        mono = np.interp(positions, np.arange(mono.size), mono).astype(np.float32)
    return mono


ECHO_WINDOW_SECONDS = 2.0
ECHO_SIMILARITY = 0.7
ECHO_MIN_WORDS = 3


def _normalise(text: str) -> str:
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in text).split())


def drop_echo(segments: list[Segment]) -> list[Segment]:
    """Remove microphone lines that are just the other side leaking through the speakers.

    A "me" segment is dropped when most of its words also appear in "other" speech that
    overlaps it in time. Genuine replies use different words, so they survive.
    """
    others = [s for s in segments if s.speaker == "other"]
    if not others:
        return segments
    kept = []
    for seg in segments:
        if seg.speaker == "me":
            nearby = " ".join(
                _normalise(o.text) for o in others
                if o.start - ECHO_WINDOW_SECONDS <= seg.end and o.end + ECHO_WINDOW_SECONDS >= seg.start
            ).split()
            mine = _normalise(seg.text).split()
            # Compare words, not characters, and leave short interjections ("ok", "yes") alone.
            if nearby and len(mine) >= ECHO_MIN_WORDS:
                matcher = SequenceMatcher(None, mine, nearby, autojunk=False)
                matched = sum(block.size for block in matcher.get_matching_blocks())
                if matched / len(mine) >= ECHO_SIMILARITY:
                    log.debug("Dropping echo: %s", seg.text)
                    continue
        kept.append(seg)
    return kept


def cuda_available() -> bool:
    try:
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


class Transcriber:
    def __init__(self, model: str, device: str = "auto", beam_size: int = 5) -> None:
        self.model_name = model
        self.beam_size = beam_size
        self._requested_device = device
        self._model: WhisperModel | None = None
        self._model_path = ""
        self.device = ""

    def load(self) -> None:
        if self._model is not None:
            return
        # Download separately so a network hiccup is reported as such instead of
        # silently triggering the CPU fallback below.
        model_path = download(self.model_name)
        self._model_path = model_path
        want_cuda = self._requested_device == "cuda" or (self._requested_device == "auto" and cuda_available())
        if want_cuda and self._requested_device == "auto":
            from .cuda_libs import installed
            if not installed():
                # CTranslate2 only loads cuBLAS/cuDNN on the first encode, so a model that "loads" on
                # CUDA can still fail later. Don't even try without the libraries.
                log.warning("NVIDIA GPU found but cuBLAS/cuDNN are missing; using the CPU. "
                            "Download them from Settings for GPU speed.")
                want_cuda = False
        if want_cuda:
            try:
                self._model = WhisperModel(model_path, device="cuda", compute_type="int8_float16")
                self.device = "cuda"
                log.info("Loaded %s on CUDA", self.model_name)
                return
            except Exception:
                if self._requested_device == "cuda":
                    raise
                log.warning("CUDA load failed, falling back to CPU", exc_info=True)
        self._load_cpu()

    def _load_cpu(self) -> None:
        self._model = WhisperModel(self._model_path, device="cpu", compute_type="int8")
        self.device = "cpu"
        log.info("Loaded %s on CPU", self.model_name)

    def transcribe(self, tracks: dict[str, Path], language: str = "auto",
                   on_progress: ProgressCallback | None = None) -> Transcript:
        """Transcribe each speaker track and merge the segments on one timeline."""
        self.load()
        try:
            return self._transcribe(tracks, language, on_progress)
        except RuntimeError:
            # Missing or broken CUDA libraries only surface here, at the first encode.
            if self.device != "cuda" or self._requested_device == "cuda":
                raise
            log.warning("CUDA transcription failed, retrying on the CPU", exc_info=True)
            self._load_cpu()
            return self._transcribe(tracks, language, on_progress)

    def _transcribe(self, tracks: dict[str, Path], language: str,
                    on_progress: ProgressCallback | None) -> Transcript:
        assert self._model is not None

        audio: dict[str, np.ndarray] = {}
        for speaker, path in tracks.items():
            data = load_audio(path)
            if data.size and float(np.sqrt(np.mean(data**2))) > SILENCE_RMS:
                audio[speaker] = data
            else:
                log.info("Skipping silent track %s", path.name)

        total = sum(len(a) for a in audio.values()) or 1
        done = 0
        segments: list[Segment] = []
        detected: list[tuple[float, str]] = []
        lang = None if language == "auto" else language

        # Each track detects its own language in auto mode, so mixed-language calls still work.
        for speaker in sorted(audio, key=lambda s: s != "me"):
            samples = audio[speaker]
            parts, info = self._model.transcribe(
                samples,
                language=lang,
                beam_size=self.beam_size,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                condition_on_previous_text=False,
            )
            for p in parts:
                text = p.text.strip()
                if text:
                    segments.append(Segment(p.start, p.end, speaker, text))
                if on_progress:
                    on_progress(min(1.0, (done + p.end * 16_000) / total))
            detected.append((info.duration_after_vad or 0.0, info.language))
            done += len(samples)
            if on_progress:
                on_progress(done / total)

        segments = drop_echo(segments)
        segments.sort(key=lambda s: (s.start, s.speaker != "me"))
        language_used = lang or (max(detected)[1] if detected else "")
        return Transcript(segments, language_used, self.model_name, self.device)
