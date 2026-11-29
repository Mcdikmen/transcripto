"""Bot-free capture: default microphone plus system audio (WASAPI loopback) to separate WAV files.

Keeping the two sources in separate tracks gives free speaker attribution:
the microphone is "me", system audio is "everyone else".
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundcard as sc
import soundfile as sf

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000  # what Whisper consumes; WASAPI resamples for us
BLOCK_FRAMES = SAMPLE_RATE // 10  # 100 ms
GAP_TOLERANCE_FRAMES = SAMPLE_RATE // 2  # pad with silence when a device falls >0.5 s behind


def _com_init() -> None:
    """soundcard uses WASAPI through COM, which must be initialised per thread."""
    if sys.platform == "win32":
        ctypes.windll.ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED; repeat calls are harmless


class _TrackThread(threading.Thread):
    """Records one device to one WAV file, keeping it aligned to wall-clock time."""

    def __init__(self, name: str, get_device, path: Path, stop: threading.Event, start_time: float):
        super().__init__(name=f"rec-{name}", daemon=True)
        self._get_device = get_device
        self.path = path
        self._stop_event = stop
        self._start_time = start_time
        self.error: BaseException | None = None

    def run(self) -> None:
        try:
            _com_init()
            device = self._get_device()
            log.info("Recording %s from %s", self.path.name, device.name)
            written = 0
            with sf.SoundFile(self.path, "w", samplerate=SAMPLE_RATE, channels=1, subtype="PCM_16") as out, \
                    device.recorder(samplerate=SAMPLE_RATE) as rec:
                while not self._stop_event.is_set():
                    data = rec.record(numframes=BLOCK_FRAMES)
                    mono = data.mean(axis=1) if data.ndim > 1 else data
                    # Loopback delivers nothing while the system is silent; fill that gap so both
                    # tracks share one timeline.
                    expected = int((time.monotonic() - self._start_time) * SAMPLE_RATE)
                    gap = expected - written - len(mono)
                    if gap > GAP_TOLERANCE_FRAMES:
                        out.write(np.zeros(gap, dtype=np.float32))
                        written += gap
                    out.write(mono.astype(np.float32))
                    written += len(mono)
        except BaseException as exc:  # surfaced to the UI by Recorder.stop()
            log.exception("Recording %s failed", self.path.name)
            self.error = exc


class _SilencePlayer(threading.Thread):
    """Plays digital silence so the loopback stream keeps producing frames."""

    def __init__(self, stop: threading.Event):
        super().__init__(name="silence", daemon=True)
        self._stop_event = stop

    def run(self) -> None:
        try:
            _com_init()
            block = np.zeros((BLOCK_FRAMES, 1), dtype=np.float32)
            with sc.default_speaker().player(samplerate=SAMPLE_RATE, channels=1) as player:
                while not self._stop_event.is_set():
                    player.play(block)
        except Exception:
            log.warning("Silence keep-alive failed; relying on gap padding", exc_info=True)


def _loopback_device():
    return sc.get_microphone(str(sc.default_speaker().name), include_loopback=True)


@dataclass
class Recording:
    folder: Path
    started_at: float  # epoch seconds
    duration: float = 0.0
    tracks: dict[str, Path] = field(default_factory=dict)  # speaker key -> wav


class Recorder:
    def __init__(self, recordings_dir: Path) -> None:
        self.recordings_dir = recordings_dir  # may be changed between recordings
        self._stop_event = threading.Event()
        self._threads: list[threading.Thread] = []
        self._recording: Recording | None = None
        self._t0 = 0.0

    @property
    def active(self) -> bool:
        return self._recording is not None

    def start(self, mic_only: bool) -> Recording:
        if self.active:
            raise RuntimeError("Already recording")
        started = time.time()
        folder = self.recordings_dir / time.strftime("%Y-%m-%d_%H%M%S", time.localtime(started))
        folder.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._t0 = time.monotonic()
        rec = Recording(folder=folder, started_at=started)

        tracks = [("me", sc.default_microphone, folder / "microphone.wav")]
        if not mic_only:
            tracks.append(("other", _loopback_device, folder / "system.wav"))
            self._threads.append(_SilencePlayer(self._stop_event))
        for key, get_device, path in tracks:
            rec.tracks[key] = path
            self._threads.append(_TrackThread(key, get_device, path, self._stop_event, self._t0))

        for t in self._threads:
            t.start()
        self._recording = rec
        return rec

    def elapsed(self) -> float:
        return time.monotonic() - self._t0 if self.active else 0.0

    def stop(self) -> Recording:
        if not self._recording:
            raise RuntimeError("Not recording")
        rec = self._recording
        rec.duration = self.elapsed()
        self._stop_event.set()
        for t in self._threads:
            t.join(timeout=5)
        errors = [t.error for t in self._threads if isinstance(t, _TrackThread) and t.error]
        self._threads.clear()
        self._recording = None

        # Drop a track that failed or captured nothing (e.g. no output device) but keep the rest.
        rec.tracks = {k: p for k, p in rec.tracks.items() if p.exists() and p.stat().st_size > 44}
        if not rec.tracks:
            raise RuntimeError(f"Recording failed: {errors[0] if errors else 'no audio captured'}")
        return rec
