# Cube Coach build and transfer guide

## Files to move

Use a Git checkout or copy the project source, including `Assets`, `Packages`,
`ProjectSettings`, and `LocalCoach`. Unity regenerates its `Library` cache.
On the destination, recreate the Python virtual environment and install the
coach weights and native runtime for that device.

For a transfer that includes your work, copy these separately:

| Item | Location |
| --- | --- |
| Studio replay JSON, PNGs, labels, preferences, and evaluations on macOS | `~/Library/Application Support/Cube Coach Studio/data` |
| Unity replays and screenshots | The `Runs` directory printed after a round in the Unity Console or player log |
| Default Unity replay folder on macOS | `~/Library/Application Support/DefaultCompany/live generation/Runs` |
| Default Unity replay folder on Windows | `%USERPROFILE%\AppData\LocalLow\DefaultCompany\live generation\Runs` |
| Training checkpoints and exported GGUF files | The selected training output directory, by default `LocalCoach/adapters` for the CLI worker |
| Custom levels | The JSON files you selected in Studio or passed with `--game-config` |

Keep replay data, trained weights, and generated executables out of source
control. Keep run IDs and their companion PNGs together. See the
[Windows guide](WINDOWS-TRAINING.md) for that platform’s inference and CUDA setup.

## Build Studio on macOS

Install an Apple Silicon Python 3.12 with Tk, then run from the project root:

```sh
cd LocalCoach
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pyinstaller
.venv/bin/python build_studio.py
```

The script packages and signs `Cube Coach Studio.app` beside `LocalCoach`.
Open **Data folder** in Studio to find the active replay and dataset folder.

Source Python commands look for model files under
`LocalCoach/models/inkling-2-mini`. For a self-contained Studio installation on
macOS, place the model directory at
`~/Library/Application Support/Cube Coach Studio/models/inkling-2-mini`.
Include both GGUF files and the `runtime/` subfolder. The packaged app uses that
copy when present. The [Inkling setup guide](LocalCoach/INKLING-JUDGE.md#local-runtime)
lists the model revision and matching llama.cpp runtime.

## Build the Unity player

1. Install Unity 6000.3.16f1 and the target’s desktop build support.
2. Open the project and confirm `Assets/Scenes/CubeCoach.unity` is included in
   the active Build Profile.
3. Build to a new output path. The conventional macOS output is
   `Builds/Cube Coach.app`.
4. Start the player and check WASD, goal collection, replay saving, and the
   automatic round transition. An unbundled player can connect to the
   coach started in Studio or from the command line at `127.0.0.1:8765`.

### Bundle the coach on Apple Silicon

Install the GGUF, projector, and llama.cpp runtime using the
[Inkling setup guide](LocalCoach/INKLING-JUDGE.md#local-runtime). Use the root
of a standalone arm64 Python 3.12 distribution containing both
`bin/python3.12` and `lib/python3.12/encodings`. Then run from `LocalCoach`:

```sh
.venv/bin/python prepare_macos_bundle.py --python-home "/path/to/standalone-python"
```

The script stages `LocalCoach/macos-runtime`. If staging already exists, move
it aside before rerunning the script. The Unity macOS post-build step copies
the runtime into `Cube Coach.app/Contents/Resources/CubeCoachRuntime` and
ad-hoc signs the app. Make the macOS build from the macOS editor. Bundled
inference uses the staged Apple Silicon runtime. Ad-hoc signing verifies the
package locally. Developer ID signing and notarization are separate steps for
external distribution.

```sh
codesign --verify --deep --strict "Builds/Cube Coach.app"
codesign --verify --deep --strict "Cube Coach Studio.app"
```

## Replay format and storage

Each saved JSON contains a run ID, arena geometry and configuration, movement
speed, elapsed time, distance, final position, and completion status. Input
events record state changes rather than every frame. The bit masks are
`W=1`, `A=2`, `S=4`, and `D=8`. A value of `9` is W+D and `0` is idle.
Goal hits reference zero-based indices in the level’s goal list.
`endReason` is `all_goals`, `timeout`, or `enter`.

New replays record `level.visualSeed`, `level.visualStyle`, `nearMisses`,
and `blockedSeconds`. Maze runs also record `level.mazeSeed` and `enemyHits`. Style bit 1 is the goal cue and bit 2 is the obstacle
cue. Older replays without these fields remain usable for forecasting and
training. A companion `*.review.json` can hold a Unity forecast when one
finishes. Use the run JSON and its PNG when copying training or playtest data.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| **Connection refused** | Start the coach in Studio for an unbundled Unity build and wait for **Coach ready**. A bundled build starts its own coach. Check the Studio Activity log or Unity player log for model startup errors. |
| **Another coach is running** | Stop the active coach before starting a second model process or evaluating an adapter. Studio and the standalone game use one model slot per user. |
| **Missing `encodings`** | Verify `python3.12 -c "import encodings"` in the source setup. If the virtual environment points to an old Python install, recreate it. When staging Unity, supply a complete standalone interpreter with its standard library. |
| **Could not read or write in Documents** | Check the path in the error. Use Studio’s **Data folder** under Application Support for active replay and training files. If you intentionally import from Documents, grant access to the application in macOS Privacy & Security or copy the files into an accessible folder. |
| **HTTP 422** | Read the response or Activity log for the invalid field. Check the version, paired coordinates, level ranges, and required replay fields against the [config guide](LocalCoach/INKLING-JUDGE.md#game-configuration). |
| **Forecast unavailable during a round** | The game can advance using its prepared layout. Check that the weights, projector, and compatible `llama-server` are installed. Studio shows the result while the requested arena is still active. |
| **Training fails on Apple Silicon** | Use macOS to generate the DPO dataset and run inference. Use the supported NVIDIA CUDA environment to train and export the adapter. |
| **Slow inference or memory pressure** | Use the default compact profile, keep one Inkling runtime active, and let llama.cpp place layers automatically. The model files are larger than 8 GB, so a discrete 8 GB GPU can use system RAM for part of the model. The pixel-art generator runs independently on the CPU. |
