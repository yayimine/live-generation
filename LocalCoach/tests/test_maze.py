import math
import unittest
from unittest.mock import patch

from arena_image import render_arena
from game_config import load_config, parse_config
from game_engine import Run
from inkling_judge import request_forecast
from maze import route_points
from run_metrics import summarize
from time_forecast import pack_layout, route_hint


class MazeTests(unittest.TestCase):
    def test_seed_and_timer_survive_forecast(self):
        config = parse_config({"v": 1, "m": 1357, "p": 1.35, "s": 60})
        level = config["level"]
        self.assertEqual(load_config()["layout"], "inkling")
        self.assertEqual(pack_layout(level), {"v": 1, "m": 1357})
        self.assertGreater(route_hint(level, 1.35), 45)
        self.assertTrue(render_arena({"level": level, "hits": []}).startswith(b"\x89PNG"))
        with patch("inkling_judge.complete", return_value={"t": 55}):
            result = request_forecast(level, 1.35, [], 8766, timed=True)
        self.assertEqual(result["nextLevel"]["seconds"], 60)
        self.assertEqual(result["compactLevel"]["m"], 1357)
        with self.assertRaises(ValueError):
            parse_config({"v": 1, "m": 1357, "b": [0, -3], "s": 60})

    def test_clock_counts_hitch_without_advancing_player_through_it(self):
        run = Run(parse_config({"v": 1, "m": 1357, "s": 60})["level"], 1.35)
        run.step(8, 2.5)
        self.assertAlmostEqual(run.elapsed, 2.5)
        self.assertAlmostEqual(run.x, 1.35 * 0.05)
        run.step(0, 100)
        self.assertEqual((run.elapsed, run.reason), (60, "timeout"))

    def test_replay_reference_route_goes_around_walls(self):
        level = parse_config({"v": 1, "m": 1357, "s": 60})["level"]
        run = Run(level, 1.35).replay()
        run.update(hits=[{"goal": i} for i in range(6)], distance=68, duration=55, completed=True)
        stats = summarize(run)
        self.assertGreater(stats["reference_goal_center_units"], 60)
        self.assertAlmostEqual(stats["reference_goal_center_units"] / 1.35, route_hint(level, 1.35), places=1)

    def test_later_beacons_wait_and_patrol_hit_stuns(self):
        run = Run(parse_config({"v": 1, "m": 4, "s": 60})["level"], 1.35)
        later_goal = run.level["goals"][2]
        run.x, run.y = later_goal["x"], later_goal["y"]
        run.step(0, 0)
        self.assertEqual(run.hits, [])
        self.assertTrue(run.blocked(-5.25, 0))
        enemy_x, enemy_y = run.enemies()[0]
        run.x, run.y = enemy_x, enemy_y
        run.step(0, 0)
        run.step(8, .05)
        self.assertEqual((run.x, run.y), (enemy_x, enemy_y))
        self.assertEqual(run.replay()["enemyHits"], 1)

    def test_generated_routes_clear_close_to_one_minute(self):
        for seed in (1, 53, 65557, 1357):
            with self.subTest(seed=seed):
                run = Run(parse_config({"v": 1, "m": seed, "s": 60})["level"], 1.35)
                for x, y in route_points(seed)[1:]:
                    while not run.reason and math.dist((x, y), (run.x, run.y)) > .10:
                        dx, dy = x - run.x, y - run.y
                        horizontal = 8 if dx > .055 else 2 if dx < -.055 else 0
                        vertical = 1 if dy > .055 else 4 if dy < -.055 else 0
                        run.step(horizontal | vertical, .025)
                self.assertEqual(run.reason, "all_goals")
                self.assertEqual([hit["goal"] for hit in run.hits], list(range(6)))
                self.assertTrue(48 <= run.elapsed <= 60)
