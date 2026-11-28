"""Run the local Inkling vision runtime and Cube Coach HTTP bridge together."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models" / "inkling-2-mini"
WEIGHTS = "Inkling-2-Mini-UD-Q2_K_XL.gguf"
PROJECTOR = "mmproj-F16.gguf"


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--weights", type=Path, default=MODEL_DIR / WEIGHTS)
    parser.add_argument("--projector", type=Path, default=MODEL_DIR / PROJECTOR)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stdio", action="store_true")
    parser.add_argument("--gpu-layers", default="auto")
    args = parser.parse_args()
    binary = args.runtime or next((MODEL_DIR / "runtime").glob("*/llama-server"), None)
    if binary is None and os.name == "nt":
        binary = next((MODEL_DIR / "runtime").rglob("llama-server.exe"), None)
    if binary is None and shutil.which("llama-server"):
        binary = Path(shutil.which("llama-server"))
    if binary is None or not os.access(binary, os.X_OK):
        parser.error("Install a llama-server that supports Inkling vision, or pass --runtime.")
    for path in (args.weights, args.projector):
        if not path.is_file():
            parser.error(f"Missing Inkling file {path}. See INKLING-JUDGE.md.")
    # Reserve a loopback port for the child runtime so the bridge can use the normal game port.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        runtime_port = listener.getsockname()[1]

    def exit_on_signal(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, exit_on_signal)
    signal.signal(signal.SIGINT, exit_on_signal)
    runtime_key = secrets.token_urlsafe(32)
    with ExitStack() as stack:
        runtime = subprocess.Popen([str(binary), "-m", str(args.weights), "--mmproj", str(args.projector),
                                    "--alias", "inkling-2-mini", "--host", "127.0.0.1",
                                    "--port", str(runtime_port), "-c", "3072", "-np", "1",
                                    "-ngl", args.gpu_layers, "--jinja", "--reasoning", "on",
                                    "--reasoning-effort", "minimal", "--no-reasoning-preserve"],
                                   env={**os.environ, "LLAMA_API_KEY": runtime_key}, stdin=subprocess.DEVNULL,
                                   stdout=sys.stderr)
        stack.callback(stop, runtime)
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 150
        print("Loading Inkling 2 Mini and its vision projector…", file=sys.stderr, flush=True)
        while time.monotonic() < deadline:
            if runtime.poll() is not None:
                raise SystemExit(f"Inkling runtime exited with code {runtime.returncode}.")
            try:
                with opener.open(f"http://127.0.0.1:{runtime_port}/health", timeout=2):
                    break
            except (URLError, TimeoutError):
                time.sleep(0.5)
        else:
            raise SystemExit("Timed out loading Inkling 2 Mini.")
        command = [sys.executable, "-u", str(ROOT / "server.py"),
                   "--inkling-port", str(runtime_port), "--port", str(args.port)]
        if args.stdio:
            command.append("--stdio")
        coach = subprocess.Popen(command, env={**os.environ, "CUBE_COACH_RUNTIME_KEY": runtime_key})
        stack.callback(stop, coach)
        while coach.poll() is None and runtime.poll() is None:
            time.sleep(0.5)
        if runtime.poll() is not None and coach.poll() is None:
            raise SystemExit(f"Inkling runtime exited with code {runtime.returncode}.")
        return coach.returncode


if __name__ == "__main__":
    raise SystemExit(main())
