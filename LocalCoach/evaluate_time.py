"""Measure completion-time forecasts on held-out layouts."""
import argparse
import json
from pathlib import Path
import subprocess
import time

from coach_paths import DATA, worker_command
from time_forecast import validate_forecast



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", type=Path, default=DATA / "time-dpo/test.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.test.read_text().splitlines() if line.strip()][:args.limit]
    if not rows:
        parser.error("Generate a held-out time dataset first.")
    command = worker_command("run_inkling", "--stdio")
    if args.weights:
        command += ["--weights", str(args.weights)]
    scores = []
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8") as coach:
        try:
            if json.loads(coach.stdout.readline()).get("ready") is not True:
                raise RuntimeError("Inkling did not start.")
            for row in rows:
                data = json.loads(row["prompt"][0]["content"][1]["text"].split("\n", 1)[1])
                expected = validate_forecast(json.loads(row["chosen"][0]["content"][0]["text"]))
                payload = {"targetLayout": dict(data["layout"], p=data["speed"]), "history": data["history"]}
                started = time.monotonic()
                coach.stdin.write(json.dumps(payload) + "\n")
                coach.stdin.flush()
                reply = json.loads(coach.stdout.readline())
                estimate = reply.get("estimatedSeconds")
                scores.append({"layout_id": row["layout_id"], "source": row["source"],
                               "actual": expected, "estimate": estimate, "backend": reply.get("source"),
                               "route_hint": data["directRouteSeconds"],
                               "elapsed": round(time.monotonic() - started, 2), "error": reply.get("error")})
                print(f"{len(scores)}/{len(rows)}: expected {expected}s, got {estimate}s", flush=True)
        finally:
            coach.stdin.close()
    model = [row for row in scores if row["backend"] == "Inkling 2 Mini (image + text)"]
    report = {"runs": scores, "count": len(scores), "model_count": len(model),
              "mean_absolute_error_seconds": (
                  round(sum(abs(row["estimate"] - row["actual"]) for row in model) / len(model), 2)
                  if model else None)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
