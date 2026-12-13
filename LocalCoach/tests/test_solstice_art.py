import unittest
from pathlib import Path
from unittest.mock import patch

from inkling_judge import request_art_prompts
from solstice_art import LiveArt


class LiveArtTests(unittest.TestCase):
    @patch("solstice_art.threading.Thread")
    @patch("solstice_art.model_home", return_value=Path("model"))
    def test_poll_starts_one_job_and_returns_only_new_completed_art(self, _, thread):
        art = LiveArt(8766)
        request = {"seed": 11, "mazeSeed": 23, "style": 0}
        self.assertEqual(art.poll(request), {"art": None})
        self.assertEqual(art.poll(dict(request, seed=12)), {"art": None})
        thread.assert_called_once()
        art.running = False
        art.latest = {"seed": 11}
        self.assertEqual(art.poll(request), {"art": {"seed": 11}})
        self.assertEqual(art.poll(dict(request, after=11)), {"art": None})
        thread.assert_called_once()
        art.poll(dict(request, seed=12))
        self.assertEqual(thread.call_count, 2)

    @patch("inkling_judge.complete", return_value={"patrol": "red bat", "moss": "green tufts"})
    def test_art_prompts_receive_maze_and_visual_cues(self, complete):
        self.assertEqual(request_art_prompts(11, 23, 3, 8766), ("red bat", "green tufts"))
        prompt = complete.call_args.args[0]
        self.assertIn("Maze seed 23, art seed 11", prompt)
        self.assertIn("obstacle contacts", prompt)
        self.assertIn("lit beacons", prompt)
        complete.return_value = {"patrol": "red bat", "moss": ""}
        with self.assertRaises(ValueError):
            request_art_prompts(11, 23, 0, 8766)
