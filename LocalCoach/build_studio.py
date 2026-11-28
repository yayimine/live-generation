"""Package the desktop interface beside the Unity project."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
app = root.parent / "Cube Coach Studio.app"
with tempfile.TemporaryDirectory(prefix=".cube-studio-build-", dir=root.parent) as temp:
    staging = Path(temp)
    dist = staging / "dist"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--windowed", "--name", "Cube Coach Studio", "--osx-bundle-identifier",
        "local.cubecoach.studio", "--distpath", str(dist),
        "--workpath", str(staging / "work"), "--specpath", temp,
        str(root / "studio.py")], cwd=root,
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(staging / "cache")}, check=True)
    built = dist / app.name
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
