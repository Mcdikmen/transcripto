# Contributing to Transcripto

Thanks for helping! Bug reports, translations and pull requests are all welcome.

## Reporting bugs and ideas

- Use the [issue templates](../../issues/new/choose). For bugs, include your Transcripto
  version (Settings window), Windows version, GPU, and the relevant lines from
  `Documents\Transcripto\transcripto.log`.
- **Never attach recordings or transcripts of real meetings.** They contain other people's voices
  and words. A short recording of yourself is fine if it helps reproduce the problem.
- Security problems: see [SECURITY.md](SECURITY.md). Do not open a public issue.

## Development setup

Requirements: Windows 10/11, Python 3.11+, optionally an NVIDIA GPU.

```bat
git clone https://github.com/Mcdikmen/transcripto.git
cd transcripto
setup.bat
.venv\Scripts\python -m transcripto
```

`setup.bat` creates `.venv`, installs `requirements.txt` (plus `requirements-gpu.txt` when an
NVIDIA driver is present) and downloads the model. To build the installer:

```powershell
.venv\Scripts\pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Read [CLAUDE.md](CLAUDE.md) for the architecture and the design decisions that should not be
undone without a good reason (two-track recording, echo removal, CUDA fallback, and so on).

## Pull requests

- Keep each pull request focused on one change and explain *why* in the description.
- Code, comments, docs and commit messages are in English.
- Python 3.11+, type hints, `from __future__ import annotations`. Log with `logging`, never `print`
  inside the app (the windowed build has no console).
- Every user-visible string goes through the `Translator` and must exist in **every** file in
  `transcripto/locales/`. CI checks this.
- Keep dependencies minimal. No telemetry and no network calls beyond the existing ones
  (model download, optional GPU libraries, update check).
- There is no automated test suite yet. Before opening a pull request, please check:
  1. `python -m transcripto --transcribe <sample.wav>` writes a sensible `.md`.
  2. Record ~30 s with audio playing while you speak: both "Me" and "Others" lines appear.
  3. "Only my voice" records only `microphone.wav`.
  4. `transcripto.log` shows no new warnings.

## Adding a UI language

Copy `transcripto/locales/en.json` to `<code>.json` (for example `de.json`), translate the
values (keep the `{placeholders}`), set `language_name` to the language's own name and open a
pull request. The new language then appears in Settings automatically.

## Releases (maintainers)

Bump `__version__` in `transcripto/__init__.py`, add a section to `CHANGELOG.md` and push a tag
`v<version>`. GitHub Actions builds and publishes the installer.
