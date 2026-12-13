"""Stage the Inkling runtime for an Apple Silicon Unity build."""
import argparse
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from run_inkling import MODEL_DIR, WEIGHTS, PROJECTOR

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=MODEL_DIR / WEIGHTS)
    parser.add_argument("--projector", type=Path, default=MODEL_DIR / PROJECTOR)
    parser.add_argument("--runtime", type=Path, default=next((MODEL_DIR / "runtime").glob("*/llama-server"), None))
    parser.add_argument("--python-home", type=Path, required=True,
                        help="An Apple Silicon standalone Python 3.12 installation, not a virtual environment")
    args = parser.parse_args()
    python = args.python_home / "bin/python3.12"
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("Run on Apple Silicon macOS.")
    if not python.is_file() or not (args.python_home / "lib/python3.12/encodings").is_dir():
        parser.error("--python-home must contain standalone Python 3.12 and its standard library.")
    if args.runtime is None or not all(path.is_file() for path in (args.runtime, args.weights, args.projector)):
        parser.error("Install the Inkling weights, vision projector and llama-server first.")
    destination = ROOT / "macos-runtime"
    if destination.exists():
        parser.error("Move the current macos-runtime folder aside before staging a replacement.")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".macos-prepare-") as folder:
        staged = Path(folder) / "runtime"
        staged.mkdir()
        shutil.copytree(args.python_home, staged / "python", symlinks=True)
        model = staged / "models/inkling-2-mini"
        runtime = model / "runtime" / "llama"
        runtime.mkdir(parents=True)
        for path in args.runtime.parent.iterdir():
            if path == args.runtime or path.suffix == ".dylib" or path.name in {"LICENSE", "ggml-metal-tuning"}:
                shutil.copy2(path, runtime / ("llama-server" if path == args.runtime else path.name), follow_symlinks=False)
        for source, name in ((args.weights, WEIGHTS), (args.projector, PROJECTOR)):
            subprocess.run(["/bin/cp", "-c", str(source.resolve()), str(model / name)], check=True)
        for name in ("run_inkling.py", "server.py", "inkling_judge.py", "arena_image.py", "pixel_art.py", "maze.py",
                     "protocol.py", "run_metrics.py", "game_config.py", "time_forecast.py", "coach_paths.py",
                     "solstice_art.py", "solstice_worker.py", "map_generation.py", "map_recipe.py"):
            shutil.copy2(ROOT / name, staged / name)
        subprocess.run([str(staged / "python/bin/python3.12"), "-sB", str(staged / "run_inkling.py"), "--help"],
                       cwd=staged, stdout=subprocess.DEVNULL, check=True)
        staged.rename(destination)
    print(f"Staged Inkling at {destination}")


if __name__ == "__main__":
    main()
