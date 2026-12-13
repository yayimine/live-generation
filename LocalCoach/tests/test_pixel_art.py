import base64
import unittest

from arena_image import render_arena
from game_engine import Run
from pixel_art import GOAL_CUE, WALL_CUE, cues, generated_tiles, pixels


def level():
    return {"goals": [{"x": 3, "y": 1}], "obstacles": [{"x": 3, "y": -3}],
            "seconds": 25, "visualSeed": 11}


class PixelArtTests(unittest.TestCase):
    def test_near_miss_and_blocked_time_request_both_cues(self):
        run = Run(level(), speed=2)
        for _ in range(30):
            run.step(8, 0.05)
        for _ in range(40):
            run.step(4, 0.05)
        run.step(0, 0, finish=True)
        self.assertEqual(run.replay()["nearMisses"], 1)
        self.assertEqual(cues(run.replay()), GOAL_CUE | WALL_CUE)

    def test_collection_clears_a_near_miss(self):
        run = Run(level(), speed=2)
        for _ in range(30):
            run.step(8, 0.05)
        for _ in range(10):
            run.step(1, 0.05)
        self.assertTrue(run.replay()["completed"])
        self.assertEqual(cues(run.replay()), 0)

    def test_seed_recreates_variants_and_cues_only_change_their_sprite(self):
        plain = pixels(11, 0)
        self.assertEqual(plain, pixels(11, 0))
        self.assertTrue(all(len(sheet) == 32 * 32 * 3 for sheet in plain))
        for style, index in ((GOAL_CUE, 2), (WALL_CUE, 1)):
            styled = pixels(11, style)
            self.assertEqual([i for i in range(4) if plain[i] != styled[i]], [index])
        replay = Run(level()).replay()
        self.assertNotEqual(render_arena(replay), render_arena(replay, pixel_style=True))
        self.assertEqual(cues({}), 0)

    def test_replay_keeps_generated_maze_sprites_and_falls_back_on_bad_art(self):
        replay = Run(dict(level(), mazeSeed=1357)).replay()
        before = render_arena(replay, pixel_style=True)
        tiles = bytes((232, 65, 82, 255)) * 512 + bytes(2048)
        encoded = base64.b64encode(tiles).decode("ascii")
        replay["level"]["art"] = {"seed": 23, "patrol": encoded, "moss": encoded}
        self.assertEqual(generated_tiles(replay["level"]["art"]), [tiles, tiles])
        self.assertNotEqual(render_arena(replay, pixel_style=True), before)
        replay["level"]["art"]["moss"] = "broken"
        self.assertEqual(render_arena(replay, pixel_style=True), before)
