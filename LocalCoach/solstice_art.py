"""Coordinate one Inkling-to-Solstice art job at a time on the local coach."""
from collections import deque
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from coach_paths import ROOT, STUDIO_HOME
from inkling_judge import request_art_prompts
from pixel_art import generated_tiles

MODEL_FILES = ("solstice.onnx", "prism.onnx", "tokenizer.json")
PYTHON = Path(".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def model_home():
    shared = STUDIO_HOME / "models/solstice" if sys.platform == "darwin" else ROOT / "models/solstice"
    return next((root for root in (shared, ROOT / "models/solstice")
                 if all((root / name).is_file() for name in (*MODEL_FILES, PYTHON))), None)


class LiveArt:
    def __init__(self, inkling_port):
        self.port = inkling_port
        self.lock = threading.Lock()
        self.latest = None
        self.requested = deque(maxlen=32)
        self.running = False
        self.closed = False
        self.process = None

    def poll(self, request):
        seed, maze, style = (request[key] for key in ("seed", "mazeSeed", "style"))
        if (type(seed) is not int or not 1 <= seed < 2**31 or type(maze) is not int
                or not 1 <= maze < 2**31 or type(style) is not int or not 0 <= style <= 3):
            raise ValueError("Invalid maze art request.")
        root = model_home()
        with self.lock:
            if root is not None and not self.closed and not self.running and seed not in self.requested:
                self.running = True
                self.requested.append(seed)
                threading.Thread(target=self.build, args=(root, seed, maze, style), daemon=True).start()
            latest = self.latest
            return {"art": latest if latest and latest["seed"] != request.get("after") else None}

    def build(self, root, seed, maze, style):
        try:
            prompts = request_art_prompts(seed, maze, style, self.port)
            worker = Path(__file__).with_name("solstice_worker.py")
            with self.lock:
                if self.closed:
                    return
                self.process = process = subprocess.Popen(
                    [str(root / PYTHON), "-IB", str(worker), str(root)], text=True,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
            try:
                stdout, stderr = process.communicate(json.dumps({"seed": seed, "prompts": prompts}), timeout=75)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise
            if process.returncode:
                raise RuntimeError(stderr.strip().splitlines()[-1] if stderr.strip() else "Solstice worker exited.")
            art = json.loads(stdout)
            if generated_tiles(art) is None:
                raise ValueError("Solstice returned invalid sprite data.")
            with self.lock:
                self.latest = dict(art, seed=seed, patrolPrompt=prompts[0], mossPrompt=prompts[1])
            print(f"Solstice art ready for seed {seed}", file=sys.stderr, flush=True)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            print(f"Solstice art unavailable: {error}", file=sys.stderr, flush=True)
        finally:
            with self.lock:
                self.process = None
                self.running = False

    def close(self):
        with self.lock:
            self.closed = True
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
