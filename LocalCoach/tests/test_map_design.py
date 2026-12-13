import base64
from copy import deepcopy
import unittest
from unittest.mock import patch

from arena_image import PNG_SIGNATURE
from game_config import configured_level, load_config, parse_config, validate_design
from game_engine import Run
from inkling_judge import request_map_review
from map_recipe import decode, seeded_recipe
from maze import map_walls, patrol_positions
from time_forecast import pack_layout


class MapDesignTests(unittest.TestCase):
    def test_authored_maps_rotate_and_keep_their_geometry_in_replays(self):
        config = dict(load_config(), layout="maze", designs=[decode(seeded_recipe(seed)) for seed in (42, 47)])
        self.assertEqual(config["playerSpeed"], 2.4)
        level = configured_level(config)
        next_level = configured_level(config, level["design"])
        self.assertNotEqual(map_walls(level), map_walls(next_level))
        self.assertNotEqual(level["goals"], next_level["goals"])
        self.assertNotEqual(list(patrol_positions(level, 0)), list(patrol_positions(next_level, 0)))
        clone = parse_config(pack_layout(level))["level"]
        self.assertEqual(clone["design"], level["design"])
        self.assertNotEqual(list(patrol_positions(level, 0)), list(patrol_positions(level, .5)))
        player = Run(level, config["playerSpeed"])
        player.step(8, .05)
        self.assertAlmostEqual(player.x, .12)

    def test_map_validation_rejects_patrols_through_walls(self):
        design = deepcopy(decode(seeded_recipe(42)))
        wall = design["walls"][0]
        x, y = wall["x"] + wall["w"] / 2, wall["y"] + wall["h"] / 2
        design["patrols"][0] = {"a": {"x": x-.4, "y": y}, "b": {"x": x+.4, "y": y}, "speed": 1.2}
        with self.assertRaisesRegex(ValueError, "crosses a wall"):
            validate_design(design)

    @patch("inkling_judge.complete", return_value={"rating": 8, "feedback": "Accent the west gate."})
    def test_visual_judgment_uses_art_and_placement_without_playtest_statistics(self, complete):
        level = configured_level(load_config())
        self.assertEqual(request_map_review(level, 8766)["rating"], 8)
        image, prompt = complete.call_args.args[0]
        self.assertTrue(base64.b64decode(image["image_url"]["url"].split(",", 1)[1]).startswith(PNG_SIGNATURE))
        self.assertIn("patrolLanes", prompt["text"])
        self.assertIn("orderedBeacons", prompt["text"])
        self.assertNotIn("estimatedSeconds", prompt["text"])
