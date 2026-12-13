"""Locate project data and launch workers from source or from Studio's app bundle."""
from pathlib import Path
import sys

FROZEN = getattr(sys, "frozen", False)
ROOT = (Path(sys.executable).resolve().parents[3] / "LocalCoach"
        if FROZEN else Path(__file__).resolve().parent)
STUDIO_HOME = Path.home() / "Library/Application Support/Cube Coach Studio"
STUDIO_DATA = STUDIO_HOME / "data"
DATA = STUDIO_DATA if sys.platform == "darwin" else ROOT / "data"
LEGACY_UNITY_RUNS = (Path.home() / "AppData/LocalLow" if sys.platform == "win32" else
                     Path.home() / "Library/Application Support" if sys.platform == "darwin" else
                     Path.home() / ".config/unity3d") / "DefaultCompany/live generation/Runs"


def worker_command(module, *arguments):
    if FROZEN:
        return [sys.executable, "--worker", module, *arguments]
    return [sys.executable, "-Bu", str(ROOT / f"{module}.py"), *arguments]
