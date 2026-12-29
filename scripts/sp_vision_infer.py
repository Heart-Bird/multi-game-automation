"""One-shot local Qwen3-VL CPU analysis for Silver Palace failures.

This file is executed with the dedicated vision venv Python, never with
OK-SPA's worker venv.  It writes a normalized JSON file and exits; the worker
does not receive any actions from the result.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
os.environ.setdefault("USE_HUB_KERNELS", "NO")

from sp_vision_fallback import (  # noqa: E402
    SYSTEM_PROMPT,
    VISION_MODEL_LABEL,
    _clean,
    _write_json,
    extract_json_object,
    failure_user_prompt,
    normalize_analysis,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--context-json", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--threads", type=int, default=12)
    args = parser.parse_args()
    out_path = Path(args.out)
    started = time.monotonic()
    load_seconds = generate_seconds = None
    model_label = VISION_MODEL_LABEL
    backend_name = "local_unknown"
    try:
        context = json.loads(
            Path(args.context_json).read_text(encoding="utf-8-sig")
        )
        from PIL import Image
        import torch
        torch.set_num_threads(max(1, int(args.threads)))
        torch.set_grad_enabled(False)
        device_mode = os.environ.get("SP_VISION_DEVICE", "auto").strip().lower()
        allow_cpu = os.environ.get("SP_VISION_ALLOW_CPU", "").strip().lower() in (
            "1", "true", "yes",
        )
        if (not torch.cuda.is_available() and device_mode != "cpu"
                and not allow_cpu):
            raise RuntimeError(
                "CUDA unavailable; slow CPU visual fallback is disabled by "
                "default (set SP_VISION_DEVICE=cpu or SP_VISION_ALLOW_CPU=1 "
                "to allow it)."
            )
        if torch.cuda.is_available():
            try:
                min_free_mb = int(
                    os.environ.get("SP_VISION_MIN_FREE_VRAM_MB", "4500")
                )
            except ValueError:
                min_free_mb = 4500
            free_bytes, _ = torch.cuda.mem_get_info()
            free_mb = int(free_bytes // (1024 * 1024))
            if free_mb < min_free_mb:
                raise RuntimeError(
                    f"insufficient free GPU memory for visual fallback: "
                    f"{free_mb} MB < {min_free_mb} MB"
                )
        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

        model_path = str(Path(args.model))
        use_cuda = (
            torch.cuda.is_available()
            and device_mode not in ("cpu", "off", "0", "false")
        )
        if use_cuda:
            try:
                from transformers import BitsAndBytesConfig
                print(
                    "vision: loading Qwen3-VL 4-bit on CUDA ...",
                    file=sys.stderr, flush=True,
                )
                quantization = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=torch.bfloat16,
                    bnb_4bit_use_double_quant=True,
                )
                model = Qwen3VLForConditionalGeneration.from_pretrained(
                    model_path,
                    quantization_config=quantization,
                    device_map="auto",
                    low_cpu_mem_usage=True,
                )
                model_label = "Qwen3-VL-4B-Instruct (local GPU 4-bit)"
                backend_name = "local_gpu_4bit"
            except Exception:
                traceback.print_exc()
                if not allow_cpu:
                    raise
                use_cuda = False
        if not use_cuda:
            print(
                "vision: loading Qwen3-VL bfloat16 on CPU (slow opt-in path)",
                file=sys.stderr, flush=True,
            )
            model = Qwen3VLForConditionalGeneration.from_pretrained(
                model_path,
                dtype=torch.bfloat16,
                device_map="cpu",
                low_cpu_mem_usage=True,
            )
            model_label = VISION_MODEL_LABEL
            backend_name = "local_cpu"
        processor = AutoProcessor.from_pretrained(model_path)
        load_seconds = round(time.monotonic() - started, 1)
        print(f"vision: model loaded in {load_seconds}s", file=sys.stderr, flush=True)

        image = Image.open(args.image).convert("RGB")
        width, height = image.size
        messages = [
            {
                "role": "system",
                "content": [{"type": "text", "text": SYSTEM_PROMPT}],
            },
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {
                        "type": "text",
                        "text": failure_user_prompt(context, width, height),
                    },
                ],
            },
        ]
        inputs = processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
        )
        inputs = inputs.to(model.device)
        prompt_tokens = int(inputs["input_ids"].shape[-1])
        print(
            f"vision: generating from {prompt_tokens} prompt tokens ...",
            file=sys.stderr, flush=True,
        )
        generated_started = time.monotonic()
        with torch.inference_mode():
            generated_ids = model.generate(
                **inputs,
                max_new_tokens=int(args.max_new_tokens),
                do_sample=False,
            )
        generate_seconds = round(time.monotonic() - generated_started, 1)
        print(
            f"vision: generated in {generate_seconds}s",
            file=sys.stderr, flush=True,
        )
        new_tokens = [
            row[prompt_tokens:]
            for row in generated_ids
        ]
        raw_text = processor.batch_decode(
            new_tokens,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )[0]
        analysis = normalize_analysis(
            extract_json_object(raw_text),
            width=width,
            height=height,
            model=model_label,
            load_seconds=load_seconds,
            generate_seconds=generate_seconds,
        )
        analysis["prompt_tokens"] = prompt_tokens
        analysis["backend"] = backend_name
        analysis["device"] = "cuda" if use_cuda else "cpu"
        analysis["total_seconds"] = round(time.monotonic() - started, 1)
        _write_json(out_path, analysis)
        return 0
    except Exception as exc:
        traceback.print_exc()
        raw_excerpt = _clean(locals().get("raw_text", ""), 1200)
        result = {
            "available": False,
            "model": model_label,
            "backend": backend_name,
            "error": f"{type(exc).__name__}: {_clean(str(exc), 300)}",
            "load_seconds": load_seconds,
            "generate_seconds": generate_seconds,
            "total_seconds": round(time.monotonic() - started, 1),
        }
        if raw_excerpt:
            result["raw_excerpt"] = raw_excerpt
        _write_json(out_path, result)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
