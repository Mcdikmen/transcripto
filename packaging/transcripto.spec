# PyInstaller spec for the Windows build. Run through packaging/build.ps1.
# Produces dist/Transcripto/Transcripto.exe (one-folder build: starts fast, no temp unpacking).
# NVIDIA libraries are deliberately NOT bundled (~1 GB); the app downloads them on demand.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "transcripto" / "locales"), "transcripto/locales"),
    (str(ROOT / "transcripto" / "assets"), "transcripto/assets"),
]
datas += collect_data_files("faster_whisper")  # Silero VAD model
datas += collect_data_files("soundcard")       # cffi headers for WASAPI
binaries = collect_dynamic_libs("ctranslate2")
binaries += collect_dynamic_libs("soundfile") + collect_data_files("_soundfile_data", include_py_files=False)

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["transcripto.app", "transcripto.cuda_libs", "transcripto.transcriber", "transcripto.writer"],
    excludes=["nvidia", "torch", "matplotlib", "IPython", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Transcripto",
    icon=str(ROOT / "transcripto" / "assets" / "icon.ico"),
    version=str(ROOT / "build" / "version_info.txt"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Transcripto")
