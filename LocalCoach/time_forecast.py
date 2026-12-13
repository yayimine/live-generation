"""Compact level geometry and outcome-free prompts for completion-time forecasting."""
import json
import math
from pathlib import Path
from statistics import median
import sys

from coach_paths import DATA
from game_config import configured_level, validate_level
from maze import walls as maze_walls
from run_metrics import reference_distance, xy

HISTORY_SIZE = 6
TARGET_SECONDS = 20
MAX_ROUND_SECONDS = 25


def pack_layout(level):
    def flatten(points):
        return [int(axis) if axis == int(axis) else axis
                for point in sorted(map(xy, points)) for axis in point]
    if seed := level.get("mazeSeed"):
        return {"v": 1, "m": seed}
    return {"v": 1, "g": flatten(level["goals"]), "b": flatten(level.get("obstacles") or [])}


def replay_paths(folders):
    paths = []
    for folder in folders:
        for path in folder.glob("*.json"):
            if not path.name.endswith(".review.json"):
                try:
                    paths.append((path.stat().st_mtime_ns, path))
                except OSError:
                    continue
    return sorted(paths, reverse=True)


def read_runs(folders, limit=None):
    seen = set()
    for _, path in replay_paths(folders):
        try:
            run = json.loads(path.read_text(encoding="utf-8-sig"))
            identifier = run["id"]
            if identifier in seen:
                continue
            summary = compress_run(run)
            validate_level(run["level"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
        seen.add(identifier)
        yield run, summary
        if limit and len(seen) >= limit:
            return


def default_runs():
    unity = (Path.home() / "AppData/LocalLow" if sys.platform == "win32" else
             Path.home() / "Library/Application Support" if sys.platform == "darwin" else
             Path.home() / ".config/unity3d")
    return [DATA / "runs", unity / "DefaultCompany/live generation/Runs"]


def compress_run(run):
    level = run["level"]
    seconds = run["duration"]
    speed = run.get("playerSpeed", 4.5)
    if not math.isfinite(seconds) or not 0 <= seconds <= 120 or not 1 <= speed <= 8:
        raise ValueError("Invalid replay timing or speed.")
    total = len(level["goals"])
    hits = len(run["hits"])
    distance = run.get("distance", 0)
    blocks = len(level.get("obstacles") or [])
    if not (1 <= total <= 8 and 0 <= hits <= total and 0 <= blocks <= 5 and math.isfinite(distance)):
        raise ValueError("Invalid replay counts.")
    return [round(seconds, 1), hits, total, blocks, round(speed, 2), round(distance, 1),
            int(run["completed"] is True and hits == total)]


def recent_history(current, folders):
    history = [facts for run, facts in read_runs(folders, HISTORY_SIZE)
               if current is None or run["id"] != current.get("id")]
    history.reverse()
    if current is not None:
        history.append(compress_run(current))
    return history[-HISTORY_SIZE:]


def validate_history(value):
    if not isinstance(value, list) or len(value) > HISTORY_SIZE:
        raise ValueError("Invalid forecast history.")
    for row in value:
        if not isinstance(row, list) or len(row) != 7 or any(
            type(item) not in (int, float) or not math.isfinite(item) for item in row
        ):
            raise ValueError("Invalid forecast history row.")
    return value


def route_hint(level, speed):
    if seed := level.get("mazeSeed"):
        length = reference_distance([(0, 0), *map(xy, level["goals"])], [], maze_walls(seed))
        return round(length / speed, 1) if length is not None else None
    remaining = sorted(map(xy, level["goals"]))
    route = [(0, 0)]
    while remaining:
        target = min(remaining, key=lambda point: math.dist(route[-1], point))
        route.append(target)
        remaining.remove(target)
    length = reference_distance(route, list(map(xy, level.get("obstacles") or [])))
    return round(length / speed, 1) if length is not None else None


def forecast_prompt(level, speed, history, hint):
    data = {"layout": pack_layout(level), "speed": speed, "directRouteSeconds": hint,
            "history": history[-HISTORY_SIZE:]}
    return (
        'Predict seconds to collect all goals in the pictured, unplayed arena. Cyan is spawn, '
        'yellow goals, gray blocks. Layout g and b are flat x,y pairs. '
        + ('Maze m has six ordered beacons, staggered walls and red moving patrols. '
           'Patrol contacts briefly stun the player. ' if level.get('mazeSeed') else '')
        + 'History oldest first '
        'is [seconds,hits,goals,blocks,speed,distance,cleared]. Incomplete runs are attempts, '
        'not completion times. Start with directRouteSeconds and adjust for past pace. Return only {"t":N}, '
        'whole seconds from 1 to 90.\n' + json.dumps(data, separators=(",", ":"), allow_nan=False)
    )


def validate_forecast(value):
    if not isinstance(value, dict) or set(value) != {"t"} or type(value["t"]) is not int or not 1 <= value["t"] <= 90:
        raise ValueError('Expected exactly {"t":N} with whole seconds from 1 to 90.')
    return value["t"]


def setup_seconds_per_goal(history):
    samples = [max(0, min(2, (elapsed - distance / speed) / goals))
               for elapsed, _, goals, _, speed, distance, cleared in history
               if cleared and goals > 0 and speed > 0 and distance > 0]
    return median(samples) if samples else 0.65


def timed_arrangement(speed, goals, blocks, history):
    """Choose geometry and movement speed together before any model forecast."""
    setup = setup_seconds_per_goal(history)
    counts = list(range(max(1, goals - 2), min(8, goals + 2) + 1))
    best = None
    for index in range(20):
        count = counts[index % len(counts)]
        level = configured_level({
            "layout": "random", "goalCount": count, "obstacleCount": blocks,
            "level": {"title": "Timed arena", "description": "Aim for a 15–25 second clear.",
                      "seconds": MAX_ROUND_SECONDS},
        })
        # Room for cornering and keyboard movement relative to the centerline route.
        moving = (route_hint(level, 1) or 0) * 1.18
        overhead = count * setup
        pace = round(min(8, max(min(speed, 1.5), moving / (TARGET_SECONDS - overhead))), 2)
        expected = moving / pace + overhead
        cost = abs(expected - TARGET_SECONDS) + abs(math.log(pace / speed)) + abs(count - goals) * 0.2
        if best is None or cost < best[0]:
            best = cost, dict(level, playerSpeed=pace), expected
    return validate_level(best[1]), round(best[2])


def next_arrangement(run, history):
    level = run["level"]
    goals = len(level["goals"])
    blocks = len(level.get("obstacles") or [])
    # An early manual exit is not evidence that the route was too hard.
    if run.get("endReason") == "timeout" and not run["completed"]:
        goals = max(1, min(goals, len(run["hits"]) + 1))
        blocks = max(0, blocks - 1)
    return timed_arrangement(run.get("playerSpeed", 4.5), goals, blocks, history)


def apply_timer(level, estimate):
    seconds = min(90, max(15, math.ceil(estimate * 1.5)))
    return validate_level(dict(level, seconds=seconds,
                               description=f"Collect all the yellow goals within {seconds} seconds."))
