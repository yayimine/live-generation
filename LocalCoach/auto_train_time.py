"""Automatically generate completion-time preferences and run Inkling DPO."""
import argparse
from collections import deque
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from arena_image import render_arena
from coach_paths import DATA, ROOT
from game_engine import Run
from run_metrics import CLEARANCE
from time_forecast import (HISTORY_SIZE, compress_run, default_runs, forecast_prompt,
                           pack_layout, read_runs, route_hint)

MOVES = ((0, 1, 1), (-1, 0, 2), (0, -1, 4), (1, 0, 8))


def route_to(start, goals, blocks):
    """Find a route on half-unit cells using the game's collision clearance."""
    queue = deque([start])
    parents = {start: None}
    while queue:
        cell = queue.popleft()
        if cell in goals:
            route = []
            while parents[cell] is not None:
                cell, mask = parents[cell]
                route.append(mask)
            return reversed(route)
        for dx, dy, mask in MOVES:
            x, y = neighbor = (cell[0] + dx, cell[1] + dy)
            if abs(x) > 17 or abs(y) > 9 or neighbor in parents:
                continue
            if any(abs(x / 2 - bx) < CLEARANCE and abs(y / 2 - by) < CLEARANCE for bx, by in blocks):
                continue
            parents[neighbor] = (cell, mask)
            queue.append(neighbor)
    raise ValueError("Synthetic arrangement has no playable route.")


def synthetic_runs(count):
    rng = random.Random(2317)
    candidates = [(x, y) for x in range(-8, 9, 2) for y in range(-4, 5, 2) if x or y]
    blocks = [(x, y) for x in range(-6, 7, 3) for y in range(-3, 4, 3) if x or y]
    for index in range(count):
        goals = rng.sample(candidates, rng.randint(1, 8))
        available = [(x, y) for x, y in blocks if all(abs(gx - x) >= 1.45 or
                     abs(gy - y) >= 1.45 for gx, gy in goals)]
        obstacles = rng.sample(available, rng.randint(0, min(5, len(available))))
        level = {"title": "Simulated arena", "description": "Collect the goals.", "seconds": 90,
                 "goals": [{"x": x, "y": y} for x, y in goals],
                 "obstacles": [{"x": x, "y": y} for x, y in obstacles]}
        game = Run(level, rng.choice([2.5, 3.5, 4.5, 5.5]))
        game.id = f"simulated-{index:05d}"
        hesitation = rng.uniform(0, 2.5)
        while not game.reason:
            for _ in range(round(hesitation * rng.uniform(0.5, 1.5) / 0.05)):
                game.step(0, 0.05)
            targets = {(x * 2, y * 2) for i, (x, y) in enumerate(goals) if i not in game.collected}
            if not targets or game.reason:
                break
            for mask in route_to((round(game.x * 2), round(game.y * 2)), targets, obstacles):
                delta = 0.5 / game.speed
                while delta > 1e-8 and not game.reason:
                    step = min(delta, 0.05)
                    game.step(mask, step)
                    delta -= step
        yield game.replay()


def answer(text):
    return [{"role": "assistant", "content": [{"type": "text", "text": text}]}]


def prepare(folders, output, bootstrap):
    real_runs = list(reversed(list(read_runs(folders))))
    real_clears = sum(facts[-1] for _, facts in real_runs)
    simulated = [(run, compress_run(run)) for run in synthetic_runs(max(0, bootstrap - real_clears))]
    (output / "images").mkdir(parents=True, exist_ok=True)
    datasets = {"train": [], "test": []}
    for source, records in (("simulated", simulated), ("recorded", real_runs)):
        history = deque(maxlen=HISTORY_SIZE)
        for run, facts in records:
            level = run["level"]
            layout = pack_layout(level)
            key = hashlib.sha256(json.dumps(layout, separators=(",", ":")).encode()).hexdigest()
            split = "test" if int(key[:8], 16) % 5 == 0 else "train"
            if facts[-1]:
                speed = run.get("playerSpeed", 4.5)
                expected = min(90, max(1, math.floor(run["duration"] + 0.5)))
                gap = max(2, round(expected * 0.45))
                lower, upper = expected - gap, expected + gap
                wrong = lower if lower >= 1 and (int(key[8], 16) % 2 or upper > 90) else upper
                text = forecast_prompt(level, speed, list(history), route_hint(level, speed))
                image = f"images/{key}.png"
                image_path = output / image
                if not image_path.exists():
                    image_path.write_bytes(render_arena({"level": level, "hits": []}))
                row = {"image": image, "prompt": [{"role": "user", "content": [
                    {"type": "image"}, {"type": "text", "text": text}]}],
                    "chosen": answer(json.dumps({"t": expected}, separators=(",", ":"))),
                    "rejected": answer(json.dumps({"t": wrong}, separators=(",", ":"))),
                    "source": source, "layout_id": key}
                datasets[split].append(row)
                if split == "train" and int(key[9], 16) % 4 == 0:
                    datasets[split].append(dict(row, rejected=answer(f"About {expected} seconds.")))
            if split == "train":
                history.append(facts)
    stats = {"recorded_clears": real_clears, "simulated_runs": len(simulated)}
    for split, rows in datasets.items():
        file = output / f"{split}.jsonl"
        temp = file.with_suffix(".tmp")
        temp.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        temp.replace(file)
        stats[split] = len(rows)
    (output / "report.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats


def cycle(args):
    stats = prepare(args.runs or default_runs(), args.output, args.bootstrap)
    print(json.dumps(stats), flush=True)
    if args.prepare_only:
        return
    if sys.platform == "darwin":
        raise SystemExit("Preferences are ready. This project’s Inkling DPO backend requires NVIDIA CUDA.")
    manifest = args.output / "train.jsonl"
    fingerprint = hashlib.sha256(manifest.read_bytes())
    fingerprint.update(str((args.epochs, args.context, args.max_steps, args.export_gguf)).encode())
    destination = args.adapters / ("time-" + fingerprint.hexdigest()[:16])
    if destination.is_dir():
        print(f"Already trained this dataset at {destination}.", flush=True)
        return
    if not stats["train"]:
        print("Waiting for completed runs.", flush=True)
        return
    args.adapters.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".training-", dir=args.adapters) as folder:
        candidate = Path(folder) / "adapter"
        command = [sys.executable, "-u", str(ROOT / "train_lora.py"), "--dpo", "--data", str(manifest),
                   "--output", str(candidate), "--epochs", str(args.epochs), "--context", str(args.context),
                   "--max-steps", str(args.max_steps)]
        if args.export_gguf:
            command += ["--export-gguf", args.export_gguf]
        subprocess.run(command, check=True)
        candidate.rename(destination)
    print(f"Published trained adapter locally at {destination}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, action="append", help="Replay folder. Repeat to combine sources.")
    parser.add_argument("--output", type=Path, default=DATA / "time-dpo")
    parser.add_argument("--adapters", type=Path, default=ROOT / "adapters")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--watch", action="store_true", help="Train again when preference data changes")
    parser.add_argument("--bootstrap", type=int, default=48, help="Target minimum runs using simulated clears")
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--export-gguf", help="Optional merged export for llama.cpp, e.g. q4_k_m")
    args = parser.parse_args()
    if args.bootstrap < 0:
        parser.error("--bootstrap cannot be negative.")
    while True:
        cycle(args)
        if not args.watch:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
