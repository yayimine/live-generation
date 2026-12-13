# Cube Coach project guideline

Use this guide when deciding what to build, how a change should behave, and
what to verify before publishing a build. It describes the current project and
the direction future changes should preserve. The [README](README-CubeCoach.md)
covers day-to-day use. If a product decision changes, update this guide, the
affected configuration, and the relevant tests together.

## Purpose

Cube Coach is a local-first, top-down 2D map workshop and playtest game.
Its main experiment is whether a local model can help make visually readable
pixel-art levels that people want to play. A designer can describe an arena,
edit its layout, play it, and inspect the result. The game can also prepare a
new arena while the player is still in the current one.

The primary loop is **generate or design → play → inspect → improve**. Use
replay observations to inform upcoming arenas, visual cues, and evaluation.
Keep a fixed layout available when testing visual changes so changes in route
length, patrol difficulty, and artwork can be measured independently.

## Gameplay baseline

| Area | Current behavior to preserve |
| --- | --- |
| Controls and objective | Move with WASD. In maze modes, collect the lit beacons in order while navigating walls and avoiding patrols. Enter ends an attempt early. |
| Patrol contact | Send the player back to spawn. Keep collected beacons and the running clock. Record the contact in the replay. |
| Time | A default round has a **90-second maximum**. Finish immediately when the last beacon is collected. The maximum limits how long a player can stay in a round. |
| Clear-time estimate | The coach predicts a clear time for a proposed arena. Keep the estimate separate from the deadline and from the run’s observed time. Custom configs can set their own timer. |
| Continuity | Prepare the next arena and its procedural artwork during the current round. Use the prepared fallback whenever model output is late, invalid, or unavailable. |
| Visual language | Use point-sampled pixel art. Make the active beacon, player, patrols, and solid walls easy to distinguish. Decorative sprites should leave routes, hitboxes, and objectives legible. |

The [shared default config](Assets/StreamingAssets/game-config.json) currently
uses live Inkling maps and a player speed of 2.4 units per second. Authored,
seeded, and classic layouts remain useful for playtests and replay compatibility.
One-minute play is a design scale for maze rounds. Individual clears will vary
with route, movement speed, patrol encounters, and player familiarity.

## Runtime and responsibilities

| Component | Owns |
| --- | --- |
| [Unity game](Assets/Scripts/CubeCoach.cs) and [Studio arena](LocalCoach/play_arena.py) | Start and stop rounds, schedule background work, display the arena, and save playtests. Studio also hosts the [map workshop](LocalCoach/map_studio.py) and run library. |
| [Unity run session](Assets/Scripts/RunSession.cs) and [Studio game engine](LocalCoach/game_engine.py) | Movement, wall collision, ordered beacon collection, patrol contact, and elapsed time. Keep these rules consistent across both clients. Count real elapsed time while limiting the movement step used for collision. |
| [Config and validation](LocalCoach/game_config.py) and [Unity config loader](Assets/Scripts/GameConfig.cs) | Load versioned configs and establish the actual playable geometry, speed, and timer. Validate geometry before play. |
| [Inkling bridge](LocalCoach/server.py), [map generation](LocalCoach/map_generation.py), and [map recipe](LocalCoach/map_recipe.py) | Generate or repair compact map recipes, critique maps using image and text, and forecast time. Keep generation asynchronous and results tied to a specific request or seed. |
| [Procedural pixel art](Assets/Scripts/PixelArt.cs) and [Solstice worker](LocalCoach/solstice_art.py) | Produce lightweight seeded artwork and optional generated patrol and moss sprites. Apply completed art at a round boundary and retain the visual information needed to inspect the replay. |

### Boundaries for model output

- **Map generation** produces a compact recipe with `n` for name, `p` for
  palette, `w` for wall cells, `g` for ordered beacon cells, and `e` for
  patrol cells. The game-facing validator checks placement and reachability.
  A response that parses can still describe an unplayable map.
- **Visual critique** uses an arena image and placement data. Evaluate
  composition, patrol placement, beacon hierarchy, and art cohesion. Keep
  the critique attached to the map or playtest it inspected.
- **Completion-time forecasting** uses the unplayed target arena, its geometry,
  a wall-aware route estimate, and up to six compressed past attempts. Its
  response is a whole-second estimate such as `{"t":55}`. Record whether the
  result came from Inkling or the route fallback.
- **Sprite generation** is optional background work. Keep generated sprites
  within the readability and footprint expectations of the procedural assets.
  A delayed sprite should leave the prepared art available for the next round.

