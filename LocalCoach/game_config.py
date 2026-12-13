"""Load the same versioned arena config used by the Unity player."""
import json
import math
from pathlib import Path
import random

from maze import goals as maze_goals

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "Assets/StreamingAssets/game-config.json"
OBSTACLE_SIZE = 1.4


def point(x, y):
    return {"x": x, "y": y}


def xy(point):
    if not isinstance(point, dict):
        raise ValueError("Expected a point with numeric x and y.")
    pair = point.get("x"), point.get("y")
    if not all(type(value) in (int, float) and math.isfinite(value) for value in pair):
        raise ValueError("Expected a point with finite x and y.")
    return pair


def valid_number(value, minimum, maximum):
    return type(value) in (int, float) and minimum <= value <= maximum


def validate_level(level):
    if not isinstance(level, dict) or any(
        not isinstance(level.get(key), str) or not level[key].strip() for key in ("title", "description")
    ) or not valid_number(level.get("seconds"), 15, 90):
        raise ValueError("Expected a level title and description and a timer from 15 to 90 seconds.")
    seed = level.get("mazeSeed", 0)
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("mazeSeed must be a nonnegative 32-bit integer.")
    goals, blocks = level.get("goals"), level.get("obstacles")
    if blocks is None:
        blocks = []
    if not isinstance(goals, list) or not 1 <= len(goals) <= 8 or not isinstance(blocks, list) or len(blocks) > 5:
        raise ValueError("Fixed layouts require 1–8 goals and 0–5 blocks.")
    goal_points = [xy(goal) for goal in goals]
    if seed and (blocks or len(goals) != 6 or any(
        math.dist(point, xy(expected)) > 0.001 for point, expected in zip(goal_points, maze_goals(seed))
    )):
        raise ValueError("Maze seeds define their own goals and walls.")
    for index, (x, y) in enumerate(goal_points):
        if abs(x) > 8 or abs(y) > 4 or math.hypot(x, y) < 1.3:
            raise ValueError("Goal is outside the playable area or too close to spawn.")
        if any(math.dist((x, y), other) < 1.4 for other in goal_points[:index]):
            raise ValueError("Goals must be at least 1.4 units apart.")
    block_points = [xy(block) for block in blocks]
    for index, (x, y) in enumerate(block_points):
        if abs(x) > 6 or abs(y) > 3 or any(
            abs(x - gx) < 1.45 and abs(y - gy) < 1.45 for gx, gy in [(0, 0), *goal_points]
        ):
            raise ValueError("A block is too close to a goal, spawn, or the arena perimeter.")
        if any(abs(x - bx) < 3 and abs(y - by) < 3 for bx, by in block_points[:index]):
            raise ValueError("Blocks must have open corridors between them.")
    return level


def compact_config(layout):
    if type(layout.get("v")) is not int or layout["v"] != 1:
        raise ValueError("Expected compact level version 1.")

    def points(key):
        coords = layout.get(key, [])
        if not isinstance(coords, list) or len(coords) % 2:
            raise ValueError(f"{key} must contain flat x,y pairs.")
        return [point(x, y) for x, y in zip(coords[::2], coords[1::2])]

    seed = layout.get("m", 0)
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("m must be a nonnegative 32-bit maze seed.")
    return {"version": 1, "layout": "fixed", "playerSpeed": layout.get("p", 4.5),
            "level": {"title": "Compact arena", "description": "Collect all the yellow goals.",
                      "seconds": layout.get("s", 40),
                      "goals": maze_goals(seed) if seed else points("g"),
                      "obstacles": points("b"), "mazeSeed": seed}}


def load_config(path=DEFAULT_CONFIG):
    return parse_config(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def parse_config(config):
    if isinstance(config, dict) and "v" in config:
        config = compact_config(config)
    if not isinstance(config, dict) or type(config.get("version")) is not int or config["version"] != 1:
        raise ValueError("Expected a game config with version 1.")
    if not valid_number(config.get("playerSpeed"), 1, 8):
        raise ValueError("playerSpeed must be 1–8.")
    level = config.get("level")
    if not isinstance(level, dict) or any(
        not isinstance(level.get(key), str) or not level[key].strip() for key in ("title", "description")
    ) or not valid_number(level.get("seconds"), 15, 90):
        raise ValueError("Expected a level title and description and a timer from 15 to 90 seconds.")
    obstacles = config.get("obstacleCount", 0)
    if type(obstacles) is not int or not 0 <= obstacles <= 5:
        raise ValueError("obstacleCount must be an integer from 0 to 5.")
    if config.get("layout") == "random":
        goals = config.get("goalCount")
        if type(goals) is not int or not 1 <= goals <= 8:
            raise ValueError("goalCount must be an integer from 1 to 8.")
    elif config.get("layout") == "fixed":
        validate_level(level)
    elif config.get("layout") != "maze":
        raise ValueError("layout must be fixed, random, or maze.")
    return config


def add_blocks(level, count):
    candidates = [(x, y) for x in range(-6, 7, 3) for y in range(-3, 4, 3)
                  if (x, y) != (0, 0) and all(
                      abs(goal["x"] - x) >= 1.45 or abs(goal["y"] - y) >= 1.45
                      for goal in level["goals"])]
    return dict(level, obstacles=[point(x, y) for x, y in random.sample(candidates, min(count, len(candidates)))])


def configured_level(config):
    level = config["level"]
    if config["layout"] == "fixed":
        return dict(level, obstacles=level.get("obstacles") or [])
    if config["layout"] == "maze":
        seed = random.randrange(1, 2**31)
        return dict(level, mazeSeed=seed, goals=maze_goals(seed), obstacles=[],
                    playerSpeed=config["playerSpeed"])
    candidates = [(x, y) for x in range(-8, 9, 2) for y in range(-4, 5, 2) if x or y]
    goals = [point(x, y) for x, y in random.sample(candidates, config["goalCount"])]
    return add_blocks(dict(level, goals=goals), config.get("obstacleCount", 0))
