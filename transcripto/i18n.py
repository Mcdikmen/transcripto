"""Minimal JSON-based translations. Add a language by dropping <code>.json into locales/."""

from __future__ import annotations

import ctypes
import json
import locale
import sys
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK = "en"

# Languages offered for transcription, shown by their native names.
TRANSCRIPTION_LANGUAGES: dict[str, str] = {
    "en": "English",
    "tr": "Türkçe",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "pl": "Polski",
    "ru": "Русский",
    "uk": "Українська",
    "ar": "العربية",
    "hi": "हिन्दी",
    "ja": "日本語",
    "ko": "한국어",
    "zh": "中文",
}


def available_ui_languages() -> list[str]:
    return sorted(p.stem for p in LOCALES_DIR.glob("*.json"))


def system_language() -> str:
    code = None
    if sys.platform == "win32":
        try:
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = locale.windows_locale.get(lcid)
        except Exception:
            code = None
    if not code:
        code = locale.getlocale()[0]
    return (code or FALLBACK).split("_")[0].split("-")[0].lower()


def ui_language_name(code: str) -> str:
    """Native name of a UI language, read from its own locale file."""
    try:
        return Translator._load(code).get("language_name") or code
    except (OSError, ValueError):
        return code


class Translator:
    def __init__(self, language: str = "auto") -> None:
        self._fallback = self._load(FALLBACK)
        self.set_language(language)

    def set_language(self, language: str) -> None:
        """Switch language in place, so every holder of this Translator follows the change."""
        lang = system_language() if language == "auto" else language
        if lang not in available_ui_languages():
            lang = FALLBACK
        self.language = lang
        self._strings = self._fallback if lang == FALLBACK else self._load(lang)

    @staticmethod
    def _load(lang: str) -> dict[str, str]:
        return json.loads((LOCALES_DIR / f"{lang}.json").read_text(encoding="utf-8"))

    def __call__(self, key: str, **kwargs) -> str:
        text = self._strings.get(key) or self._fallback.get(key) or key
        return text.format(**kwargs) if kwargs else text
