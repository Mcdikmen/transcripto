"""Small Tkinter window: start/stop recording, then transcribe in the background."""

from __future__ import annotations

import ctypes
import logging
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .config import (DEFAULT_RECORDINGS_DIR, DEFAULT_TRANSCRIPTS_DIR, DEVICES, ICON_PATH, LOG_PATH, MODELS,
                     Config, ensure_dirs, load_config, save_config)
from .i18n import TRANSCRIPTION_LANGUAGES, Translator, available_ui_languages, ui_language_name
from .recorder import Recorder, Recording
from . import updater

log = logging.getLogger(__name__)

PAD = 14
WRAP = 340


@dataclass
class Job:
    recording: Recording
    title: str
    language: str
    mic_only: bool


PREFETCH = None  # queued instead of a Job: make sure the configured model is downloaded


class Worker(threading.Thread):
    """Runs transcription jobs one at a time so recording can continue meanwhile."""

    def __init__(self, cfg: Config, t: Translator, events: queue.Queue):
        super().__init__(name="transcriber", daemon=True)
        self.cfg, self.t, self.events = cfg, t, events
        self.jobs: queue.Queue[Job | None] = queue.Queue()
        self.busy = False
        self._transcriber = None
        self._reload = threading.Event()

    def reload(self) -> None:
        """Model, device or GPU libraries changed: rebuild the model before the next job."""
        self._reload.set()
        self.jobs.put(PREFETCH)

    def run(self) -> None:
        self.jobs.put(PREFETCH)
        while True:
            job = self.jobs.get()
            self.busy = True
            try:
                self._prefetch() if job is PREFETCH else self._process(job)
            except Exception as exc:
                log.exception("Background job failed")
                self.events.put(("error", str(exc)))
            finally:
                self.busy = False

    def _prefetch(self) -> None:
        # Imported lazily: loading CUDA/CTranslate2 takes a few seconds and the window should open instantly.
        from .transcriber import download, is_cached

        if is_cached(self.cfg.model):
            return
        self.events.put(("status", self.t("status_downloading_model")))
        download(self.cfg.model)
        self.events.put(("status", self.t("status_model_ready")))

    def _process(self, job: Job) -> None:
        from .transcriber import Transcriber
        from .writer import write_markdown

        if self._reload.is_set():
            self._reload.clear()
            self._transcriber = None
        if self._transcriber is None:
            self.events.put(("status", self.t("status_loading_model")))
            self._transcriber = Transcriber(self.cfg.model, self.cfg.device, self.cfg.beam_size)
            self._transcriber.load()

        self.events.put(("progress", 0.0))
        result = self._transcriber.transcribe(
            job.recording.tracks, job.language, on_progress=lambda p: self.events.put(("progress", p))
        )
        path = write_markdown(
            result, title=job.title, started_at=job.recording.started_at, duration=job.recording.duration,
            mic_only=job.mic_only, out_dir=self.cfg.transcripts_dir, t=self.t,
        )
        log.info("Wrote %s", path)
        if self.cfg.delete_audio_after:
            shutil.rmtree(job.recording.folder, ignore_errors=True)
        self.events.put(("done", path, bool(result.segments)))


