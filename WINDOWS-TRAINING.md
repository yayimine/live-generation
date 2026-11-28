# Collect gameplay and train Cube Coach on Windows

Use Unity 6000.3.16f1 and Python 3.12. Run Inkling locally for judging and keep a
separate CUDA environment for LoRA training.

## 1. Plan the collection

| Stage | Target | Purpose |
| --- | --- | --- |
| Pilot | 12–20 runs, including at least 8 for training and 4 held out | Check capture, labels, training, and inference before collecting more |
| First dataset | 150–300 distinct runs, ideally across several players and sessions | Cover different routes, skill levels, and outcomes |
| Evaluation | About 20% held out, including a final set you keep untouched while tuning | Compare the base model and adapter on the same unfamiliar replays |

Treat these counts as starting points. Collect quick and slow clears, partial clears, timeouts, and early finishes. Include direct routes, backtracking, idle periods, and runs that hit arena boundaries. Record the actual session for each replay in your own notes. Keep all runs from one player in the same split where possible. If you're the only player, split by session. Keep repeated versions of a run together.

Start with the practice arena. Once the Inkling coach is running, you can play valid generated arenas to collect different layouts, then rate the runs yourself. Include some unfamiliar layouts in evaluation and compare results on familiar and unfamiliar layouts separately. Ask playtesters before collecting their runs and use session IDs in your notes.

## 2. Collect real Unity replays

1. In Unity Hub, open the project folder containing `Assets`, `ProjectSettings`, and `LocalCoach`. Open `Assets/Scenes/CubeCoach.unity` and press **Play**.
2. Move with WASD. Collect all yellow goals, let the clock expire, or press **Enter** to finish. The game writes the replay before contacting the coach, so you can collect data before setting up inference. Choose **Replay practice** to start again.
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
Unity run to get its review and a playable next level.

## 4. Label and export

Use a second PowerShell window in `LocalCoach`.

```powershell
$Py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $Py .\workspace.py collect
& $Py .\workspace.py list
& $Py .\workspace.py label RUN_ID
& $Py .\workspace.py export
```

Replace `RUN_ID` with a listed ID. Use `--source` on `collect` if the Unity
Console reports a different directory. Keep some runs in the test split.

| Component | Points | Use |
| --- | --- | --- |
| Goals | 0–6 | Round six times the fraction of goals collected. |
| Route | 0–2 | Consider the route around blocks, backtracking, and purposeful progress. |
| Time | 0–2 | Award 2 for a clear within half the time limit, 1 for a slower clear, and 0 for an incomplete run. |

Add the points and use a minimum rating of 1.

## 5. Train and evaluate

Use the [Inkling training instructions](LocalCoach/INKLING-JUDGE.md#train-and-deploy)
with a supported NVIDIA CUDA environment. WSL2 is an option on Windows. Carry
`data/train.jsonl`, `data/test.jsonl`, and `data/runs/` together so the training
and evaluation code can reuse the original arena PNGs.

To evaluate the installed Inkling model from Windows:

```powershell
& $Py .\evaluate_coach.py --output data/evaluations/base.json
```

Compare the report with another run using the fine-tuned `--weights` on the same
test dataset. Keep the held-out runs separate from training.
