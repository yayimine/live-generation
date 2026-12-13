"""Local gameplay collection, human labeling, and dataset export."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory, mkdtemp
from coach_paths import DATA, LEGACY_UNITY_RUNS
from protocol import validate_rating, validate_review

RUN_COMPANIONS = (".png", ".review.json", ".visual.review.json")

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def replay_files(folder):
    return (path for path in folder.glob("*.json") if not path.name.endswith(".review.json"))


def import_replays(paths, data=DATA):
    runs = data / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    count, errors = 0, []
    for path in paths:
        try:
            if path.suffix.lower() != ".json" or path.name.lower().endswith(".review.json"):
                raise ValueError("Choose the replay JSON itself.")
            run = read(path)
            required = ("id", "level", "inputs", "hits", "duration", "completed")
            if not isinstance(run, dict) or not all(key in run for key in required):
                raise ValueError("This file is not a Cube Coach replay.")
            destination = runs / path.with_suffix(".json").name
            exists = destination.exists()
            if exists and read(destination) != run:
                raise ValueError("A different run already uses this filename.")
            # Publish the replay after its companion files, without overwriting a library file.
            copies = [(path.with_suffix(suffix), destination.with_suffix(suffix))
                      for suffix in RUN_COMPANIONS]
            if path.parent.parent == data / "recently-deleted":
                labels = data / "labels"
                labels.mkdir(exist_ok=True)
                copies.append((path.parent / "label" / path.name, labels / path.name))
            copies.append((path, destination))
            with TemporaryDirectory(dir=data) as folder:
                temporary = Path(folder) / "copy"
                added = []
                try:
                    for source, target in copies:
                        if source.is_file() and not target.exists():
                            shutil.copy2(source, temporary)
                            target.hardlink_to(temporary)
                            added.append(target)
                            temporary.unlink()
                except OSError:
                    for target in reversed(added):
                        target.unlink()
                    raise
            count += not exists
        except (OSError, ValueError) as error:
            errors.append(f"{path.name}: {error}")
    return count, errors


def archive_replay(path, data=DATA):
    if path.parent != data / "runs" or not path.is_file():
        raise ValueError("Choose an existing run from the library.")
    trash = data / "recently-deleted"
    trash.mkdir(exist_ok=True)
    archive = Path(mkdtemp(prefix=path.stem + "-", dir=trash))
    label = data / "labels" / path.name
    label_folder = archive / "label"
    label_folder.mkdir()
    companions = [path.with_suffix(suffix) for suffix in RUN_COMPANIONS]
    files = [(label, label_folder / label.name)] + [(item, archive / item.name) for item in (*companions, path)]
    moved = []
    try:
        for source, destination in files:
            if source.is_file():
                source.rename(destination)
                moved.append((source, destination))
    except OSError:
        for source, destination in reversed(moved):
            destination.rename(source)
        raise
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="Import Unity replays")
    collect.add_argument("--source", type=Path)
    label = commands.add_parser("label", help="Show a replay and enter its target review")
    label.add_argument("id")
    export = commands.add_parser("export", help="Validate labels and export train/test JSONL")
    commands.add_parser("list", help="List collected runs and label status")
    args = parser.parse_args()
    runs = DATA / "runs"
    labels = DATA / "labels"
    runs.mkdir(parents=True, exist_ok=True)
    labels.mkdir(exist_ok=True)
    if args.command == "collect":
        source = args.source or LEGACY_UNITY_RUNS
        if not source.is_dir():
            parser.error(f"Replay folder missing: {source}. Pass the folder printed by Unity with --source.")
        count, errors = import_replays(replay_files(source))
        print(f"Imported {count} new replays into {runs}")
        if errors:
            parser.error("\n".join(errors))
    elif args.command == "list":
        for path in sorted(replay_files(runs)):
            run = read(path)
            state = "labeled" if (labels / path.name).exists() else "unlabeled"
            print(f"{path.stem} | {len(run['hits'])}/{len(run['level']['goals'])} goals"
                  f" | {run['duration']:.1f}s | {state}")
    elif args.command == "label":
        if Path(args.id).name != args.id:
            parser.error("Use a replay ID from the list command.")
        path = runs / f"{args.id}.json"
        run = read(path)
        print(json.dumps(run, indent=2))
        print("Read the scoring rubric in WINDOWS-TRAINING.md. Enter a review grounded in this run.")
        rating = int(input("Rating (1-10): "))
        review = validate_rating({"rating": rating})
        split = input("Split (train/test) [train]: ").strip() or "train"
        if split not in ("train", "test"):
            parser.error("Choose train or test.")
        session = input("Player/session group (optional): ").strip()
        target = labels / path.name
        if target.exists() and input("Replace existing label? (yes/no): ") != "yes":
            return
        target.write_text(json.dumps(dict(review=review, split=split, group=session), indent=2),
                          encoding="utf-8")
        print(f"Saved {target}")
    elif args.command == "export":
        groups, seen = {}, set()
        datasets = {"train": [], "test": []}
        for path in sorted(labels.glob("*.json")):
            label = read(path)
            run = read(runs / path.name)
            if run["id"] in seen:
                parser.error("Duplicate run ID")
            seen.add(run["id"])
            split, group = label["split"], label.get("group", "")
            if split not in datasets:
                parser.error(f"Invalid split or group in {path}")
            if group and groups.setdefault(group, split) != split:
                parser.error(f"Group {group} appears in both splits.")
            review = validate_review(label["review"])
            datasets[split].append(json.dumps(dict(run=run, review=review), allow_nan=False))
        if not datasets["train"]:
            parser.error("Rate at least one training run before exporting.")
        for split, rows in datasets.items():
            (DATA / f"{split}.jsonl").write_text("".join(row + "\n" for row in rows), encoding="utf-8")
            print(f"{split}: {len(rows)} runs")


if __name__ == "__main__":
    main()