class SettingsDialog(tk.Toplevel):
    def __init__(self, app: App) -> None:
        super().__init__(app.root)
        self.app, self.cfg, t = app, app.cfg, app.t
        self.title(t("settings_title"))
        self.resizable(False, False)
        self.transient(app.root)

        frm = ttk.Frame(self, padding=PAD)
        frm.grid(sticky="nsew")
        frm.columnconfigure(1, weight=1)
        row = 0

        # Interface language
        ttk.Label(frm, text=t("settings_ui_language")).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
        self.ui_codes = ["auto", *available_ui_languages()]
        self.ui_box = ttk.Combobox(frm, state="readonly", width=34, values=[
            t("settings_system_language"), *(ui_language_name(c) for c in self.ui_codes[1:])])
        self.ui_box.current(self.ui_codes.index(self.cfg.ui_language) if self.cfg.ui_language in self.ui_codes else 0)
        self.ui_box.grid(row=row, column=1, columnspan=2, sticky="ew", pady=4)
        row += 1

        # Folders
        self.transcripts_var = tk.StringVar(value=str(self.cfg.transcripts_dir))
        self.recordings_var = tk.StringVar(value=str(self.cfg.recordings_dir))
        for label, var, default in (
                (t("settings_transcripts_dir"), self.transcripts_var, DEFAULT_TRANSCRIPTS_DIR),
                (t("settings_recordings_dir"), self.recordings_var, DEFAULT_RECORDINGS_DIR)):
            ttk.Label(frm, text=label).grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            row += 1
            ttk.Entry(frm, textvariable=var, width=46).grid(row=row, column=0, columnspan=2, sticky="ew")
            btns = ttk.Frame(frm)
            btns.grid(row=row, column=2, sticky="e", padx=(6, 0))
            ttk.Button(btns, text=t("browse"), command=lambda v=var: self._browse(v)).pack(side="left")
            ttk.Button(btns, text=t("reset_default"), command=lambda v=var, d=default: v.set(str(d))).pack(
                side="left", padx=(4, 0))
            row += 1

        self.delete_var = tk.BooleanVar(value=self.cfg.delete_audio_after)
        ttk.Checkbutton(frm, text=t("settings_delete_audio"), variable=self.delete_var).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(8, 4))
        row += 1

        ttk.Separator(frm).grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        row += 1

        # Model and device
        ttk.Label(frm, text=t("settings_model")).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
        self.model_box = ttk.Combobox(frm, state="readonly", width=34, values=MODELS)
        self.model_box.set(self.cfg.model if self.cfg.model in MODELS else "large-v3-turbo")
        self.model_box.grid(row=row, column=1, columnspan=2, sticky="ew", pady=4)
        row += 1
        ttk.Label(frm, text=t("settings_model_hint"), foreground="#777", wraplength=440).grid(
            row=row, column=0, columnspan=3, sticky="w")
        row += 1

        ttk.Label(frm, text=t("settings_device")).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
        self.device_box = ttk.Combobox(frm, state="readonly", width=34,
                                       values=[t(f"device_{d}") for d in DEVICES])
        self.device_box.current(DEVICES.index(self.cfg.device) if self.cfg.device in DEVICES else 0)
        self.device_box.grid(row=row, column=1, columnspan=2, sticky="ew", pady=4)
        row += 1

        # GPU libraries
        gpu = ttk.LabelFrame(frm, text=t("gpu_section"), padding=10)
        gpu.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        gpu.columnconfigure(0, weight=1)
        self.gpu_label = ttk.Label(gpu, wraplength=430)
        self.gpu_label.grid(row=0, column=0, sticky="w")
        self.gpu_btn = ttk.Button(gpu, text=t("gpu_download"), command=app.start_gpu_download)
        self.gpu_progress = ttk.Progressbar(gpu, mode="determinate", maximum=1.0)
        self.refresh_gpu()
        row += 1

        # Updates
        upd = ttk.LabelFrame(frm, text=t("settings_updates"), padding=10)
        upd.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        upd.columnconfigure(0, weight=1)
        self.check_updates_var = tk.BooleanVar(value=self.cfg.check_updates)
        ttk.Checkbutton(upd, text=t("settings_check_updates"), variable=self.check_updates_var).grid(
            row=0, column=0, columnspan=2, sticky="w")
        self.update_label = ttk.Label(upd, wraplength=330)
        self.update_label.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.update_btn = ttk.Button(upd, text=t("update_check_now"), command=lambda: app.check_updates(manual=True))
        self.update_btn.grid(row=1, column=1, sticky="e", pady=(6, 0), padx=(8, 0))
        self.refresh_update()
        row += 1

        # Footer
        foot = ttk.Frame(frm)
        foot.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        ttk.Label(foot, text=t("version", version=__version__), foreground="#777").pack(side="left")
        if updater.uninstaller():
            ttk.Button(foot, text=t("uninstall"), command=app.uninstall).pack(side="left", padx=(10, 0))
        ttk.Button(foot, text=t("cancel"), command=self.destroy).pack(side="right")
        ttk.Button(foot, text=t("save"), command=self._save).pack(side="right", padx=(0, 6))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()
        self.focus_set()

    def refresh_gpu(self) -> None:
        from .cuda_libs import installed, nvidia_gpu_present

        t, state = self.app.t, self.app.gpu_state
        self.gpu_btn.grid_forget()
        self.gpu_progress.grid_forget()
        if state["downloading"]:
            self.gpu_label.config(text=t("gpu_downloading", percent=int(state["progress"] * 100)))
            self.gpu_progress["value"] = state["progress"]
            self.gpu_progress.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        elif state["error"]:
            self.gpu_label.config(text=t("gpu_failed", message=state["error"]))
            self.gpu_btn.grid(row=1, column=0, sticky="w", pady=(6, 0))
        elif installed():
            self.gpu_label.config(text=t("gpu_done") if state["just_installed"] else t("gpu_ready"))
        elif nvidia_gpu_present():
            self.gpu_label.config(text=t("gpu_missing"))
            self.gpu_btn.grid(row=1, column=0, sticky="w", pady=(6, 0))
        else:
            self.gpu_label.config(text=t("gpu_none"))

    def refresh_update(self) -> None:
        text = self.app.update_message or self.app.t("version", version=__version__)
        self.update_label.config(text=text)
        self.update_btn.config(state="disabled" if self.app.update_busy else "normal")

    def _browse(self, var: tk.StringVar) -> None:
        chosen = filedialog.askdirectory(parent=self, initialdir=var.get() or str(Path.home()))
        if chosen:
            var.set(str(Path(chosen)))

    def _save(self) -> None:
        cfg, app = self.cfg, self.app
        transcripts = Path(self.transcripts_var.get().strip() or DEFAULT_TRANSCRIPTS_DIR).expanduser()
        recordings = Path(self.recordings_var.get().strip() or DEFAULT_RECORDINGS_DIR).expanduser()
        try:
            for folder in (transcripts, recordings):
                folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(app.t("settings_title"), app.t("folder_error", message=exc), parent=self)
            return

        ui_language = self.ui_codes[self.ui_box.current()]
        model = self.model_box.get()
        device = DEVICES[self.device_box.current()]
        engine_changed = (model, device) != (cfg.model, cfg.device)
        language_changed = ui_language != cfg.ui_language

        cfg.transcripts_dir, cfg.recordings_dir = transcripts, recordings
        cfg.delete_audio_after = self.delete_var.get()
        cfg.check_updates = self.check_updates_var.get()
        cfg.model, cfg.device, cfg.ui_language = model, device, ui_language
        save_config(cfg)
        log.info("Settings saved")

        app.recorder.recordings_dir = cfg.recordings_dir
        if engine_changed:
            app.worker.reload()
        self.destroy()
        if language_changed:
            app.t.set_language(ui_language)
            app.rebuild()


