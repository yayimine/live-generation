# Cube Coach

Cube Coach is a local-first, top-down map workshop and Unity playtest game.
Build a map in Studio, place ordered beacons and moving patrols, and ask
Inkling to review the map's visual quality.

Use the [project guideline](PROJECT-GUIDE.md) for design decisions, runtime
boundaries, performance targets, and release checks.

## Design and playtest

- **Map workshop** turns a text brief into an editable map with **Generate map**.
  Click to place ordered beacons, drag to draw walls and patrols, and use
  **Erase** or **Undo** to revise placements. Save the design as a game config.
- **Playtest** loads the current design in Studio. Move with WASD, follow
  the lit beacon, and press Enter to end a run. Both game clients save playtests
  in the shared Mac run library.
- **Judge map** sends Inkling a clean arena image and placement geometry. The
  score covers composition, enemy placement, beacon hierarchy, and art cohesion.
  Studio stores the critique alongside a selected playtest.
- **Unity** uses the same map config. Open the scene in Unity 6000.3.16f1 or
  pass a saved config to a desktop player with `--game-config`.

The default game requests a new map from Inkling while you play. Rounds
use a procedural map during startup or if generation has yet to finish.
The default player speed is 2.4 units per second. Custom configs set their own
speed. The default round has a 90-second time limit, independent of the
estimated clear time. A patrol hit sends you back to spawn. Collected
beacons stay collected and the clock keeps running.

Inkling emits a compact recipe such as
`{"n":"Lantern Gate","p":0,"w":"BdjQ","g":"ahrse","e":"CMpu"}`.
The five fields specify the name, palette, wall cells, ordered beacon cells,
and patrol cells. Rows are `abcdefg / hij.lmn / opqrstu`, where the dot is
spawn. Case encodes horizontal or vertical walls and patrols. The coach
constrains the format, validates decoded geometry, and can retry or repair
overlaps before using a procedural fallback.

Solstice keeps generating patrol and moss sprites as you play. A finished pair
can appear in the next round while the game continues on schedule.

## Install the live sprite generator

From the project directory, run `python3 LocalCoach/setup_solstice.py`. This
installs the Solstice Turbo 20-step and Prism 60M ONNX models in a separate
Python environment. On macOS that environment is shared by Studio and the
bundled Unity coach. It needs internet access for setup and runs locally after
installation. Start the local Inkling coach for an unbundled Unity player.
Studio can start it on the first maze run. The game saves the generated sprites
and their prompts with the replay so Studio can redraw the same art later.

## Configure levels

Use **Game config…** in Studio or supply `--game-config /path/to/arena.json`
to the Unity player executable. Unity and Studio accept version 1 config files
with maze, classic random, or fixed layouts. A fixed layout keeps the geometry and speed
stable while the art changes, which is useful for comparing visual treatments.

Use `"layout":"inkling"` for live generation. Use `"layout":"maze"` with a `designs` list for authored maps, or leave out the list for legacy seeded mazes. To replay a legacy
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
