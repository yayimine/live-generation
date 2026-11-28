"""Produce deterministic, synthetic multimodal DPO examples for the game judge."""
import argparse
import json
from pathlib import Path

from arena_image import render_arena
from game_config import point, validate_level
from game_engine import Run
from inkling_judge import judge_prompt

# Each pair is two competing judge answers to the same run and frame.
# These manually specified preferences illustrate the rubric, not model-generated labels.
CASES = (
    ("win-direct", [(3, 0)], [], [(8, 30)], 10, 3),
    ("win-turn", [(3, 0), (3, 3)], [], [(8, 13), (1, 28)], 10, 5),
    ("win-block-detour", [(6, 0)], [(3, 0)], [(1, 6), (8, 27), (4, 10)], 9, 4),
    ("win-slow", [(3, 0)], [], [(0, 410), (8, 30)], 9, 10),
    ("loss-no-movement", [(3, 0)], [], [(0, 810)], 1, 7),
    ("loss-early-exit", [(-3, 0)], [], [(8, 8)], 1, 6),
    ("loss-partial", [(3, 0), (-3, 2), (3, -3)], [], [(8, 13)], 3, 9),
    ("loss-blocked", [(6, 0)], [(3, 0)], [(8, 810)], 1, 8),
)


def completion(rating):
    return [{"role": "assistant", "content": [
        {"type": "text", "text": json.dumps({"rating": rating}, separators=(",", ":"))}
    ]}]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "examples/inkling-dpo")
    args = parser.parse_args()
    out = args.output
    for dirname in ("images", "replays"):
        (out / dirname).mkdir(parents=True, exist_ok=True)
    rows = []
    for name, goals, blocks, actions, chosen, rejected in CASES:
        level = validate_level(dict(title=name, description="Collect every yellow goal.", seconds=40,
            goals=[point(*p) for p in goals], obstacles=[point(*p) for p in blocks]))
        session = Run(level)
        session.id = name
        for mask, steps in actions:
            for _ in range(steps):
                session.step(mask, 0.05)
        session.step(0, 0, finish=True)
        run = session.replay()
        assert run["completed"] == name.startswith("win-"), name
        image = f"images/{name}.png"
        (out / image).write_bytes(render_arena(run))
        (out / "replays" / f"{name}.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
        rows.append({
            "image": image,
            "prompt": [{"role": "user", "content": [{"type": "image"},
                        {"type": "text", "text": judge_prompt(run)}]}],
            "chosen": completion(chosen),
            "rejected": completion(rejected),
        })
    (out / "preferences.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    print(f"Wrote {len(rows)} preference pairs to {out}")


if __name__ == "__main__":
    main()
