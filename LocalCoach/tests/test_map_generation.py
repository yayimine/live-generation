from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from game_config import configured_level, load_config, validate_level
from map_generation import generate_map
from map_recipe import compact, decode, seeded_recipe
from prepare_map_dpo import preference_rows, prepare


class MapGenerationTests(unittest.TestCase):
    def test_seeded_default_supplies_playable_maps_without_a_coach(self):
        self.assertEqual(load_config()["layout"], "inkling")
        for seed in range(40):
            design = decode(seeded_recipe(seed), source="Procedural")
            self.assertEqual(design["source"], "Procedural")
        validate_level(configured_level(load_config()))

    @patch("map_generation.record_preference")
    @patch("map_generation.complete")
    def test_repair_prefers_model_map_and_records_the_invalid_attempt(self, complete, record):
        recipe = seeded_recipe(42)
        invalid = compact(dict(recipe, g=recipe["w"][0].lower() + recipe["g"][1:]))
        complete.side_effect = [invalid, compact(recipe)]
        result = generate_map("A courtyard", 42, 8767)
        self.assertEqual(result["design"]["source"], "Inkling")
        self.assertIn("occupied more than once", complete.call_args.args[0])
        self.assertEqual(record.call_args.args[1:], (compact(recipe), invalid))

    @patch("map_generation.record_preference")
    @patch("map_generation.complete", return_value="no map")
    def test_invalid_responses_still_produce_a_map(self, complete, record):
        result = generate_map("A courtyard", 42, 8767)
        self.assertEqual(result["design"]["source"], "Procedural")
        self.assertEqual(complete.call_count, 2)
        record.assert_called_once()

    @patch("map_generation.record_preference")
    @patch("map_generation.complete")
    def test_overlapping_recipe_preserves_inkling_title_and_first_beacon(self, complete, record):
        recipe = seeded_recipe(18)
        recipe["w"] = recipe["g"][0].upper() + recipe["w"][1:]
        complete.return_value = compact(recipe)
        design = generate_map("A court", 18, 8767)["design"]
        self.assertEqual((design["title"], design["source"]), (recipe["n"], "Inkling (repaired)"))
        self.assertEqual(design["goals"], decode(seeded_recipe(18))["goals"])
        record.assert_called_once()

    def test_dpo_data_keeps_valid_choices_and_held_out_prompts_separate(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            self.assertEqual(prepare(path, 16, 8), (16, 8, 0))
            train = {row["prompt"] for row in preference_rows(path / "train.jsonl")}
            test = {row["prompt"] for row in preference_rows(path / "test.jsonl")}
            self.assertFalse(train & test)
