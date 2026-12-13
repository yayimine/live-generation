"""Load the same versioned arena config used by the Unity player."""
import json
import math
from pathlib import Path
import random

from maze import goals as maze_goals, map_walls
from map_recipe import decode, seeded_recipe
from run_metrics import crosses_rectangle, reference_distance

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
    design = level.get("design")
    if design:
        if not isinstance(design, dict) or not seed or blocks or design.get("goals") != goals:
            raise ValueError("An authored map must use its own ordered beacons and walls.")
        validate_design(design)
    elif seed and (blocks or len(goals) != 6 or any(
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
    design = validate_design(layout["design"]) if "design" in layout else None
    return {"version": 1, "layout": "fixed", "playerSpeed": layout.get("p", 4.5),
            "level": {"title": "Compact arena", "description": "Collect all the yellow goals.",
                      "seconds": layout.get("s", 40),
                      "goals": design["goals"] if design else maze_goals(seed) if seed else points("g"),
                      "obstacles": points("b"), "mazeSeed": seed, **({"design": design} if design else {})}}


def validate_design(design):
    if not isinstance(design, dict) or not isinstance(design.get("title"), str) or not design["title"].strip():
        raise ValueError("Name the map before playtesting it.")
    if type(design.get("palette")) is not int or not 0 <= design["palette"] <= 2:
        raise ValueError("Choose one of the three map palettes.")
    walls, patrols, goals = (design.get(key) for key in ("walls", "patrols", "goals"))
    if not (isinstance(walls, list) and len(walls) <= 24 and isinstance(patrols, list) and len(patrols) <= 12
            and isinstance(goals, list) and 1 <= len(goals) <= 8):
        raise ValueError("Use up to 24 walls, 12 patrols, and 1–8 ordered beacons.")
    for wall in walls:
        if not isinstance(wall, dict) or any(not valid_number(wall.get(key), -18, 18) for key in ("x", "y", "w", "h")):
            raise ValueError("Invalid wall coordinates.")
        x, y, w, h = (wall[key] for key in ("x", "y", "w", "h"))
        if not (w >= .5 and h >= .5 and -9 <= x < x + w <= 9 and -5 <= y < y + h <= 5):
            raise ValueError("Keep walls inside the map and at least half a unit thick.")
    rectangles = map_walls({"design": design})
    for lane in patrols:
        if not isinstance(lane, dict):
            raise ValueError("Invalid patrol route.")
        start, end = xy(lane.get("a")), xy(lane.get("b"))
        if (not valid_number(lane.get("speed"), .1, 3) or math.dist(start, end) < .5 or
                any(abs(x) > 8.6 or abs(y) > 4.6 for x, y in (start, end))):
            raise ValueError("Keep patrol routes inside the map and at least half a unit long.")
        if any(crosses_rectangle(start, end, (x-.37, y-.37, x+w+.37, y+h+.37)) for x, y, w, h in rectangles):
            raise ValueError("A patrol crosses a wall. Move its route into open space.")
    route = [(0, 0), *map(xy, goals)]
    if any(abs(x) > 8 or abs(y) > 4 or math.hypot(x, y) < 1.3 or
           any(math.dist((x, y), other) < 1.4 for other in route[1:index])
           for index, (x, y) in enumerate(route[1:], 1)):
        raise ValueError("Space beacons apart, away from spawn and the outer edge.")
    if reference_distance(route, [], rectangles) is None:
        raise ValueError("A wall blocks spawn or makes a beacon unreachable.")
    return design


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
    elif config.get("layout") not in ("maze", "inkling"):
        raise ValueError("layout must be fixed, random, maze, or inkling.")
    if "designs" in config:
        if config["layout"] != "maze" or not isinstance(config["designs"], list) or not config["designs"]:
            raise ValueError("Authored designs require the maze layout.")
        for design in config["designs"]:
            validate_design(design)
    return config


def add_blocks(level, count):
    candidates = [(x, y) for x in range(-6, 7, 3) for y in range(-3, 4, 3)
                  if (x, y) != (0, 0) and all(
                      abs(goal["x"] - x) >= 1.45 or abs(goal["y"] - y) >= 1.45
                      for goal in level["goals"])]
    return dict(level, obstacles=[point(x, y) for x, y in random.sample(candidates, min(count, len(candidates)))])


def configured_level(config, previous=None):
    level = config["level"]
    if config["layout"] == "fixed":
        return dict(level, obstacles=level.get("obstacles") or [])
    if config["layout"] == "inkling":
        seed = random.randrange(1, 2**31)
        return generated_level(config, decode(seeded_recipe(seed), source="Procedural"), seed)
    if config["layout"] == "maze":
        seed = random.randrange(1, 2**31)
        if designs := config.get("designs"):
            index = next((i + 1 for i, design in enumerate(designs) if design == previous), 0)
            design = designs[index % len(designs)]
            return dict(level, title=design["title"], mazeSeed=seed, design=design, goals=design["goals"],
                        obstacles=[], playerSpeed=config["playerSpeed"])
        return dict(level, mazeSeed=seed, goals=maze_goals(seed), obstacles=[],
                    playerSpeed=config["playerSpeed"])
    candidates = [(x, y) for x in range(-8, 9, 2) for y in range(-4, 5, 2) if x or y]
    goals = [point(x, y) for x, y in random.sample(candidates, config["goalCount"])]
    return add_blocks(dict(level, goals=goals), config.get("obstacleCount", 0))


def generated_level(config, design, seed):
    return dict(config["level"], title=design["title"], mazeSeed=seed, design=design,
                goals=design["goals"], obstacles=[], playerSpeed=config["playerSpeed"])