On startup and at round boundaries, the game uses assets and layouts that are
already ready. It can accept valid completed model work for a subsequent round.
Late results must never change geometry or collision during active play.
Test startup and handoff both with the coach available and with it stopped.

## Replay, data, and training

The replay is the record of what the player actually played. Preserve the
run ID, level configuration, input changes, ordered goal hits, duration,
completion status, patrol hits, and final position. Keep the visual seed and
style and any applied generated-art data with the same replay. Keep its
companion arena PNG with the run when moving data. Forecasts and critiques
are derived outputs associated with the replay.

Unity and Studio share the current macOS run folder under
`~/Library/Application Support/Cube Coach Studio/data/runs`. Keep private
playtests, model weights, virtual environments, adapters, and generated builds
out of Git. Record model revisions and export formats so results can be
reproduced. See the [build and transfer guide](CUBE-COACH-HANDOFF.md) for storage
locations and packaging.

The project has two preference-training objectives. Keep their examples and
evaluation criteria distinct.

| Objective | Chosen and rejected responses | Evaluation |
| --- | --- | --- |
| Completion time | The observed clear time in the expected format versus an incorrect estimate or incorrect format. Use incomplete attempts as history. | Compare absolute error on held-out layouts, reporting actual model responses, route fallbacks, and latency. |
| Map recipe | A valid playable recipe versus malformed output or invalid placement. Recorded model attempts can supplement synthetic pairs. | Measure recipe validity, reachability, generation time, fallback rate, and actual playtest quality. A well-formed recipe alone is insufficient evidence of a good map. |

Separate training and holdout layouts, preserve the origin of simulated and
recorded runs, and keep the target round’s outcome out of its forecast prompt.
Compare an exported adapter with the base model on the same held-out data
before changing defaults. The project can collect and prepare data on macOS.
The current LoRA/DPO training path requires a supported NVIDIA CUDA setup.
See the [Studio workflow](LocalCoach/LOCAL-WORKSPACE.md) and
[Windows training guide](WINDOWS-TRAINING.md).

## Performance priorities

The deployment target is **16 GB system RAM and 8 GB dedicated VRAM**. Treat
this as a target to verify. A 16 GB Apple Silicon machine uses unified memory
and provides a separate set of measurements.

1. Protect player input, frame pacing, and round transitions first. Keep
   procedural generation cheap enough to run with the models unavailable.
2. Keep one local Inkling runtime per user. Bound background work, reuse valid
   results where practical, and discard superseded requests at the gameplay
   boundary. Keep expensive model work out of the rendering loop.
3. When changing models, prompts, image sizes, or generation cadence, measure
   game frame times, transition delay, forecast and asset readiness, memory
   pressure, and estimate or generation quality with the same test scenario.

The earlier baseline, before live map and sprite generation, used five
fixed-layout rounds on a 16 GB M2 Pro with Inkling Compact. All five had a
prepared next arena. Two of four eligible forecasts arrived before the round
ended. Average frame rate was 90–119 FPS, with two multi-second hitches, and
system-wide shared GPU memory use peaked at 10.32 GiB. These figures show why
peak memory and frame-time spikes matter alongside average FPS. The current
full generation pipeline and the dedicated 8 GB profile still need separate
benchmarks.

## Review a change before shipping it

- **Gameplay** — Run a clear, patrol hit, timeout, and early finish. Check
  that the timer and beacon progress survive a respawn and that a wall stays
  solid during a frame hitch.
- **Generation** — Test a valid model result, a late or invalid result, and
  a round with the coach stopped. Confirm that the next arena stays playable
  and that no result swaps out an active layout.
- **Data and parity** — Load the same config in Unity and Studio. Confirm
  that each writes a readable replay and PNG and that older replays still open.
  Update both clients when changing movement rules, config, or replay format.
- **Visuals** — Check the active beacon and patrols at the intended window size.
  For claims that a treatment improves readability, compare playtests on the
  same layout and look at near-misses, patrol contacts, and clear time.
- **Performance** — Record the hardware, resolution, model profile, and whether
  the coach started cold or was already loaded. Measure readiness before the
  boundary and the visible delay after it. Track long frames separately from
  average FPS.
- **Packaging** — Run the Python suite with
  `python -m unittest discover -s tests -q` from `LocalCoach`. For a release,
  launch the built player and Studio and verify that the packaged default
  config, replay destination, and intended coach setup work.

Use the [README](README-CubeCoach.md), [Inkling runtime guide](LocalCoach/INKLING-JUDGE.md),
and [handoff guide](CUBE-COACH-HANDOFF.md) for commands and setup details.
