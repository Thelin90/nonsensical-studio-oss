"""Runs in ~/code/vlm/.venv (mlx-vlm): one vision-language answer from Qwen3-VL on Apple silicon.

usage: python qwen_vl_worker.py MODEL PROMPT_FILE IMAGE [IMAGE...]  -> prints {"text": "..."} on one line.
The studio never imports mlx; it runs this script (see adapters/llm/qwen_vl.py).
"""

import json
import sys
from pathlib import Path

from mlx_vlm import generate, load
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config


def main() -> None:
    model_path, prompt_file, *images = sys.argv[1:]
    model, processor = load(model_path)
    config = load_config(model_path)
    text = Path(prompt_file).read_text()
    prompt = apply_chat_template(processor, config, text, num_images=len(images))
    out = generate(model, processor, prompt, images, max_tokens=3000, temperature=0.0, verbose=False)
    print(json.dumps({"text": getattr(out, "text", out)}))


if __name__ == "__main__":
    main()
