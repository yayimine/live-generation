"""Prepare and train image-and-text Inkling 2 Mini LoRA adapters."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from arena_image import render_arena
from inkling_judge import judge_prompt
from protocol import validate_rating
from prepare_map_dpo import preference_rows

BASE = "unsloth/Inkling-2-Mini"


def training_rows(path, preferences=False):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if preferences:
            yield {**row, "image": {"bytes": (path.parent / row["image"]).read_bytes(), "path": None}}
            continue
        run = row["run"]
        replay_dir = path.parent / "runs"
        candidate = replay_dir / f"{run['id']}.png"
        png = candidate.read_bytes() if candidate.parent == replay_dir and candidate.is_file() else render_arena(run)
        yield {
            "image": {"bytes": png, "path": None},
            "prompt": [{"role": "user", "content": [
                {"type": "image"}, {"type": "text", "text": judge_prompt(run)},
            ]}],
            "completion": [{"role": "assistant", "content": [
                {"type": "text", "text": json.dumps(validate_rating(row["review"]), separators=(",", ":"))},
            ]}],
        }


def materialize_dataset(rows, folder):
    from datasets import Image, load_dataset

    manifest = folder / "training.jsonl"
    with manifest.open("w", encoding="utf-8") as output:
        for index, row in enumerate(rows):
            image = folder / f"{index}.png"
            image.write_bytes(row["image"]["bytes"])
            output.write(json.dumps(dict(row, image=str(image))) + "\n")
    dataset = load_dataset("json", data_files=str(manifest), split="train",
                           cache_dir=str(folder / "cache"))
    return dataset.cast_column("image", Image())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--context", type=int, default=2048, help="Maximum example tokens, checked without truncation")
    parser.add_argument("--max-steps", type=int, default=-1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dpo", action="store_true", help="Train on multimodal preference JSONL")
    mode.add_argument("--map-dpo", action="store_true", help="Train on text-only map recipe preferences")
    parser.add_argument("--check-data", action="store_true", help="Validate data without loading weights")
    parser.add_argument("--export-gguf", help="Also export a merged GGUF using this quantization, e.g. q4_k_m")
    args = parser.parse_args()
    rows = list(preference_rows(args.data) if args.map_dpo else training_rows(args.data, args.dpo))
    if not rows:
        parser.error("The dataset has no examples.")
    kind = "map preference" if args.map_dpo else "image-and-text"
    print(f"Prepared {len(rows)} Inkling {kind} examples.", flush=True)
    if args.check_data:
        return
    if args.output is None:
        parser.error("--output is required when training.")
    if sys.platform == "darwin":
        parser.error("Train in the NVIDIA CUDA environment described in INKLING-JUDGE.md.")
    if args.output.exists():
        parser.error("Choose a new output folder.")
    try:
        import unsloth
    except ImportError:
        parser.error("Install the Inkling CUDA training environment in INKLING-JUDGE.md.")
    import torch
    if not torch.cuda.is_available():
        parser.error("Inkling training requires a supported NVIDIA CUDA device. See INKLING-JUDGE.md.")
    if args.map_dpo:
        train(args, rows, parser, unsloth)
    else:
        with TemporaryDirectory(prefix="cube-coach-training-") as folder:
            train(args, materialize_dataset(rows, Path(folder)), parser, unsloth)


def train(args, dataset, parser, unsloth):
    from copy import deepcopy
    from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer

    model, processor = unsloth.FastModel.from_pretrained(
        model_name=BASE, max_seq_length=args.context, load_in_4bit=True, full_finetuning=False,
    )
    model = unsloth.FastModel.get_peft_model(
        model, finetune_vision_layers=False, finetune_language_layers=True,
        finetune_attention_modules=True, finetune_mlp_modules=False,
        r=8, lora_alpha=8, lora_dropout=0, bias="none", use_gradient_checkpointing="unsloth",
    )
    processing = processor
    if args.map_dpo:
        from datasets import Dataset

        processing = getattr(processor, "tokenizer", processor)
        marker = "CUBEMAP_COMPLETION_SLOT"
        formatted = []
        for index, row in enumerate(dataset, start=1):
            dialogue = [
                {"role": "user", "content": [{"type": "text", "text": row["prompt"]}]},
                {"role": "assistant", "content": [{"type": "text", "text": marker}]},
            ]
            template = processor.apply_chat_template(dialogue, tokenize=False)
            if template.count(marker) != 1:
                parser.error("The Inkling chat template did not preserve the map completion.")
            prefix, suffix = template.split(marker)
            example = dict(prompt=prefix, chosen=row["chosen"] + suffix, rejected=row["rejected"] + suffix)
            for field in ("chosen", "rejected"):
                if len(processing(prefix + example[field], add_special_tokens=False)["input_ids"]) > args.context:
                    parser.error(f"Example {index} exceeds --context. Increase it and retry.")
            formatted.append(example)
        dataset = Dataset.from_list(formatted)
    else:
        # Check lengths without truncating either the image or the response.
        for index, row in enumerate(dataset, start=1):
            for field in (("chosen", "rejected") if args.dpo else ("completion",)):
                messages = deepcopy(row["prompt"] + row[field])
                for part in messages[0]["content"]:
                    if part["type"] == "image":
                        part["image"] = row["image"]
                inputs = processor.apply_chat_template(messages, tokenize=True, return_dict=True)
                if len(inputs["input_ids"][0]) > args.context:
                    parser.error(f"Example {index} exceeds --context. Increase it and retry.")

    settings = dict(output_dir=str(args.output), num_train_epochs=args.epochs,
                    max_steps=args.max_steps, max_length=None, per_device_train_batch_size=1,
                    gradient_accumulation_steps=4, learning_rate=1e-4,
                    optim="adamw_8bit", logging_steps=1, report_to="none")
    if args.dpo or args.map_dpo:
        trainer = DPOTrainer(model=model, processing_class=processing,
                             args=DPOConfig(**settings), train_dataset=dataset)
    else:
        trainer = SFTTrainer(model=model, processing_class=processor,
                             args=SFTConfig(completion_only_loss=True, **settings), train_dataset=dataset)
    trainer.train()
    trainer.save_model(str(args.output))
    processor.save_pretrained(str(args.output))
    if args.export_gguf:
        model.save_pretrained_gguf(str(args.output / "gguf"), processor,
                                  quantization_method=args.export_gguf)


if __name__ == "__main__":
    main()
