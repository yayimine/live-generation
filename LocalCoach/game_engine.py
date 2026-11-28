"""Input-driven Studio simulation with no display dependencies."""
import math
from uuid import uuid4

from game_config import OBSTACLE_SIZE, point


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
        self.reason = None

    def step(self, mask, delta, finish=False):
        if self.reason:
            return
        if not self.inputs or self.inputs[-1]["mask"] != mask:
            self.inputs.append({"time": self.elapsed, "mask": mask, "position": point(self.x, self.y)})
        delta = min(delta, 0.05)
        self.elapsed += delta
        x = bool(mask & 8) - bool(mask & 2)
        y = bool(mask & 1) - bool(mask & 4)
        scale = self.speed * delta / (math.hypot(x, y) or 1)
        next_x = min(8.68, max(-8.68, self.x + x * scale))
        next_y = min(4.68, max(-4.68, self.y + y * scale))
        if self.blocked(next_x, self.y):
            next_x = self.x
        if self.blocked(next_x, next_y):
            next_y = self.y
        self.distance += math.hypot(next_x - self.x, next_y - self.y)
        self.x, self.y = next_x, next_y

        for index, goal in enumerate(self.level["goals"]):
            if index not in self.collected and abs(self.x - goal["x"]) < 0.66 and abs(self.y - goal["y"]) < 0.66:
                self.collected.add(index)
                self.hits.append({"time": self.elapsed, "goal": index})
        if len(self.collected) == len(self.level["goals"]):
            self.reason = "all_goals"
        elif self.elapsed >= self.level["seconds"]:
            self.reason = "timeout"
        elif finish:
            self.reason = "enter"

    def blocked(self, x, y):
        clearance = (0.64 + OBSTACLE_SIZE) / 2
        return any(abs(x - obstacle["x"]) < clearance and abs(y - obstacle["y"]) < clearance
                   for obstacle in self.level.get("obstacles") or [])

    def replay(self):
        return dict(id=self.id, level=self.level, inputs=self.inputs, hits=self.hits,
                    duration=self.elapsed, distance=self.distance, playerSpeed=self.speed, endReason=self.reason,
                    completed=self.reason == "all_goals", finalPosition=point(self.x, self.y))
