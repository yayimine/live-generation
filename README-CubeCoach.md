# Cube Coach

Cube Coach is a local-first, top-down 2D Unity game. Move a cube with WASD,
follow the lit yellow beacons through a lantern maze, and dodge red patrols. The game records
each attempt, prepares the next arena during play, and adjusts its pixel art
using recent runs. Inkling 2 Mini can estimate how long the new arena will take
to clear.

## Play

- **Unity** — Open the folder containing `Assets` and `ProjectSettings` in
  Unity 6000.3.16f1. Open [CubeCoach.unity](Assets/Scenes/CubeCoach.unity) and
  press **Play**. A built macOS player is normally saved at
  `Builds/Cube Coach.app`.
- **macOS Studio** — Open `Cube Coach Studio.app`, select **Play & collect…**,
  and click **Start practice**. With **Continue automatically** enabled,
  Studio advances to the prepared round. Disable it to review a run between
  levels.
- **Controls** — WASD moves. Enter finishes the current run early. Collecting
  all goals or reaching the timer also ends the run. Each run saves replay
  JSON and an arena PNG.

The game is playable offline from its installed files. Start the coach in
Studio to add local forecasts to an unbundled Unity player. The bundled macOS
Unity player starts its own coach. See the [build and transfer guide](CUBE-COACH-HANDOFF.md)
for creating either app from source.

## How a round flows

1. Unity or Studio loads the current level and starts preparing the following
   layout and seeded art. Both can read the shared
   [default game config](Assets/StreamingAssets/game-config.json).
2. The game tracks movement, goals hit, approaches to goals, and time spent
   pressing against obstacles. The completed replay records whether the run
   cleared, timed out, or ended early.
3. At the transition, the game chooses from the prepared pixel-art variants
   using the last two qualifying runs. It can brighten goal outlines or
   sharpen obstacle edges. Short manual exits under three seconds are skipped
   for this decision. Unity adds a gentle goal pulse when the goal cue is active.
4. Unity starts the new round and requests a forecast for that specific
   arrangement. Studio can request the same kind of forecast with
   **Ask Inkling** during play. Slow inference, an unavailable coach, and
   invalid model output do not hold up the game.

Lantern Maze is the default mode. Each seed generates a route through four
staggered walls, six ordered beacons, and four moving patrols. Contact briefly
stuns the player while the clock keeps running. The round has a 60-second
limit. Routes aim for roughly a minute, with clear time depending on navigation
and patrol dodges. Floor tiles, moss, walls, sprites, and the Unity HUD use
pixel art. Separate seeded art settings still adapt to recent play. Inkling receives
a picture of the target arena at spawn, compact geometry, a reference route
time, and up to six compressed attempts. It returns a whole-second estimate
such as `{"t":18}`. The bridge validates that response and can use a labeled
route estimate as a fallback. The pixel-art generator uses gameplay cues
directly and runs on the CPU.

## Configure levels

Use **Game config…** in Studio or supply `--game-config /path/to/arena.json`
to the Unity player executable. Unity and Studio accept version 1 config files
with maze, classic random, or fixed layouts. A fixed layout keeps the geometry and speed
stable while the art changes, which is useful for comparing visual treatments.

Use `"layout":"maze"` for a new seed each round. To replay a particular
maze with its own walls, patrols, and ordered beacons, use the compact config
`{"v":1,"m":1357,"p":1.35,"s":60}`. The same seed reproduces the course geometry
and patrol timing. Use `"layout":"random"` for the classic short rounds.

A compact fixed layout without a maze seed looks like this:

```json
{"v":1,"g":[-6,-4,4,2],"b":[-3,0],"p":4.5,"s":25}
```

`g` and `b` are flat x/y pairs for goals and blocks. `p` is movement
speed in units per second and `s` is the timer in seconds. See the
[compact example](LocalCoach/examples/game-configs/compact-arena.json) and
[full config and validation rules](LocalCoach/INKLING-JUDGE.md#game-configuration).

## Source map

| Area | Entry points | Responsibility |
| --- | --- | --- |
| Unity game | [CubeCoach.cs](Assets/Scripts/CubeCoach.cs), [RunSession.cs](Assets/Scripts/RunSession.cs) | Manage round transitions, WASD movement, collisions, timers, replay capture, and concurrent forecasts. |
| Unity rendering | [ArenaView.cs](Assets/Scripts/ArenaView.cs), [PixelArt.cs](Assets/Scripts/PixelArt.cs) | Build four visual variants in a worker and upload the selected 192×32 atlas on Unity’s main thread. |
| Studio | [studio.py](LocalCoach/studio.py), [play_arena.py](LocalCoach/play_arena.py), [game_engine.py](LocalCoach/game_engine.py) | Play, collect, import, inspect, label, and export replays. |
| Replay format | [ReplayData.cs](Assets/Scripts/ReplayData.cs), [game_engine.py](LocalCoach/game_engine.py) | Store level settings, timed input changes, hits, distance, finish reason, and visual cues. |
| Local coach | [run_inkling.py](LocalCoach/run_inkling.py), [server.py](LocalCoach/server.py), [time_forecast.py](LocalCoach/time_forecast.py) | Run Inkling through llama.cpp, compose forecast inputs, validate output, and serve Unity and Studio. |
| Training | [auto_train_time.py](LocalCoach/auto_train_time.py), [train_lora.py](LocalCoach/train_lora.py), [evaluate_time.py](LocalCoach/evaluate_time.py) | Build preferences, train a LoRA adapter with DPO on CUDA, and measure held-out time error. |

## Training and testing

Studio’s **Prepare / train forecasts** creates preferences without manual
rating. Completed runs supply observed clear times. The generator pairs
the observed time with an intentionally incorrect or incorrectly formatted
answer and separates train and test rows by layout. It can use simulated
clears to bootstrap small datasets. Training requires the project’s supported
NVIDIA CUDA setup. Studio on macOS can collect runs, prepare the dataset,
run inference, and evaluate an exported GGUF.

Run unit tests from `LocalCoach` with its Python environment active:

```sh
python -m unittest discover -s tests -q
```

To test the game manually, clear a round or let the timer expire. Confirm the
next arena starts and the previous replay and PNG are present. With a fixed
layout, approach a goal without collecting it or push against an obstacle
for at least 0.6 seconds, then finish the run. Inspect the next round and its
replay for the associated cues. Repeat with the coach stopped to check
the gameplay handoff without inference.

## More documentation

- [Build, transfer, and troubleshoot](CUBE-COACH-HANDOFF.md)
- [Studio, replays, and CLI workflow](LocalCoach/LOCAL-WORKSPACE.md)
- [Inkling setup, memory profiles, and automatic DPO](LocalCoach/INKLING-JUDGE.md)
- [Windows collection and CUDA training](WINDOWS-TRAINING.md)
