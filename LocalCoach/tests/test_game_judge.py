import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from arena_image import PNG_SIGNATURE, render_arena
from game_config import configured_level, load_config
from game_engine import Run
from inkling_judge import image_data, judge_prompt, request_rating


class GameJudgeTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "version": 1, "layout": "fixed", "playerSpeed": 2,
            "level": {"title": "Test", "description": "Collect the goal.", "seconds": 30,
                      "goals": [{"x": 5, "y": 0}], "obstacles": [{"x": 3, "y": 0}]},
        }

    def load(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "game.json"
            file.write_text(json.dumps(self.config), encoding="utf-8")
            return load_config(file)

    def test_fixed_config_drives_movement_and_obstacle_collision(self):
        config = self.load()
        run = Run(configured_level(config), config["playerSpeed"])
        for _ in range(40):
            run.step(8, 0.05)
        self.assertAlmostEqual(run.x, 1.9)
        self.assertEqual(run.replay()["playerSpeed"], 2)
        self.assertEqual(run.replay()["level"], self.config["level"])

    def test_config_rejects_goal_inside_obstacle(self):
        self.config["level"]["goals"][0]["x"] = 3
        with self.assertRaisesRegex(ValueError, "too close"):
            self.load()

    def test_judge_accepts_rendered_and_supplied_png_with_run_evidence(self):
        run = Run(configured_level(self.load()))
        run.step(0, 0.05, finish=True)
        replay = run.replay()
        image = image_data(replay, None)
        self.assertEqual(base64.b64decode(image), render_arena(replay))
        self.assertTrue(base64.b64decode(image).startswith(PNG_SIGNATURE))
        self.assertEqual(image_data(replay, image), image)
        with self.assertRaisesRegex(ValueError, "not a PNG"):
            image_data(replay, base64.b64encode(b"not a png").decode())
        prompt = judge_prompt(replay)
        self.assertIn('"completed":false', prompt)
        self.assertIn('"obstacles":[{"x":3,"y":0}]', prompt)

    def test_inkling_rating_and_configured_next_level(self):
        run = Run(configured_level(self.load()))
        run.step(0, 0.05, finish=True)
        with patch("inkling_judge.complete", return_value={
            "rating": 2, "goalCount": 1, "obstacleCount": 0, "seconds": 30,
        }) as complete:
            reply = request_rating(run.replay(), None, 8766, generate_level=True)
        self.assertEqual(reply["rating"], 2)
        self.assertEqual(reply["nextLevel"]["obstacles"], [])
        self.assertEqual(len(reply["nextLevel"]["goals"]), 1)
        complete.assert_called_once()
        self.assertEqual(complete.call_args.args[0][0]["type"], "image_url")

    def test_invalid_level_preserves_inkling_rating(self):
        run = Run(configured_level(self.load()))
        run.step(0, 0.05, finish=True)
        with patch("inkling_judge.complete", return_value={
            "rating": 2, "goalCount": 0, "obstacleCount": 0, "seconds": 30,
        }):
            reply = request_rating(run.replay(), None, 8766, generate_level=True)
        self.assertEqual(reply["rating"], 2)
        self.assertNotIn("nextLevel", reply)

    def test_invalid_joint_reply_retries_for_rating_only(self):
        run = Run(configured_level(self.load()))
        run.step(0, 0.05, finish=True)
        with patch("inkling_judge.complete", side_effect=[ValueError("bad JSON"), {"rating": 2}]) as complete:
            reply = request_rating(run.replay(), None, 8766, generate_level=True)
        self.assertEqual(reply["rating"], 2)
        self.assertNotIn("nextLevel", reply)
        self.assertEqual(complete.call_count, 2)


if __name__ == "__main__":
    unittest.main()
