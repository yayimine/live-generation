# Inkling 2 Mini game judge

Open **Cube Coach Studio**, choose **Game config…** to switch layouts, and use
**Play & collect…** to play. The default playtest uses generated maze layouts with ordered beacons, moving patrols,
and a 90-second time limit. Classic randomized rounds still target a 20-second clear. With **Continue automatically** enabled, Studio starts the prepared
round after saving. **Ask Inkling** forecasts the active arena during play. Use **Start coach** to load Inkling ahead of time. **Coach options**
lets you select a fine-tuned Inkling GGUF.

## Compact arenas and time predictions

`{"v":1,"g":[-6,-4,4,2],"b":[-3,0],"p":4.5,"s":30}` is a playable arena file.
`g` and `b` list flat coordinate pairs for goals and blocks. `p` is speed and
`s` is the game timer. Omit them for 4.5 units per second and a 40-second timer.
Unity and Studio both accept this format and the existing verbose JSON.
[Compact example](examples/game-configs/compact-arena.json)

Inkling sees the target arena before play, its packed geometry, an obstacle-aware
reference route time, and up to six recent attempts. Each attempt is reduced
to elapsed seconds, hits, total goals, blocks, speed, distance and whether
the run cleared. The reply is just `{"t":12}` for a 12-second estimated clear.
The bridge uses a labeled route estimate if Inkling returns an invalid reply.
The model never sees the target run’s elapsed time before making its forecast.
To ask the running local coach about a specific unplayed arrangement:

```sh
curl -fsS http://127.0.0.1:8765/review -H 'Content-Type: application/json' \
  -d '{"targetLayout":{"v":1,"g":[-6,-4,4,2],"b":[-3,0],"p":4.5}}'
```

Custom fixed practice layouts use the speed and timer in their config.

## Game configuration

Studio bundles a copy of [the default JSON](../Assets/StreamingAssets/game-config.json)
used by Unity. Choose **Game config…** to use an alternate file in Studio.
To use another config in a Unity desktop
build, run the player executable with `--game-config /path/to/game.json`.
Use the [fixed layout example](examples/game-configs/fixed-detour.json) to
reproduce the same arena in either game.

Set `version` to 1. Choose `layout` as `inkling`, `maze`, `random`, or `fixed`. The `inkling` mode
requests live map generation. For a legacy seeded maze, the seed defines the
walls, patrol phases, and beacon order. To play a fixed maze, use compact
`{"v":1,"m":1357,"p":1.35,"s":60}`. Set `playerSpeed`
between 1 and 8 and give `level` a title, a description, and 15–90 seconds.
Random layouts use `goalCount` (1–8) and `obstacleCount` (0–5).
Fixed layouts use `level.goals` and optional `level.obstacles` arrays of
`{"x": number, "y": number}` points. The arena is centered at (0,0) and spans
x = −9 to 9 and y = −5 to 5. Goals fit inside x = ±8 and y = ±4. Solid blocks fit
inside x = ±6 and y = ±3, with space around spawn and goals and between blocks.

## Visual evidence

Unity saves a game-only final-frame PNG before starting the next arena.
Studio renders an arena image from the saved geometry and pixel-art recipe. The time forecaster renders the target arena at spawn with every
goal visible. Training generates the same start view from each replay’s saved
geometry. Completed-run images stay available for replay inspection and older
rating experiments.

## Local runtime

The default compact profile uses a 2,048-token context, a 256-token prompt
batch, a 64-token physical batch, and a 1,536 MiB device-memory reserve for
automatic GPU placement. It is intended for systems with 16 GB RAM and
8 GB VRAM. Inkling's weights and vision projector are larger than 8 GB, so
expect some weights to remain in system RAM on an 8 GB discrete GPU.
Use `run_inkling.py --memory-profile standard` for the previous settings.
An explicit `--gpu-layers` setting overrides automatic layer placement.

Cube Coach loads one Inkling runtime per user. Stop the running coach before
opening the bundled Unity coach or starting a separate model evaluation.
The game prepares levels locally while Inkling is stopped.
Exact repeat forecasts reuse the last successful model response for the
same layout and compressed history.

The original checkpoint is approximately 20 GB and its publisher recommends
32 GB or more of Apple Silicon unified memory. The local setup uses Unsloth’s
smaller Q2_K_XL GGUF and F16 vision projector, about 9.8 GB combined.
[Inkling model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini) ·
[Quantized files](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF)

Download both model files with the project-local Hugging Face CLI from
`LocalCoach`:

```sh
.venv/bin/hf download unsloth/Inkling-2-Mini-GGUF \
  --revision 8078d149286eec7193795413b9e0643da6d11fa1 \
  Inkling-2-Mini-UD-Q2_K_XL.gguf mmproj-F16.gguf \
  --local-dir models/inkling-2-mini
```

Extract the matching [Apple Silicon llama.cpp release](https://github.com/unslothai/llama.cpp/releases/tag/b12649-mix-c7059d6)
under `models/inkling-2-mini/runtime`, or pass `--runtime` with a compatible
`llama-server` executable. Then use Studio or run:

```sh
.venv/bin/python run_inkling.py
```

The Inkling runtime and the game bridge bind only to loopback. Keep game
captures and private replay data local. GGUF is used for inference here.
Unity can connect to the local bridge or bundle Inkling, the vision projector,
and the runtime. See the [macOS bundle and transfer guide](../CUBE-COACH-HANDOFF.md).

## Automatic time DPO

**Prepare / train forecasts** creates preference data from completed replays.
The observed clear time, rounded to whole seconds, supplies the preferred reply.
The rejected reply gives either a substantially faster or slower time, or the
correct time in the wrong format. Incomplete attempts contribute only to
history. When recorded clears are scarce, a simulated player bootstraps the
data using the game engine. The report separates live and simulated runs.

The generator saves `time-dpo/train.jsonl`, `time-dpo/test.jsonl` and images
under Studio’s data folder on macOS, or `LocalCoach/data` on other platforms.
Layouts are held out as a group. The training prompt only uses earlier
non-test outcomes. `--bootstrap 0` uses recorded gameplay only.

On a supported NVIDIA CUDA host, install Inkling-compatible Unsloth and
`requirements-training.txt`. Run this once and keep the worker running so it
picks up new replays and trains again when the preference dataset changes.

```sh
python auto_train_time.py --watch --runs /path/to/Runs
```

Add `--export-gguf q4_k_m` to export a merged runtime file after each successful
training batch. Unsloth’s merged GGUF export can require about 150 GB of working
disk. The current Apple Silicon workflow generates preferences and runs
inference locally. The CUDA worker must have access to the replay directory
or a copy synchronized to it. [Unsloth Inkling training guide](https://unsloth.ai/docs/models/inkling-2-mini/fine-tuning)

Check the dataset without loading model weights or evaluate the model on
held-out layouts. The report separates model predictions from route fallbacks.

```sh
python auto_train_time.py --prepare-only
python train_lora.py --dpo --check-data --data "/path/to/data/time-dpo/train.jsonl"
python evaluate_time.py --output data/evaluations/time.json
```

The existing synthetic rating preferences remain available for older
experiments. The time model uses the newly generated dataset.
