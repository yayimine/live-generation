"""Input-driven Studio simulation with no display dependencies."""
import math
from uuid import uuid4

from game_config import OBSTACLE_SIZE, point
from maze import map_walls, patrol_positions


class Run:
    """Mirrors Unity RunSession's movement, contacts, and replay fields."""

    def __init__(self, level, speed=4.5):
        self.speed = speed
        self.level = level
        self.id = uuid4().hex
        self.x = self.y = self.elapsed = self.distance = 0.0
        self.inputs = []
        self.hits = []
        self.collected = set()
        self.approached = set()
        self.blocked_seconds = 0.0
        self.reason = None
        self.maze_seed = level.get("mazeSeed", 0)
        self.walls = map_walls(level)
        self.enemy_hits = 0
        self.stunned_until = self.protected_until = 0.0

    def enemies(self):
        return list(patrol_positions(self.level, self.elapsed))

    def step(self, mask, delta, finish=False):
        if self.reason:
            return
        if not self.inputs or self.inputs[-1]["mask"] != mask:
            self.inputs.append({"time": self.elapsed, "mask": mask, "position": point(self.x, self.y)})
        frame_time = min(delta, self.level["seconds"] - self.elapsed)
        self.elapsed += frame_time
        delta = min(frame_time, 0.05)
        x = bool(mask & 8) - bool(mask & 2)
        y = bool(mask & 1) - bool(mask & 4)
        if self.elapsed < self.stunned_until:
            x = y = 0
        scale = self.speed * delta / (math.hypot(x, y) or 1)
        next_x = min(8.68, max(-8.68, self.x + x * scale))
        next_y = min(4.68, max(-4.68, self.y + y * scale))
        blocked_x = self.blocked(next_x, self.y)
        if blocked_x:
            next_x = self.x
        blocked_y = self.blocked(next_x, next_y)
        if blocked_y:
            next_y = self.y
        if (x or y) and (blocked_x or blocked_y):
            self.blocked_seconds += delta
        self.distance += math.hypot(next_x - self.x, next_y - self.y)
        self.x, self.y = next_x, next_y

        if self.elapsed >= self.protected_until and any(
            max(abs(self.x - x), abs(self.y - y)) < 0.63 for x, y in self.enemies()
        ):
            self.enemy_hits += 1
            self.x = self.y = 0.0
            self.inputs.append({"time": self.elapsed, "mask": mask, "position": point(0, 0)})
            self.stunned_until = self.elapsed + 0.35
            self.protected_until = self.elapsed + 1.8
        next_goal = len(self.hits)
        for index, goal in enumerate(self.level["goals"]):
            if self.maze_seed and index != next_goal:
                continue
            proximity = max(abs(self.x - goal["x"]), abs(self.y - goal["y"]))
            if proximity < 1.05:
                self.approached.add(index)
            if index not in self.collected and proximity < 0.66:
                self.collected.add(index)
                self.hits.append({"time": self.elapsed, "goal": index})
        if len(self.collected) == len(self.level["goals"]):
            self.reason = "all_goals"
        elif self.elapsed >= self.level["seconds"]:
            self.reason = "timeout"
        elif finish:
            self.reason = "enter"

    def blocked(self, x, y):
        if any(left - 0.32 < x < left + width + 0.32 and bottom - 0.32 < y < bottom + height + 0.32
               for left, bottom, width, height in self.walls):
            return True
        clearance = (0.64 + OBSTACLE_SIZE) / 2
        return any(abs(x - obstacle["x"]) < clearance and abs(y - obstacle["y"]) < clearance
                   for obstacle in self.level.get("obstacles") or [])

    def replay(self):
        return dict(id=self.id, level=self.level, inputs=self.inputs, hits=self.hits,
                    duration=self.elapsed, distance=self.distance, playerSpeed=self.speed, endReason=self.reason,
                    completed=self.reason == "all_goals", finalPosition=point(self.x, self.y),
                    nearMisses=len(self.approached - self.collected), blockedSeconds=self.blocked_seconds,
                    enemyHits=self.enemy_hits)
