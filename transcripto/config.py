"""Configuration loading/saving and well-known paths."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

FROZEN = getattr(sys, "frozen", False)  # running from the PyInstaller build
# Source checkout root (or the folder holding Transcripto.exe in the frozen build).
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ICON_PATH = ASSETS_DIR / "icon.ico"

MODELS = ["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"]
DEVICES = ["auto", "cuda", "cpu"]


def _documents_dir() -> Path:
    """Return the user's Documents folder, honouring OneDrive/known-folder redirection."""
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5 (My Documents), SHGFP_TYPE_CURRENT = 0
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    return Path.home() / "Documents"


def _settings_dir() -> Path:
    base = os.environ.get("APPDATA")
    return Path(base) / "Transcripto" if base else Path.home() / ".transcripto"


DATA_DIR = _documents_dir() / "Transcripto"
LOG_PATH = DATA_DIR / "transcripto.log"
SETTINGS_DIR = _settings_dir()
CONFIG_PATH = SETTINGS_DIR / "config.toml"
LEGACY_CONFIG_PATH = APP_DIR / "config.toml"  # pre-0.2 location, next to the source checkout
# Optional CUDA libraries downloaded from inside the app (see cuda_libs.py).
CUDA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Transcripto" / "cuda"

DEFAULT_TRANSCRIPTS_DIR = DATA_DIR / "transcripts"
DEFAULT_RECORDINGS_DIR = DATA_DIR / "recordings"


@dataclass
class Config:
    model: str = "large-v3-turbo"
    language: str = "auto"
    device: str = "auto"
    beam_size: int = 5
    transcripts_dir: Path = field(default_factory=lambda: DEFAULT_TRANSCRIPTS_DIR)
    recordings_dir: Path = field(default_factory=lambda: DEFAULT_RECORDINGS_DIR)
    delete_audio_after: bool = True
    ui_language: str = "auto"
    check_updates: bool = True


def _toml_str(value: str) -> str:
    # JSON string escaping is valid TOML basic-string escaping.
    return json.dumps(value, ensure_ascii=False)


def _dir_value(path: Path, default: Path) -> str:
    return "" if path == default else str(path)


def render_config(cfg: Config) -> str:
    return f"""\
# Transcripto configuration. Most of it can be changed from the Settings window.
# Delete this file to restore the defaults.

[transcription]
# Whisper model: {", ".join(MODELS)}
model = {_toml_str(cfg.model)}
# Default spoken language: "auto" to detect, or an ISO code such as "en", "tr", "de"
language = {_toml_str(cfg.language)}
# "auto" uses an NVIDIA GPU when available, otherwise the CPU. Or force "cuda" / "cpu".
device = {_toml_str(cfg.device)}
beam_size = {int(cfg.beam_size)}

[output]
# Leave empty to use Documents/Transcripto/transcripts and Documents/Transcripto/recordings
transcripts_dir = {_toml_str(_dir_value(cfg.transcripts_dir, DEFAULT_TRANSCRIPTS_DIR))}
recordings_dir = {_toml_str(_dir_value(cfg.recordings_dir, DEFAULT_RECORDINGS_DIR))}
# Delete the audio files once the transcript has been written
delete_audio_after = {"true" if cfg.delete_audio_after else "false"}

[ui]
# Interface language: "auto" follows the system language, or "en", "tr", ...
language = {_toml_str(cfg.ui_language)}

[updates]
# Look for a new release on GitHub at startup (one anonymous request, nothing is uploaded)
check = {"true" if cfg.check_updates else "false"}
"""


def save_config(cfg: Config) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(render_config(cfg), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def ensure_dirs(cfg: Config) -> None:
    cfg.transcripts_dir.mkdir(parents=True, exist_ok=True)
    cfg.recordings_dir.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    if not CONFIG_PATH.exists():
        if LEGACY_CONFIG_PATH.is_file():
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(LEGACY_CONFIG_PATH, CONFIG_PATH)
        else:
            save_config(Config())

    try:
        with CONFIG_PATH.open("rb") as f:
            raw = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        log.exception("Could not read %s, using defaults", CONFIG_PATH)
        raw = {}

    tr = raw.get("transcription", {})
    out = raw.get("output", {})
    ui = raw.get("ui", {})
    upd = raw.get("updates", {})
    cfg = Config(
        model=tr.get("model", Config.model),
        language=tr.get("language", Config.language),
        device=tr.get("device", Config.device),
        beam_size=int(tr.get("beam_size", Config.beam_size)),
        delete_audio_after=bool(out.get("delete_audio_after", Config.delete_audio_after)),
        ui_language=ui.get("language", Config.ui_language),
        check_updates=bool(upd.get("check", Config.check_updates)),
    )
    if out.get("transcripts_dir"):
        cfg.transcripts_dir = Path(out["transcripts_dir"]).expanduser()
    if out.get("recordings_dir"):
        cfg.recordings_dir = Path(out["recordings_dir"]).expanduser()

    ensure_dirs(cfg)
    return cfg
