"""Entry point: `python -m transcripto` opens the window; flags give a small CLI."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path


def main() -> int:
    # The windowed .exe has no console: give print() somewhere harmless to go and keep the
    # CLI's messages in the log file instead.
    headless = sys.stdout is None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    parser = argparse.ArgumentParser(prog="transcripto", description="Bot-free meeting recorder and transcriber.")
    from . import __version__
    parser.add_argument("--version", action="version", version=f"Transcripto {__version__}")
    parser.add_argument("--download-model", action="store_true", help="download the configured Whisper model and exit")
    parser.add_argument("--transcribe", metavar="AUDIO", type=Path, help="transcribe an existing audio file to Markdown")
    parser.add_argument("--title", default="", help="title for --transcribe")
    parser.add_argument("--language", default=None, help="spoken language for --transcribe (default: from config)")
    args = parser.parse_args()

    if not (args.download_model or args.transcribe):
        from .app import main as gui_main
        gui_main()
        return 0

    from .config import LOG_PATH
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if headless:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handlers = [logging.FileHandler(LOG_PATH, encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
                        if headless else "%(message)s", handlers=handlers)
    for noisy in ("httpx", "httpx2", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    from .config import load_config
    from .transcriber import Transcriber, cuda_available, download

    cfg = load_config()
    if args.download_model:
        print(f"Downloading {cfg.model}…")
        print(f"Saved to {download(cfg.model)}")
        print(f"NVIDIA GPU available: {'yes' if cuda_available() else 'no (CPU will be used)'}")
        return 0

    from .i18n import Translator
    from .writer import write_markdown

    src: Path = args.transcribe
    if not src.is_file():
        print(f"File not found: {src}", file=sys.stderr)
        return 1
    tr = Transcriber(cfg.model, cfg.device, cfg.beam_size)
    started = time.time()
    result = tr.transcribe({"other": src}, args.language or cfg.language,
                           on_progress=lambda p: print(f"\r{int(p * 100):3d}%", end="", flush=True))
    print()
    import soundfile as sf
    path = write_markdown(result, title=args.title or src.stem, started_at=src.stat().st_mtime,
                          duration=sf.info(src).duration, mic_only=False, out_dir=cfg.transcripts_dir,
                          t=Translator(cfg.ui_language))
    print(f"Wrote {path} in {time.time() - started:.1f}s")
    return 0


def run() -> int:
    try:
        return main()
    except SystemExit:
        raise
    except Exception:
        logging.getLogger("transcripto").exception("CLI failed")
        raise


if __name__ == "__main__":
    sys.exit(run())
