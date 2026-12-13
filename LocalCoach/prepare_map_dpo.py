"""Prepare and verify DPO preferences for the compact map protocol."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from coach_paths import DATA
from map_recipe import compact, decode, map_prompt, seeded_recipe

TRAIN_BRIEFS = (
    "Slate Court", "Amethyst Gallery", "Juniper Walk", "Lantern Bastion",
    "Slate Switchback", "Amethyst Outpost", "Juniper Garden", "Lantern Crossing",
)
TEST_BRIEFS = ("Slate Causeway", "Amethyst Arcade", "Juniper Orchard", "Lantern Plaza")


def is_map(answer):
    try:
        decode(json.loads(answer))
    except (ValueError, TypeError):
        return False
    return True


def preference_rows(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (not isinstance(row, dict) or any(not isinstance(row.get(key), str) or not row[key].strip()
                for key in ("prompt", "chosen", "rejected")) or not is_map(row["chosen"]) or is_map(row["rejected"])):
            raise ValueError(f"Expected a valid map and an invalid completion in {path.name}.")
        yield {key: row[key] for key in ("prompt", "chosen", "rejected")}


def synthetic(count, first, briefs):
    for index in range(count):
        seed = first + index
        brief = briefs[index % len(briefs)]
        valid = seeded_recipe(seed, brief)
        rejected = (
            "I can describe a layout, but cannot create a map.",
            compact({key: value for key, value in valid.items() if key != "e"}),
            compact(dict(valid, g=valid["w"][0].lower() + valid["g"][1:])),
            compact(dict(valid, e=valid["e"][:1])),
            compact(dict(valid, w="k" + valid["w"][1:])),
            "Here is your map: " + compact(valid),
            compact(dict(valid, p=3)),
            compact(dict(valid, g=valid["g"][-1] + valid["g"][1:])),
        )[index % 8]
        assert is_map(compact(valid)) and not is_map(rejected)
        yield dict(prompt=map_prompt(brief, seed), chosen=compact(valid), rejected=rejected)


def prepare(output, train, test):
    observed = output / "observed.jsonl"
    captured = list(preference_rows(observed)) if observed.is_file() else []
    training = list(synthetic(train, 1000, TRAIN_BRIEFS)) + captured
    held_out = list(synthetic(test, 1000000, TEST_BRIEFS))
    unique = {(row["prompt"], row["chosen"], row["rejected"]): row for row in training}
    test_prompts = {row["prompt"] for row in held_out}
    training = [row for row in unique.values() if row["prompt"] not in test_prompts]
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as folder:
        for name, rows in (("train.jsonl", training), ("test.jsonl", held_out)):
            path = Path(folder) / name
            path.write_text("".join(compact(row) + "\n" for row in rows), encoding="utf-8")
            path.replace(output / name)
    return len(training), len(held_out), len(captured)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA / "map-dpo")
    parser.add_argument("--train", type=int, default=256)
    parser.add_argument("--test", type=int, default=64)
    args = parser.parse_args()
    if not 1 <= args.train <= 10000 or not 1 <= args.test <= 10000:
        parser.error("Use 1–10,000 training and held-out examples.")
    train, test, observed = prepare(args.output, args.train, args.test)
    print(f"{train} training pairs, {test} held-out pairs, {observed} recorded model attempts in {args.output}")


if __name__ == "__main__":
    main()
