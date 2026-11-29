"""Render a Transcript as a Markdown file."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .i18n import Translator
from .transcriber import Segment, Transcript

MERGE_GAP_SECONDS = 3.0  # consecutive lines by the same speaker closer than this become one paragraph


def _timestamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _slug(text: str) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text).strip()
    return re.sub(r"\s+", "-", text)[:60]


def _paragraphs(segments: list[Segment]) -> list[Segment]:
    merged: list[Segment] = []
    for seg in segments:
        last = merged[-1] if merged else None
        if last and last.speaker == seg.speaker and seg.start - last.end <= MERGE_GAP_SECONDS:
            merged[-1] = Segment(last.start, max(last.end, seg.end), last.speaker, f"{last.text} {seg.text}")
        else:
            merged.append(seg)
    return merged


def write_markdown(transcript: Transcript, *, title: str, started_at: float, duration: float,
                   mic_only: bool, out_dir: Path, t: Translator) -> Path:
    local = time.localtime(started_at)
    title = title.strip()
    heading = title or t("untitled_meeting", date=time.strftime("%Y-%m-%d %H:%M", local))
    speakers = {"me": t("speaker_me"), "other": t("speaker_other")}

    lines = [
        f"# {heading}",
        "",
        f"- **{t('md_date')}:** {time.strftime('%Y-%m-%d %H:%M', local)}",
        f"- **{t('md_duration')}:** {t('md_minutes', minutes=max(1, round(duration / 60)))}",
        f"- **{t('md_language')}:** {transcript.language or '-'}",
        f"- **{t('md_model')}:** {transcript.model} ({transcript.device})",
        f"- **{t('md_mode')}:** {t('md_mode_mic') if mic_only else t('md_mode_both')}",
        "",
        "---",
        "",
    ]
    paragraphs = _paragraphs(transcript.segments)
    if not paragraphs:
        lines.append(t("md_no_speech"))
    for p in paragraphs:
        lines.append(f"**[{_timestamp(p.start)}] {speakers.get(p.speaker, p.speaker)}:** {p.text}")
        lines.append("")

    out_dir.mkdir(parents=True, exist_ok=True)
    # No name given: the date and time alone are a perfectly good file name.
    slug = _slug(title)
    base = time.strftime("%Y-%m-%d_%H%M", local) + (f"_{slug}" if slug else "")
    path = out_dir / f"{base}.md"
    n = 2
    while path.exists():
        path = out_dir / f"{base}-{n}.md"
        n += 1
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path
