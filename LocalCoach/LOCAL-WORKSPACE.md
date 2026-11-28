# Local collection and training workspace

The Studio app uses the project-local Python environment at `.venv`.
See the [transfer guide](../CUBE-COACH-HANDOFF.md) to recreate the environment,
and the [Inkling guide](INKLING-JUDGE.md) for the image-and-text model files.

## Desktop app

Double-click **Cube Coach Studio.app** in the Unity project folder. Keep the app next to `LocalCoach`.

- **Import replays** selects the Unity Runs folder. **Refresh** reloads imported data.
- Select a run to inspect its recorded positions, goal layout, and full JSON.
- Enter a rating from 1 to 10, then **Save label**. The split defaults to training and the session group is optional.
- **Export datasets** validates the saved labels and produces train/test JSONL.
- **Train new adapter** runs image-and-text Inkling training when a separate CUDA training environment is present. Export on this Mac and use the [Inkling training instructions](INKLING-JUDGE.md) on a CUDA machine.
- **Start coach** runs Inkling for image-and-text ratings and next-level proposals.
  Choose **Use fine-tuned Inkling GGUF…** under **Coach options** to select exported weights.
  **Stop job** ends a job started by Studio.

Studio runs one training or coach job at a time. Stop a separately launched coach before starting another on the same port. A route preview joins positions captured at input changes, so use the full replay JSON when judging timing or boundary contacts. The project-local model and ML environment are required for training and inference. The app includes its own GUI runtime. To rebuild the app, run `.venv/bin/python build_studio.py` from `LocalCoach` with PyInstaller installed.

### Collect runs inside Studio

Click **Play & collect…**, then **Start practice**. Move with WASD and collect the
yellow goals and steer around the solid gray blocks. Practice goals and blocks
are randomized by default. Use **Game config…** for a fixed layout. Generated
layouts use Inkling’s proposed goal count, obstacle count, and timer. A run saves automatically when you collect all goals, the clock
expires, or you press Enter. The saved run appears immediately in Studio and uses
the same replay fields as imported Unity runs along with an arena image. Select it, save a label, then
export or train with any mix of Studio and imported Unity runs.

After a run, click **Ask coach**, then **Play generated level** when Inkling has
a valid proposal. The model rating is separate from your human label.

### Label a batch

Click **Label next run** to start the queue. Set the split and optional session
group on an unlabeled run to reuse them for the batch. With the replay list
focused, press **1–9** or **0** for 10 to save and advance. **Space** skips the
run for this session. **Undo** restores the previous label or returns a newly
rated run to the queue. **Reset skipped runs** brings manually skipped runs back.

The review shows goals hit, time used, distance, and the route. Click the
suggested rating to fill it in, then adjust it or confirm with **Enter**. The
suggestion uses goal completion and time, with a default route point when the
player moved. **Skip near-duplicates** compares unlabeled runs against labeled
ones on the same layout. It uses goal order, outcome, time, distance, and
recorded positions. Turn it off to include those runs in the queue.

### Compare the coach with the rubric

Studio shows idle input time, distance traveled, and the length of a reference
route around obstacles through the centers of the goals you hit, in order.
For completed runs the rubric uses estimated route efficiency alongside
completion and time. Players can collect a goal before reaching its center and
move in eight directions, so the efficiency figure is an estimate. The
suggested rating remains editable.

For a fair comparison, rate runs from held-out sessions, put them in **test**,
and export. Click **Evaluate ratings…** to test the currently selected Inkling weights.
The report in `data/evaluations` contains the rubric and model scores against
human labels, response times, valid reply count, and rating errors on matching
runs. Studio rejects matching train/test run IDs in the current exports.
Choose an adapter that has never trained on the test runs.

## Command-line workflow

Run from `LocalCoach` on a Mac. Use the Unity Console’s replay path as the import
source if it differs from the default.

```sh
.venv/bin/python workspace.py collect --source "/path/to/Runs"
.venv/bin/python workspace.py list
.venv/bin/python workspace.py label RUN_ID
.venv/bin/python workspace.py export
```

Studio and the CLI use `data/runs` for imported replays, `data/labels` for human
ratings, and `data/train.jsonl` and `data/test.jsonl` for exported datasets.
See the [Windows training guide](../WINDOWS-TRAINING.md) for the scoring rubric,
LoRA commands, and evaluation. The installed weight revision is recorded in
[model-source.json](model-source.json). Keep private runs and weights out of Git.
