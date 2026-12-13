"""Deterministic maze geometry and patrols shared with Unity's Maze.cs."""
import math
COLUMNS = (-5.25, -1.9, 1.9, 5.25)
PATROLS = (-7.35, -3.55, 3.55, 7.35)


def goals(seed):
    h, v = (-1 if seed & 1 else 1), (-1 if seed & 2 else 1)
    d = 3.55 + ((seed >> 10) & 3) * 0.125
    return [{"x": x * h, "y": y * v} for x, y in
            ((-7.4, -d), (-3.55, d), (0, -d), (3.55, d), (7.4, d), (7.4, -d))]


def walls(seed):
    h, v = (-1 if seed & 1 else 1), (-1 if seed & 2 else 1)
    result = []
    for i, column in enumerate(COLUMNS):
        edge = 1.9 + ((seed >> (2 + 2 * i)) & 3) * 0.25
        top = (v if i % 2 == 0 else -v) > 0
        result.append((column * h - 0.4, -5 if top else -edge, 0.8, 5 + edge))
    return result


def enemy(seed, index, elapsed):
    phase = ((seed >> (12 + index * 4)) & 15) * 0.4
    progress = (elapsed + phase) * (0.88 + index * 0.10) % 13
    return PATROLS[index], min(progress, 13 - progress) - 3.25


def map_walls(level):
    if design := level.get("design"):
        return [tuple(wall[key] for key in ("x", "y", "w", "h")) for wall in design["walls"]]
    return walls(level["mazeSeed"]) if level.get("mazeSeed") else []


def patrol_positions(level, elapsed):
    if design := level.get("design"):
        for lane in design["patrols"]:
            ax, ay = lane["a"]["x"], lane["a"]["y"]
            dx, dy = lane["b"]["x"] - ax, lane["b"]["y"] - ay
            phase = elapsed * lane["speed"] / math.hypot(dx, dy) % 2
            t = min(phase, 2 - phase)
            yield ax + dx * t, ay + dy * t
    elif seed := level.get("mazeSeed"):
        for index in range(len(PATROLS)):
            yield enemy(seed, index, elapsed)


def route_points(seed):
    route = [(0, 0)]
    for goal in goals(seed):
        start, target = route[-1], (goal["x"], goal["y"])
        ordered = sorted(walls(seed), reverse=start[0] > target[0])
        for x, y, width, height in ordered:
            center = x + width / 2
            if min(start[0], target[0]) < center < max(start[0], target[0]):
                opening = y + height + 0.6 if y == -5 else y - 0.6
                direction = 1 if start[0] < target[0] else -1
                route.extend(((center - direction * 0.8, opening),
                              (center + direction * 0.8, opening)))
        route.append(target)
    return route

