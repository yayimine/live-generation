"""Package the desktop interface beside the Unity project."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=root.parent / "Cube Coach Studio.app")
app = parser.parse_args().output.resolve()
with tempfile.TemporaryDirectory(prefix=".cube-studio-build-", dir=root.parent) as temp:
    staging = Path(temp)
    dist = staging / "dist"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed", "--name", "Cube Coach Studio", "--osx-bundle-identifier",
        "local.cubecoach.studio", "--distpath", str(dist),
        "--add-data", f"{root.parent / 'Assets/StreamingAssets/game-config.json'}:.",
        "--add-data", f"{root / 'solstice_worker.py'}:.",
        "--workpath", str(staging / "work"), "--specpath", temp,
        str(root / "studio.py")], cwd=root,
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(staging / "cache")}, check=True)
    built = dist / "Cube Coach Studio.app"
    info_path = built / "Contents/Info.plist"
    with info_path.open("rb") as file:
        info = plistlib.load(file)
    info["NSDocumentsFolderUsageDescription"] = (
        "Cube Coach Studio uses Documents when you import a replay or choose a project file stored there."
    )
    with info_path.open("wb") as file:
        plistlib.dump(info, file)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(built)], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(built)], check=True)
    backup = staging / "previous.app"
    if app.exists():
        app.rename(backup)
    try:
        built.rename(app)
    except OSError:
        if backup.exists():
            backup.rename(app)
        raise
print("Built", app)
