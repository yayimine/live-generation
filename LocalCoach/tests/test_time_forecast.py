import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from auto_train_time import cycle, prepare, synthetic_runs
from game_config import parse_config
from inkling_judge import predict_seconds, request_forecast
from protocol import validate_review
from time_forecast import (compress_run, forecast_prompt, next_arrangement, pack_layout,
                           recent_history, timed_arrangement, validate_forecast)


class TimeForecastTests(unittest.TestCase):
    def setUp(self):
        predict_seconds.cache_clear()
        self.addCleanup(predict_seconds.cache_clear)

    def test_repeated_forecast_reuses_valid_model_answer(self):
        run, = synthetic_runs(1)
        with patch("inkling_judge.complete", return_value={"t": 12}) as model:
            for _ in range(2):
                reply = request_forecast(run["level"], run["playerSpeed"], [], 8766)
                self.assertEqual(reply["estimatedSeconds"], 12)
            model.assert_called_once()

    def test_compact_roundtrip_and_validation(self):
        compact = {"v": 1, "g": [-6, 2, 4, 2], "b": [-3, 0], "p": 4, "s": 21}
        config = parse_config(compact)
        self.assertEqual({"v": 1, "g": compact["g"], "b": compact["b"]}, pack_layout(config["level"]))
        self.assertEqual((4, 21), (config["playerSpeed"], config["level"]["seconds"]))
        for invalid in ({"g": [3]}, {"g": [0, 0]}, {"v": 2}):
            with self.assertRaises(ValueError):
                parse_config(dict(compact, **invalid))

    def test_forecast_uses_only_target_and_compressed_history(self):
        run, = synthetic_runs(1)
        history = [compress_run(run)]
        with patch("inkling_judge.complete", return_value={"t": 20}) as model:
            reply = validate_review(request_forecast(run["level"], run["playerSpeed"], history, 8766))
        self.assertEqual(reply["estimatedSeconds"], 20)
        self.assertEqual(reply["nextLevel"]["seconds"], 30)
        self.assertNotIn("rating", reply)
        messages = model.call_args.args[0]
        self.assertEqual(messages[0]["type"], "image_url")
        evidence = json.loads(messages[1]["text"].split("\n", 1)[1])
        self.assertEqual(evidence["layout"], pack_layout(run["level"]))
        self.assertEqual(evidence["history"], history)

    def test_invalid_response_is_labeled_route_estimate(self):
        run, = synthetic_runs(1)
        with patch("inkling_judge.complete", return_value={"t": True}):
            reply = request_forecast(run["level"], run["playerSpeed"], [], 8766)
        self.assertEqual(reply["source"], "Route estimate")
        with self.assertRaises(ValueError):
            validate_forecast({"t": 12, "rating": 8})

    def test_short_round_uses_planned_speed_and_caps_the_timer(self):
        level, estimate = timed_arrangement(2.8, 7, 4, [])
        self.assertTrue(15 <= estimate <= 25)
        self.assertTrue(1 <= level["playerSpeed"] <= 8)
        with patch("inkling_judge.complete", return_value={"t": 31}):
            reply = request_forecast(level, level["playerSpeed"], [], 8766, timed=True)
        self.assertEqual(reply["estimatedSeconds"], 31)
        self.assertEqual(reply["nextLevel"]["seconds"], 25)
        self.assertEqual(reply["nextLevel"]["goals"], level["goals"])
        self.assertEqual(reply["compactLevel"]["p"], level["playerSpeed"])

    def test_timeout_eases_the_following_arena(self):
        run, = synthetic_runs(1)
        run = dict(run, completed=False, endReason="timeout", hits=[])
        run["level"]["obstacles"] = [{"x": 3, "y": 0}]
        next_level, _ = next_arrangement(run, [compress_run(run)])
        self.assertLessEqual(len(next_level["goals"]), 3)
        self.assertEqual(next_level["obstacles"], [])

    def test_history_is_bounded_and_current_run_is_not_duplicated(self):
        runs = list(synthetic_runs(12))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for run in runs:
                (root / f"{run['id']}.json").write_text(json.dumps(run))
            history = recent_history(runs[-1], [root])
        self.assertEqual(len(history), 6)
        self.assertEqual(history[-1], compress_run(runs[-1]))

    def test_generated_dpo_dataset_has_disjoint_layouts_and_time_targets(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            prepare([], root, 30)
            train, test = ([json.loads(line) for line in (root / f"{split}.jsonl").read_text().splitlines()]
                           for split in ("train", "test"))
            self.assertTrue(train and test)
            self.assertFalse({row["layout_id"] for row in train} & {row["layout_id"] for row in test})
            for row in train + test:
                chosen = row["chosen"][0]["content"][0]["text"]
                self.assertGreater(validate_forecast(json.loads(chosen)), 0)
                self.assertNotEqual(row["chosen"], row["rejected"])
                self.assertTrue((root / row["image"]).is_file())
                self.assertIn('Return only {"t":N}', row["prompt"][0]["content"][1]["text"])

    def test_automatic_worker_runs_dpo_once_per_dataset(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            args = SimpleNamespace(runs=[root / "runs"], output=root / "dataset", bootstrap=16,
                                   prepare_only=False, adapters=root / "adapters", epochs=1,
                                   context=2048, max_steps=1, export_gguf=None)

            def mock_trainer(command, *, check):
                self.assertIn("--dpo", command)
                self.assertTrue(check)
                Path(command[command.index("--output") + 1]).mkdir()

            with patch("auto_train_time.sys.platform", "linux"), patch(
                "auto_train_time.subprocess.run", side_effect=mock_trainer
            ) as training, patch("builtins.print"):
                cycle(args)
                cycle(args)
            training.assert_called_once()
            self.assertEqual(len(list(args.adapters.glob("time-*"))), 1)
