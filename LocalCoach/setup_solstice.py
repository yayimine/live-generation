"""Install the local Solstice art runtime and pinned model files."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import venv

from coach_paths import ROOT, STUDIO_HOME
from solstice_art import PYTHON

SOLSTICE = "ThalisAI/solstice-80m-pixel-art/resolve/54823dae7ae096033f4808983246f2976dd417ce"
PRISM = "ThalisAI/solstice-prism-60m-t5gemma2b/resolve/8b73022a022a68305b189b2d18430c1181b11198"
FILES = {
    "solstice.onnx": f"{SOLSTICE}/onnx/l62-1204/student-20-step/int8_dynamic.onnx",
    "prism.onnx": f"{PRISM}/onnx/model.onnx",
    "tokenizer.json": f"{PRISM}/tokenizer.json",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    base = STUDIO_HOME if sys.platform == "darwin" else ROOT
    parser.add_argument("--model-dir", type=Path, default=base / "models/solstice")
    args = parser.parse_args()
    root = args.model_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if not (root / PYTHON).is_file():
        venv.EnvBuilder(with_pip=True).create(root / ".venv")
    subprocess.run([str(root / PYTHON), "-Im", "pip", "install", "--disable-pip-version-check",
                    "numpy>=1.26,<3", "onnxruntime>=1.20,<2", "tokenizers>=0.21,<1"], check=True)
    for name, path in FILES.items():
        if (root / name).is_file():
            continue
        print(f"Downloading {name}", flush=True)
        with TemporaryDirectory(dir=root) as folder:
            staged = Path(folder) / name
            with urlopen(f"https://huggingface.co/{path}", timeout=60) as response, staged.open("wb") as output:
                shutil.copyfileobj(response, output)
            os.replace(staged, root / name)
    print(f"Solstice is ready at {root}")


if __name__ == "__main__":
    main()
