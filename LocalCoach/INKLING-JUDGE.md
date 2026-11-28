# Inkling 2 Mini game judge

Open **Cube Coach Studio**, choose **Game config…** to switch layouts, and use
**Play & collect…** to play. **Start coach** starts the local Inkling 2 Mini
vision model and the Cube Coach bridge. Once the log says `Coach ready`, finish
a run and click **Ask coach**. The judge returns one integer rating from 1 to
10 and proposes a playable next round. **Coach options** lets you select a fine-tuned Inkling GGUF.

## Game configuration

Both Studio and Unity read [the default JSON](../Assets/StreamingAssets/game-config.json).
Studio can select an alternate file. To use another config in a Unity desktop
build, run the player executable with `--game-config /path/to/game.json`.
Use the [fixed layout example](examples/game-configs/fixed-detour.json) to
reproduce the same arena in either game.

Set `version` to 1. Choose `layout` as `random` or `fixed`. Set `playerSpeed`
between 1 and 8 and give `level` a title, a description, and 15–90 seconds.
Random layouts use `goalCount` (1–8) and `obstacleCount` (0–5).
Fixed layouts use `level.goals` and optional `level.obstacles` arrays of
`{"x": number, "y": number}` points. The arena is centered at (0,0) and spans
x = −9 to 9 and y = −5 to 5. Goals fit inside x = ±8 and y = ±4. Solid blocks fit
inside x = ±6 and y = ±3, with space around spawn and goals and between blocks.

## Visual evidence

Unity captures a game-only final frame before showing the review and saves a
PNG beside the replay. Studio renders an equivalent arena view from its saved
game state. The bridge also renders one for older replays that lack an image.
Inkling gets the PNG as a vision input along with text that describes the
recorded goal hits, duration, inputs, arena layout and route metrics. The final
frame depicts the player and the goals still on the board. It cannot show the
entire run by itself.

## Local runtime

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

## DPO preference examples

[preferences.jsonl](examples/inkling-dpo/preferences.jsonl) contains eight
synthetic preference pairs, four cleared runs and four incomplete runs.
Each row gives the same prompt and image to two alternative numeric judge
answers. `chosen` follows the game rubric and `rejected` is a deliberately
incorrect but valid-format score. The accompanying images and replays are
synthetic and can be regenerated using `python make_dpo_examples.py`.
Use these to check a training pipeline. They do not establish real gameplay
accuracy or replace preferences from actual playtests.

Load the files for TRL from `LocalCoach`:

```python
from pathlib import Path
from datasets import Image, load_dataset

root = Path("examples/inkling-dpo").resolve()
pairs = load_dataset("json", data_files=str(root / "preferences.jsonl"), split="train")
pairs = pairs.map(lambda row: {"image": str(root / row["image"])})
pairs = pairs.cast_column("image", Image())
```

## Train and deploy

Keep the replay PNGs under `data/runs/` when moving Studio exports to a training
machine. Training uses the same prompt as the installed judge. The CLI uses
a recorded PNG when available and reconstructs it from the replay otherwise.
`--check-data` checks that the prepared examples can be read without loading
model weights.

Use a supported NVIDIA CUDA machine with an Inkling-compatible Unsloth install.
On Windows, follow the Unsloth installation instructions for WSL2 or a supported
native CUDA environment. This Mac uses quantized inference weights. The
multimodal training job requires more memory than the text-only benchmark
may need, especially for DPO. See the
[Unsloth Inkling training guide](https://unsloth.ai/docs/models/inkling-2-mini/fine-tuning).

From `LocalCoach`, in that training environment:

```sh
python -m pip install -r requirements-training.txt
python train_lora.py --data data/train.jsonl --output adapters/inkling-pilot --epochs 1
python train_lora.py --dpo --data examples/inkling-dpo/preferences.jsonl --output adapters/inkling-dpo --max-steps 1
```

The first command that trains uses your human ratings. The second checks the
DPO path with synthetic examples. TRL gets multimodal inputs without truncating
image tokens. To produce an inference file, add `--export-gguf q4_k_m` to a
training command. Unsloth’s merged export may need about 150 GB of temporary
disk space. Choose a quantization that fits the device that will run it.

Copy the exported Inkling GGUF to the inference machine and select it in
**Coach options → Use fine-tuned Inkling GGUF…**. The adapter training freezes
vision layers, so use the corresponding Inkling projector. For custom exports,
use `run_inkling.py --weights FILE --projector FILE`. Evaluate on held-out
runs with `evaluate_coach.py --weights FILE --output data/evaluations/tuned.json`.
