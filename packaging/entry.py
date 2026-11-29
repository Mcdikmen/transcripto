"""PyInstaller entry point: same behaviour as `python -m transcripto`."""
import sys

from transcripto.__main__ import run

sys.exit(run())
