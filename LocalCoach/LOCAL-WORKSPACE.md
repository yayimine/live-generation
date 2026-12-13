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

## Map design in Studio

- Enter a text brief in **Map workshop** and click **Generate map**. Click to
  add ordered beacons, drag to add walls and patrol routes, and use **Erase**
  or **Undo** to revise the layout. New default playtests prepare the next
  Inkling map in the background.
- Use **Save map…** to export a game config. **Playtest** uses the map in Studio.
  Unity can load the same file with `--game-config`.
- Use **Judge map** to get Inkling's visual critique. Placement guides in the
  overview mark patrol paths and beacon order. The scoring rubric covers
  composition, patrol and objective placement, and art cohesion.
- **Run library** adds replay files and folders, opens the shared Runs folder,
  and restores removed runs. **Remove run** archives a playtest and its
  associated files. **Refresh** shows new Unity playtests.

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


## Train map output with DPO

Run these commands from `LocalCoach`. The preparation step produces separate
training and held-out sets. Chosen responses decode to playable maps. Rejected
responses cover missing fields, prose, duplicated or reserved cells, and invalid
counts. The coach can also record invalid real attempts with their repaired or
replacement recipes. Rerunning preparation includes those observations.

```sh
python prepare_map_dpo.py --output ./data/map-dpo
python train_lora.py --map-dpo --check-data --data ./data/map-dpo/test.jsonl
python train_lora.py --map-dpo --data ./data/map-dpo/train.jsonl \
  --output ./adapters/inkling-map-recipe --export-gguf q4_k_m
```

Export the GGUF on the supported NVIDIA CUDA training machine and select it in
Studio with **Options → Choose Inkling weights…**. For a command-line coach,
pass the exported file as `run_inkling.py --weights PATH`. DPO encourages valid
text. The live schema, map validator, and procedural generator handle invalid
or unavailable model responses.
