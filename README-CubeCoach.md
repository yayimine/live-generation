# Cube Coach

Open `Assets/Scenes/CubeCoach.unity` in Unity 6000.3.16f1 and press **Play**, or
open **Cube Coach Studio.app** on macOS and choose **Play & collect…**. Move with
WASD, touch the yellow goals, and steer around the gray blocks. Enter ends a run
early. Both games save replay JSON and an arena PNG.

## Configure and play

The games read the shared [arena config](Assets/StreamingAssets/game-config.json).
In Studio, choose **Game config…**. A Unity desktop player accepts
`--game-config /path/to/game.json`. Start with the
[fixed layout example](LocalCoach/examples/game-configs/fixed-detour.json).

## Local coach

Click **Start coach** in Studio or start `python run_inkling.py` from `LocalCoach`.
Wait for **Coach ready**. Unity requests a review automatically at the end of a
run. In Studio, click **Ask coach**. Inkling 2 Mini rates the image and replay
from 1 to 10, then proposes the next round’s time limit, goals, and obstacles.
The game places the objects and validates the arena before it can be played.
The files, server, and inference stay on the device.

## Collect, train, and evaluate

Save a whole-number human rating for each run. Studio exports train and test
JSONL and evaluates the selected Inkling model against held-out ratings and the
game rubric. The training CLI accepts image-and-text examples for supervised
LoRA or DPO. The current Mac runs the inference weights. Training uses a separate
CUDA environment as described in the [Inkling guide](LocalCoach/INKLING-JUDGE.md).

- [Studio and CLI workflow](LocalCoach/LOCAL-WORKSPACE.md)
- [Windows collection and training](WINDOWS-TRAINING.md)
- [Transfer and macOS bundle](CUBE-COACH-HANDOFF.md)
