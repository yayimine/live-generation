"""Locate project data and launch workers from source or from Studio's app bundle."""
from pathlib import Path
import sys

FROZEN = getattr(sys, "frozen", False)
ROOT = (Path(sys.executable).resolve().parents[3] / "LocalCoach"
        if FROZEN else Path(__file__).resolve().parent)
STUDIO_HOME = Path.home() / "Library/Application Support/Cube Coach Studio"
STUDIO_DATA = STUDIO_HOME / "data"
DATA = STUDIO_DATA if sys.platform == "darwin" and (FROZEN or STUDIO_DATA.is_dir()) else ROOT / "data"


def worker_command(module, *arguments):
    if FROZEN:
        return [sys.executable, "--worker", module, *arguments]
    return [sys.executable, "-Bu", str(ROOT / f"{module}.py"), *arguments]
