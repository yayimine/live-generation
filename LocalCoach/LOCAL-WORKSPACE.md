# Local collection and training workspace

The packaged Studio app includes Python for coach startup, replay import,
and forecast tools. The project’s `.venv` is used for command-line development
and rebuilding Studio. See the [Inkling guide](INKLING-JUDGE.md) for the model
files and the separate CUDA training environment.

On macOS, Studio stores replays, labels, and training data under
`~/Library/Application Support/Cube Coach Studio/data`. **Data folder** opens
that location. Studio uses the bundled default arena config. To use a custom
config from the project, select it with **Game config…**. When Inkling is
installed in Studio’s Application Support folder, the app uses that copy.

## Desktop app

Double-click **Cube Coach Studio.app** in the Unity project folder. Keep the app next to `LocalCoach`.

- **Import replays** selects the Unity Runs folder. **Refresh** reloads imported data.
- Select a run to inspect its recorded positions, goal layout, and full JSON.
- **Prepare / train forecasts** builds time preferences from replays without labels. The [Inkling guide](INKLING-JUDGE.md) explains the automatic CUDA training worker.
- **Evaluate forecasts…** measures error in seconds on held-out arenas.
- **Export ratings** preserves the older manual-label workflow.
- **Start coach** loads Inkling’s completion-time forecaster.
  Choose **Use fine-tuned Inkling GGUF…** under **Coach options** to select exported weights.
  **Stop job** ends a job started by Studio.

Studio runs one training or coach job at a time. Stop a separately launched coach before starting another on the same port. A route preview joins positions captured at input changes, so use the full replay JSON when judging timing or boundary contacts. Studio uses its Application Support model copy when available and looks next to the project otherwise. To rebuild the app, run `.venv/bin/python build_studio.py` from `LocalCoach` with PyInstaller installed.

### Collect runs inside Studio

Click **Play & collect…**, then **Start practice**. Move with WASD and collect the
yellow goals and steer around the solid gray blocks. The default maze generates staggered walls and moving patrols on a 60-second
timer. Collect the lit beacons in order. Use **Game config…** for a fixed maze
or to play the classic short rounds. Each run saves
its geometry, input and outcome when you clear the arena, the clock runs out,
or you press Enter.

With **Continue automatically** enabled, the prepared arena starts after the
run is saved. Turn it off to inspect the run and use **Play next run** when
you are ready. From the second round onward, **Ask Inkling** forecasts the
active arena during play. Successful clears supply observed times for
training without manual ratings.

### Optional legacy rating tools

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

### Evaluate a forecast

Prepare the time DPO data, then click **Evaluate forecasts…**. The report in
`data/evaluations` shows the model estimate, actual clear time, and error on
held-out layouts. Route fallbacks are reported separately.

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
See the [Windows training guide](../WINDOWS-TRAINING.md) for collection,
LoRA training, and evaluation. The installed weight revision is recorded in
[model-source.json](model-source.json). Keep private runs and weights out of Git.
