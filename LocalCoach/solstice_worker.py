"""Generate one 32×32 patrol and moss pair with the pinned Solstice ONNX models."""
import base64
import json
import os
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


def generate(root, seed, prompts):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    encoder = ort.InferenceSession(root / "prism.onnx", options, providers=["CPUExecutionProvider"])
    model = ort.InferenceSession(root / "solstice.onnx", options, providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=64)
    tokenizer.enable_padding(length=64, pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    captions = tokenizer.encode_batch([f"pixel art, 32px, {prompt}" for prompt in prompts])
    ids = np.asarray([caption.ids for caption in captions], dtype=np.int64)
    mask = np.asarray([caption.attention_mask for caption in captions], dtype=np.int64)
    tokens, pool = encoder.run(["tokens", "pool"], {"input_ids": ids, "attention_mask": mask})
    pixels = np.random.default_rng(seed).standard_normal((2, 4, 32, 32), dtype=np.float32)
    feed = {"pool": pool, "tokens": tokens, "mask": mask.astype(bool), "w": np.full(2, 4, np.float32)}
    # The Turbo 20-step velocity model uses Euler integration from t=1 to t=0.
    for step in range(20):
        feed.update(x=pixels, t=np.full(2, (20 - step) / 20, np.float32))
        pixels -= model.run(["v"], feed)[0] / 20
    return tuple(sprite(draw, palette) for draw, palette in zip(pixels, PALETTES))


PALETTES = np.array([
    [(102, 28, 60), (169, 51, 75), (223, 71, 83), (255, 116, 100), (255, 206, 164)],
    [(37, 66, 46), (53, 89, 58), (74, 115, 70), (102, 145, 83), (139, 171, 100)],
], dtype=np.uint8)


def sprite(pixels, palette):
    opaque = pixels[3] > 0
    if not np.isfinite(pixels).all() or not 51 <= opaque.sum() <= 870:
        raise ValueError("Solstice returned an empty or full-frame sprite.")
    # Keep patrols red and moss green so the two remain readable at game scale.
    rgb = np.clip((pixels[:3] + 1) / 2, 0, 1)
    shade = np.minimum((np.average(rgb, axis=0, weights=(0.21, 0.72, 0.07)) * 5).astype(int), 4)
    rgba = np.zeros((32, 32, 4), np.uint8)
    rgba[opaque, :3] = palette[shade[opaque]]
    rgba[opaque, 3] = 255
    return base64.b64encode(rgba.tobytes()).decode("ascii")


if __name__ == "__main__":
    if hasattr(os, "nice"):
        try:
            os.nice(5)
        except PermissionError:
            pass
    request = json.load(sys.stdin)
    patrol, moss = generate(Path(sys.argv[1]), request["seed"], request["prompts"])
    print(json.dumps({"patrol": patrol, "moss": moss}))
