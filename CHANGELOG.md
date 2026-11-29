# Changelog

All notable changes to Transcripto are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-11-29

### Added
- Windows installer (`Transcripto-<version>-Setup.exe`) and portable zip; no Python required.
- Settings window: app language, transcripts and recordings folders, delete-audio option,
  speech model and CPU/GPU choice.
- Switch the app language from inside the app, without restarting.
- One-click download of the NVIDIA GPU libraries (cuBLAS/cuDNN) from Settings.
- App icon.
- The speech model downloads in the background on first start.
- The chosen spoken language is remembered.
- `--version` command-line flag.

### Changed
- The meeting name is optional; untitled transcripts are named after the date and time.
- Settings moved to `%APPDATA%\Transcripto\config.toml` (an existing `config.toml` next to the
  source checkout is migrated automatically).

### Fixed
- With an NVIDIA GPU but without the CUDA libraries, transcription failed with
  "cublas64_12.dll is not found" instead of falling back to the CPU.

## [0.1.0] - 2026-11-29

### Added
- First version: microphone + system audio recording, local faster-whisper transcription,
  Markdown output with "Me"/"Others" speakers, echo removal, English and Turkish UI.