class App:
    def __init__(self) -> None:
        self.cfg = load_config()
        self.t = Translator(self.cfg.ui_language)
        self.recorder = Recorder(self.cfg.recordings_dir)
        self.events: queue.Queue = queue.Queue()
        self.worker = Worker(self.cfg, self.t, self.events)
        self.last_transcript: Path | None = None
        self.settings: SettingsDialog | None = None
        self.gpu_state = {"downloading": False, "progress": 0.0, "error": "", "just_installed": False}
        self.update_info: updater.UpdateInfo | None = None
        self.update_message = ""   # last update-check result, shown in Settings
        self.update_busy = False   # a check or download is running
        self.updating = False      # installer download in progress: block recording

        self.root = tk.Tk()
        self._set_icon()
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.frame: ttk.Frame | None = None
        self.title_var = tk.StringVar()
        self.mic_only = tk.BooleanVar(value=False)
        self._status_text = ""
        self._build()
        self.worker.start()
        self.root.after(100, self._tick)
        if self.cfg.check_updates:
            self.root.after(3000, self.check_updates)

    def _set_icon(self) -> None:
        if ICON_PATH.is_file():
            try:
                self.root.iconbitmap(default=str(ICON_PATH))  # also applies to dialogs
            except tk.TclError:
                log.warning("Could not set window icon", exc_info=True)

    # ---------- UI ----------
    def _build(self) -> None:
        t = self.t
        self.root.title(t("app_title"))
        frm = ttk.Frame(self.root, padding=PAD)
        frm.grid(sticky="nsew")
        frm.columnconfigure(1, weight=1)
        self.frame = frm

        ttk.Label(frm, text=t("meeting_name")).grid(row=0, column=0, sticky="w", pady=(0, 6), padx=(0, 8))
        ttk.Entry(frm, textvariable=self.title_var, width=32).grid(row=0, column=1, sticky="ew", pady=(0, 6))

        ttk.Label(frm, text=t("transcription_language")).grid(row=1, column=0, sticky="w", pady=(0, 6), padx=(0, 8))
        self.lang_codes = ["auto", *TRANSCRIPTION_LANGUAGES]
        names = [t("language_auto"), *TRANSCRIPTION_LANGUAGES.values()]
        self.lang_box = ttk.Combobox(frm, values=names, state="readonly", width=30)
        default = self.cfg.language if self.cfg.language in self.lang_codes else "auto"
        self.lang_box.current(self.lang_codes.index(default))
        self.lang_box.grid(row=1, column=1, sticky="ew", pady=(0, 6))
        self.lang_box.bind("<<ComboboxSelected>>", self._remember_language)

        self.mic_check = ttk.Checkbutton(frm, text=t("only_my_voice"), variable=self.mic_only)
        self.mic_check.grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 10))

        row = ttk.Frame(frm)
        row.grid(row=3, column=0, columnspan=2, sticky="ew")
        row.columnconfigure(0, weight=1)
        self.rec_btn = ttk.Button(row, text=t("start"), command=self._toggle)
        self.rec_btn.grid(row=0, column=0, sticky="ew", ipady=6)
        self.timer = ttk.Label(row, text="00:00:00", font=("Segoe UI", 14, "bold"), width=9, anchor="e")
        self.timer.grid(row=0, column=1, padx=(10, 0))

        self.progress = ttk.Progressbar(frm, mode="determinate", maximum=1.0)
        self.progress.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 4))
        self.status = ttk.Label(frm, text=self._status_text or t("status_idle"), wraplength=WRAP)
        self.status.grid(row=5, column=0, columnspan=2, sticky="w")

        self.banner = ttk.Frame(frm, padding=(10, 8), style="Banner.TFrame")
        style = ttk.Style(self.root)
        style.configure("Banner.TFrame", background="#ede9fe")
        style.configure("Banner.TLabel", background="#ede9fe", foreground="#4c1d95")
        self.banner_label = ttk.Label(self.banner, style="Banner.TLabel", wraplength=WRAP - 20)
        self.banner_label.grid(row=0, column=0, columnspan=2, sticky="w")
        self.banner_btn = ttk.Button(self.banner, command=self.install_update)
        self.banner_btn.grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Button(self.banner, text=t("update_whats_new"), command=self._open_release_page).grid(
            row=1, column=1, sticky="w", pady=(6, 0), padx=(6, 0))
        self._refresh_banner()

        links = ttk.Frame(frm)
        links.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.open_btn = ttk.Button(links, text=t("open_transcript"), command=self._open_last,
                                   state="normal" if self.last_transcript else "disabled")
        self.open_btn.pack(side="left")
        ttk.Button(links, text=t("open_folder"), command=self._open_folder).pack(side="left", padx=(8, 0))
        self.settings_btn = ttk.Button(links, text=t("settings"), command=self._open_settings)
        self.settings_btn.pack(side="right")

        ttk.Label(frm, text=t("consent_note"), foreground="#777", wraplength=WRAP).grid(
            row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))

        if self.recorder.active:
            self._set_recording_ui(True)

    def rebuild(self) -> None:
        """Re-create the window contents, e.g. after the interface language changed."""
        lang_code = self.lang_codes[self.lang_box.current()]
        progress = self.progress["value"]
        self._status_text = ""  # the old text is in the previous language
        if self.frame is not None:
            self.frame.destroy()
        self._build()
        self.lang_box.current(self.lang_codes.index(lang_code))
        self.progress["value"] = progress

    def _refresh_banner(self) -> None:
        info = self.update_info
        if not info:
            self.banner.grid_forget()
            return
        self.banner_label.config(text=self.t("update_available", version=info.version))
        self.banner_btn.config(
            text=self.t("update_now") if updater.can_self_update() else self.t("update_download"),
            state="disabled" if self.updating or self.recorder.active else "normal")
        self.banner.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))

    def _set_recording_ui(self, recording: bool) -> None:
        self.rec_btn.config(text=self.t("stop") if recording else self.t("start"))
        self.mic_check.config(state="disabled" if recording else "normal")
        self.lang_box.config(state="disabled" if recording else "readonly")
        self.settings_btn.config(state="disabled" if recording else "normal")
        self._refresh_banner()

    # ---------- actions ----------
    def _remember_language(self, _event=None) -> None:
        self.cfg.language = self.lang_codes[self.lang_box.current()]
        try:
            save_config(self.cfg)
        except OSError:
            log.warning("Could not save the spoken-language choice", exc_info=True)

    def _toggle(self) -> None:
        if not self.recorder.active:
            if self.updating:
                return
            if self.settings is not None and self.settings.winfo_exists():
                self.settings.destroy()
            try:
                ensure_dirs(self.cfg)
                self.recorder.start(mic_only=self.mic_only.get())
            except Exception as exc:
                log.exception("Could not start recording")
                self._set_status(self.t("status_error", message=exc))
                return
            self._set_recording_ui(True)
            self._set_status(self.t("status_recording"))
            return

        try:
            recording = self.recorder.stop()
        except Exception as exc:
            log.exception("Recording failed")
            self._set_status(self.t("status_error", message=exc))
            recording = None
        finally:
            self._set_recording_ui(False)
            self.timer.config(text="00:00:00")

        if recording:
            self.worker.jobs.put(Job(
                recording=recording,
                title=self.title_var.get(),
                language=self.lang_codes[self.lang_box.current()],
                mic_only=self.mic_only.get(),
            ))
            waiting = self.worker.jobs.qsize() + (1 if self.worker.busy else 0)
            self._set_status(self.t("status_queued", count=waiting))
            self.title_var.set("")

    def _open_last(self) -> None:
        if self.last_transcript and self.last_transcript.exists():
            os.startfile(self.last_transcript)

    def _open_folder(self) -> None:
        self.cfg.transcripts_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(self.cfg.transcripts_dir)

    def _open_settings(self) -> None:
        if self.settings is not None and self.settings.winfo_exists():
            self.settings.lift()
            return
        self.settings = SettingsDialog(self)

    # ---------- updates ----------
    def check_updates(self, manual: bool = False) -> None:
        if self.update_busy:
            return
        self.update_busy = True
        if manual:
            self.update_message = self.t("update_checking")
            self._refresh_settings_update()

        def run() -> None:
            try:
                self.events.put(("update", updater.check(), manual))
            except Exception as exc:
                log.warning("Update check failed: %s", exc)
                self.events.put(("update_error", str(exc), manual))

        threading.Thread(target=run, name="update-check", daemon=True).start()

    def _open_release_page(self) -> None:
        webbrowser.open(self.update_info.page_url if self.update_info else updater.RELEASES_PAGE)

    def install_update(self) -> None:
        info = self.update_info
        if not info:
            return
        if not updater.can_self_update() or not info.setup_url:
            self._open_release_page()  # portable or source install: let the user download it
            return
        if self.recorder.active or self.worker.busy or any(j is not PREFETCH for j in list(self.worker.jobs.queue)):
            self._set_status(self.t("update_busy"))
            return
        self.updating = self.update_busy = True
        self.rec_btn.config(state="disabled")
        self._refresh_banner()

        def run() -> None:
            try:
                path = updater.download(info, on_progress=lambda p: self.events.put(("update_progress", p)))
                self.events.put(("update_ready", path))
            except Exception as exc:
                log.exception("Update download failed")
                self.events.put(("update_failed", str(exc)))

        threading.Thread(target=run, name="update-download", daemon=True).start()

    def uninstall(self) -> None:
        exe = updater.uninstaller()
        if exe is None:
            return
        parent = self.settings if self.settings is not None and self.settings.winfo_exists() else self.root
        if self.recorder.active or self.worker.busy or any(j is not PREFETCH for j in list(self.worker.jobs.queue)):
            messagebox.showinfo(self.t("uninstall"), self.t("update_busy"), parent=parent)
            return
        if not messagebox.askyesno(self.t("uninstall"), self.t("uninstall_confirm"), parent=parent):
            return
        log.info("Starting uninstaller %s", exe)
        os.startfile(str(exe))  # ShellExecute: lets an all-users install raise its UAC prompt
        self.root.after(300, self.root.destroy)

    def _refresh_settings_update(self) -> None:
        if self.settings is not None and self.settings.winfo_exists():
            self.settings.refresh_update()

    def start_gpu_download(self) -> None:
        if self.gpu_state["downloading"]:
            return
        self.gpu_state.update(downloading=True, progress=0.0, error="", just_installed=False)

        def run() -> None:
            from .cuda_libs import install
            try:
                install(on_progress=lambda p: self.events.put(("gpu", p)))
                self.events.put(("gpu_done",))
            except Exception as exc:
                log.exception("GPU library download failed")
                self.events.put(("gpu_error", str(exc)))

        threading.Thread(target=run, name="cuda-download", daemon=True).start()
        self._refresh_settings_gpu()

    def _refresh_settings_gpu(self) -> None:
        if self.settings is not None and self.settings.winfo_exists():
            self.settings.refresh_gpu()

    def _on_close(self) -> None:
        if self.recorder.active:
            try:
                self.recorder.stop()  # leave the audio on disk; better than losing it
            except Exception:
                log.exception("Stop on close failed")
        if (self.worker.busy or any(j is not PREFETCH for j in list(self.worker.jobs.queue))) \
                and not messagebox.askyesno(self.t("quit_busy_title"), self.t("quit_busy_message")):
            return
        self.root.destroy()

    # ---------- event loop ----------
    def _set_status(self, text: str) -> None:
        self._status_text = text
        self.status.config(text=text)

    def _tick(self) -> None:
        if self.recorder.active:
            s = int(self.recorder.elapsed())
            self.timer.config(text=f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}")
        try:
            while True:
                self._handle(self.events.get_nowait())
        except queue.Empty:
            pass
        self.root.after(200, self._tick)

    def _handle(self, event: tuple) -> None:
        kind = event[0]
        recording_note = f" — {self.t('status_recording')}" if self.recorder.active else ""
        if kind == "status":
            self._set_status(event[1] + recording_note)
        elif kind == "progress":
            self.progress["value"] = event[1]
            self._set_status(self.t("status_transcribing", percent=int(event[1] * 100)) + recording_note)
        elif kind == "done":
            _, path, had_speech = event
            self.last_transcript = path
            self.progress["value"] = 1.0
            self.open_btn.config(state="normal")
            msg = self.t("status_done") if had_speech else self.t("status_no_speech")
            self._set_status(f"{msg} {path.name}{recording_note}")
        elif kind == "error":
            self.progress["value"] = 0
            self._set_status(self.t("status_error", message=event[1]) + recording_note)
        elif kind == "gpu":
            self.gpu_state["progress"] = event[1]
            self._refresh_settings_gpu()
        elif kind == "gpu_done":
            self.gpu_state.update(downloading=False, just_installed=True)
            self.worker.reload()
            self._refresh_settings_gpu()
        elif kind == "gpu_error":
            self.gpu_state.update(downloading=False, error=event[1])
            self._refresh_settings_gpu()
        elif kind == "update":
            _, info, manual = event
            self.update_busy = False
            self.update_info = info
            self.update_message = (self.t("update_available", version=info.version) if info
                                   else self.t("update_latest", version=__version__))
            self._refresh_banner()
            self._refresh_settings_update()
        elif kind == "update_error":
            _, message, manual = event
            self.update_busy = False
            self.update_message = self.t("update_check_failed", message=message)
            self._refresh_settings_update()
        elif kind == "update_progress":
            self.progress["value"] = event[1]
            self._set_status(self.t("update_downloading", percent=int(event[1] * 100)))
        elif kind == "update_ready":
            self._set_status(self.t("update_installing"))
            try:
                updater.launch_installer(event[1])
            except Exception as exc:
                log.exception("Could not start the installer")
                self._handle(("update_failed", str(exc)))
                return
            # Quit so the installer can replace our files; it starts the new version when done.
            self.root.after(500, self.root.destroy)
        elif kind == "update_failed":
            self.updating = self.update_busy = False
            self.progress["value"] = 0
            self.rec_btn.config(state="normal")
            self._set_status(self.t("update_failed", message=event[1]))
            self._refresh_banner()

    def run(self) -> None:
        self.root.mainloop()


def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )
    for noisy in ("httpx", "httpx2", "huggingface_hub", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main() -> None:
    setup_logging()
    log.info("Transcripto %s starting", __version__)
    if sys.platform == "win32":
        # Own taskbar identity, so Windows shows our icon instead of Python's.
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Transcripto.App")
        except Exception:
            pass
    try:
        App().run()
    except Exception:
        logging.exception("Fatal error")
        raise
