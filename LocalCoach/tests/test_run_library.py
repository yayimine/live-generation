import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workspace import archive_replay, import_replays, replay_files


class RunLibraryTests(unittest.TestCase):
    def test_import_remove_and_restore_run_with_companions_and_label(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, data = root / "source", root / "library"
            source.mkdir()
            replay = source / "one.json"
            replay.write_text(json.dumps(dict(id="one", level={}, inputs=[], hits=[], duration=1, completed=False)))
            for suffix in (".png", ".review.json"):
                replay.with_suffix(suffix).write_bytes(b"companion")
            self.assertEqual(import_replays(replay_files(source), data), (1, []))
            self.assertEqual(import_replays([replay], data), (0, []))
            run = data / "runs" / replay.name
            label = data / "labels" / replay.name
            label.parent.mkdir()
            label.write_bytes(b"label")
            archive = archive_replay(run, data)
            self.assertEqual(list(run.parent.iterdir()), [])
            self.assertFalse(label.exists())
            self.assertTrue(replay.exists())
            self.assertEqual(import_replays([archive / replay.name], data), (1, []))
            self.assertEqual(label.read_bytes(), b"label")
            self.assertEqual(run.with_suffix(".review.json").read_bytes(), b"companion")
            self.assertEqual(list(replay_files(run.parent)), [run])
            replay.write_text(replay.read_text().replace('"duration": 1', '"duration": 2'))
            self.assertEqual(len(import_replays([replay], data)[1]), 1)
            self.assertIn('"duration": 1', run.read_text())
