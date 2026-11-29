# Transcripto

**Bot-free meeting recorder with free, local transcription to Markdown.**

Transcripto records your microphone and your computer's audio, so it works with Zoom, Teams,
Google Meet, WhatsApp, phone apps and anything else that plays sound. Nothing joins the call
and the other participants see nothing. When you press **Stop**, it transcribes the
recording on your own machine with [Whisper](https://github.com/SYSTRAN/faster-whisper) and
saves a clean `.md` file.

[Türkçe README](README.tr.md)

- **No bot.** It captures audio locally.
- **Free and offline.** Nothing is uploaded; the only download is the model, the first time.
- **Speaker attribution.** Your microphone is labelled *Me*, system audio is labelled *Others*.
- **99 languages.** Auto-detect or pick one. The app itself is in English or Turkish (switch in Settings), and more languages can be added.
- **GPU-accelerated.** Fast on NVIDIA GPUs; falls back to the CPU automatically.
- **Simple installer.** Download one `Setup.exe`; no Python needed.
- **One-click updates.** Transcripto tells you when a new version is out and updates itself.

## Example output

```markdown
# Weekly sync with Acme

- **Date:** 2026-11-29 14:30
- **Duration:** 47 min
- **Language:** en
- **Model:** large-v3-turbo (cuda)
- **Mode:** Microphone + system audio

---

**[00:00:05] Me:** Thanks for joining. Let's start with the proposal.

**[00:00:11] Others:** Sure. We reviewed it and have two questions about the timeline.
```

## Requirements

- Windows 10 or 11 (64-bit)
- About 2 GB of free disk space for the app and the speech model (plus ~2 GB for the optional GPU libraries)
- Optional: an NVIDIA GPU with 4 GB+ VRAM and a recent driver

| Hardware | 1 hour of audio (large-v3-turbo) |
|---|---|
| NVIDIA RTX 2060 / 3060 or better | ~3–6 min |
| Modern 6–8 core CPU only | ~30–60 min |

On a slow machine, pick the `small` or `medium` model in **Settings**.

## Install

1. Download **`Transcripto-<version>-Setup.exe`** from the latest release on the
   [Releases](../../releases/latest) page and run it. No admin rights are needed.
   (Prefer no installer? Use `Transcripto-<version>-portable.zip`, unzip it anywhere and run `Transcripto.exe`.)
2. On first start, Transcripto downloads the speech model (~1.6 GB) in the background.
3. **NVIDIA GPU?** Open **Settings** and click **Download GPU libraries** once (~1 GB) for
   5–10× faster transcription. Without them, Transcripto uses the CPU.

Windows SmartScreen may warn about an unknown publisher because the installer is not code-signed.
Click *More info → Run anyway*.

### Uninstall

Use **Settings → Uninstall…**, the *Uninstall Transcripto* Start menu entry, or Windows
*Settings → Apps*. You will be asked whether to also remove the settings, the downloaded
model and the GPU libraries. Your transcripts are never deleted.

### Run from source

Needs Python 3.11+. Double-click **`setup.bat`**: it creates a virtual environment, installs
dependencies (plus CUDA libraries if an NVIDIA GPU is detected), downloads the model and adds shortcuts.

## Usage

1. Open **Transcripto**.
2. Choose the spoken language. A meeting name is optional: without one, the file is named after the date and time.
3. Click **Start recording**. Tick **Only my voice** to record the microphone only.
4. Click **Stop**. Transcription runs in the background, and you can start the next recording right away.
5. Click **Open transcript**. Transcripts are saved in `Documents\Transcripto\transcripts`
   unless you pick another folder in Settings.

You can also transcribe an existing audio file (wav, flac, ogg, mp3):

```bat
Transcripto.exe --transcribe interview.mp3 --language en
:: from source:
.venv\Scripts\python -m transcripto --transcribe interview.mp3 --language en
```

## Settings

Click **⚙ Settings** to change the app language, the transcripts and recordings folders,
whether audio is deleted after transcription, the speech model, CPU/GPU and update checks. Everything is
stored in `%APPDATA%\Transcripto\config.toml`:

| Key | Default | Meaning |
|---|---|---|
| `transcription.model` | `large-v3-turbo` | `tiny` … `large-v3`; smaller is faster and less accurate |
| `transcription.language` | `auto` | default spoken language (`en`, `tr`, `de`, …) |
| `transcription.device` | `auto` | `cuda`, `cpu` or `auto` |
| `output.transcripts_dir` | `Documents\Transcripto\transcripts` | where `.md` files go |
| `output.recordings_dir` | `Documents\Transcripto\recordings` | temporary audio while transcribing |
| `output.delete_audio_after` | `true` | delete the WAVs once transcribed |
| `ui.language` | `auto` | interface language |
| `updates.check` | `true` | look for a new release on GitHub at startup |

## Updates

At startup Transcripto makes one anonymous request to the GitHub Releases API to see whether
a newer version exists. If so, a banner offers **Update now**: the installer is downloaded,
checked against its SHA-256 checksum, installed silently and Transcripto reopens. Portable
copies get a **Download** button that opens the release page. Turn the check off in Settings.

## Tips

- **Headphones give the cleanest result.** With speakers, the other side's voice leaks into your
  microphone. Transcripto removes these duplicated lines automatically, but headphones are more reliable.
- System audio is captured from the **default output device**. If you switch headphones or
  speakers mid-call, make sure the new one is the Windows default.
- Logs: `Documents\Transcripto\transcripto.log`.

## Privacy and consent

Recording a conversation without the other participants' consent is **illegal in many
countries** (for example under Turkish Penal Code art. 133, in many US states and under the
GDPR). Always tell participants you are taking AI-assisted notes. Transcripto keeps
everything on your computer and deletes the audio after transcription by default, but you are
responsible for how you use it.

Apart from the one-time model download (Hugging Face), the optional GPU libraries (PyPI) and
the update check (GitHub), Transcripto makes no network requests. There is no telemetry.

## Adding a UI language

Copy `transcripto/locales/en.json` to `<code>.json` (for example `de.json`), translate the
values and open a pull request. The app picks it up automatically.

## Building and releasing

```powershell
pip install -r requirements.txt -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

This produces `dist\Transcripto\Transcripto.exe`, a portable zip and, when
[Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed, `dist\Transcripto-<version>-Setup.exe`.

To publish a release: bump `__version__` in `transcripto/__init__.py`, add a section to
`CHANGELOG.md` and push a tag `v<version>`. GitHub Actions builds the installer and attaches
it to the release.

## Roadmap

- End-of-day analysis: a summary of all of the day's meetings, with decisions and action items
- macOS/Linux capture

## License

[MIT](LICENSE)
