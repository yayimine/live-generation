# Collect gameplay and train Cube Coach on Windows

Use Unity 6000.3.16f1 and Python 3.12. Run Inkling locally for completion-time forecasts and keep a
separate CUDA environment for LoRA training.

## 1. Plan the collection

| Stage | Target | Purpose |
| --- | --- | --- |
| Pilot | 12–20 runs, including at least 8 for training and 4 held out | Check capture, generated preferences, training, and inference before collecting more |
| First dataset | 150–300 distinct runs, ideally across several players and sessions | Cover different routes, skill levels, and outcomes |
| Evaluation | About 20% held out, including a final set you keep untouched while tuning | Compare the base model and adapter on the same unfamiliar replays |

Treat these counts as starting points. Collect quick and slow clears, partial clears, timeouts, and early finishes. Include direct routes, backtracking, idle periods, and runs that hit arena boundaries. Record the actual session for each replay in your own notes. Keep all runs from one player in the same split where possible. If you're the only player, split by session. Keep repeated versions of a run together.

Start with the practice arena. Once the Inkling coach is running, you can play valid generated arenas to collect different layouts, and use their observed clear times to train. Include some unfamiliar layouts in evaluation and compare results on familiar and unfamiliar layouts separately. Ask playtesters before collecting their runs and use session IDs in your notes.

## 2. Collect real Unity replays

1. In Unity Hub, open the project folder containing `Assets`, `ProjectSettings`, and `LocalCoach`. Open `Assets/Scenes/CubeCoach.unity` and press **Play**.
2. Move with WASD. Collect all yellow goals, let the clock expire, or press **Enter** to finish. The game saves the replay and automatically starts the next round. You can collect data before setting up inference.
3. In the Unity Console, look for **Cube Coach replay** and open the printed folder. With the current project settings, you can also open the default folder with this PowerShell command. [Unity persistent data paths](https://docs.unity.com/en-us/engine/6000.0/script-reference/unityengine/application/persistentdatapath)

```powershell
explorer.exe "$env:USERPROFILE\AppData\LocalLow\DefaultCompany\live generation\Runs"
```

Each replay has the original level, timed input changes, goal hits, total duration, distance, and completion status. Goal indices in `hits` start at zero. `inputs` contains state changes rather than one record per frame. A mask persists until the next event or the end of the run. W = 1, A = 2, S = 4, and D = 8. For example, 9 is W+D and 0 is idle. Keep the complete replay. When copying files, use the run ID files and skip any `*.review.json` model outputs.

## 3. Set up local judging

In PowerShell from the game project:

```powershell
Set-Location .\LocalCoach
py -3.12 -m venv .venv
$Py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $Py -m pip install -r requirements.txt
& .\.venv\Scripts\hf.exe download unsloth/Inkling-2-Mini-GGUF --revision 8078d149286eec7193795413b9e0643da6d11fa1 Inkling-2-Mini-UD-Q2_K_XL.gguf mmproj-F16.gguf --local-dir models/inkling-2-mini
& $Py .\run_inkling.py
```

Before running the last command, place a Windows `llama-server.exe` with Inkling
support and its companion DLLs under `models/inkling-2-mini/runtime/`, or pass
its path explicitly with `--runtime`. Wait for **Coach ready**, then finish a
Unity run to have the coach forecast the new arena while you play it.

## 4. Prepare automatic preferences

From `LocalCoach` in PowerShell, point the generator to the Unity replay folder.
Replace the example path with the one printed in the Unity Console.

```powershell
$Runs = "$env:USERPROFILE\AppData\LocalLow\DefaultCompany\live generation\Runs"
& $Py .\auto_train_time.py --prepare-only --runs $Runs
```

Completed runs supply the preferred times. Incomplete attempts contribute
to prior-run summaries. The generator creates synthetic bootstrap runs when
recorded clears are scarce. Use `--bootstrap 0` for recorded runs only.

## 5. Train and evaluate

Install the [Inkling CUDA training environment](LocalCoach/INKLING-JUDGE.md#automatic-time-dpo).
WSL2 is an option on Windows. In that environment, use the replay path as
seen from the CUDA worker. Start the worker once and it trains when the
preference dataset changes.

```sh
python auto_train_time.py --watch --runs /path/to/Runs
```

Evaluate on the same held-out time dataset when comparing weights.

```powershell
& $Py .\evaluate_time.py --output data/evaluations/base.json
```

Use `--weights` to compare an exported fine-tuned Inkling GGUF.
