"""CLIP ViT-L/14 embeddings for the lake's search table; runs in the video-gen venv. JSON lines in and out:
{"text"} or {"image"} -> {"embedding"} (L2-normalised) in input order; `--serve` answers text lines one by one."""

import json
import sys
from typing import Any

import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from transformers import CLIPModel, CLIPProcessor

MODEL = "openai/clip-vit-large-patch14"
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
DTYPE = torch.float16 if DEVICE == "mps" else torch.float32  # fp16 stays within 1e-3 cosine of fp32
BATCH = 32  # num_workers=0: each loader process re-imports transformers, slower than decoding in line


class Inputs(Dataset[tuple[int, Any]]):
    """The items of one kind as (input index, decoded image or text)."""

    def __init__(self, items: list[dict[str, str]], kind: str) -> None:
        self.rows = [(i, item[kind]) for i, item in enumerate(items) if kind in item]
        self.kind = kind

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, k: int) -> tuple[int, Any]:
        i, value = self.rows[k]
        return i, Image.open(value).convert("RGB") if self.kind == "image" else value


def embed(model: CLIPModel, processor: CLIPProcessor, kind: str, values: list[Any]) -> torch.Tensor:
    if kind == "text":
        inputs = processor(text=values, return_tensors="pt", padding=True, truncation=True).to(DEVICE)
        tower, projection = model.text_model, model.text_projection
    else:
        inputs = processor(images=values, return_tensors="pt").to(DEVICE, DTYPE)
        tower, projection = model.vision_model, model.visual_projection
    with torch.inference_mode():  # pooled output -> projection: get_*_features changed return type across versions
        vec = projection(tower(**inputs).pooler_output)
    return torch.nn.functional.normalize(vec.float(), dim=-1).cpu()


def line(vec: torch.Tensor) -> str:
    return json.dumps({"embedding": [round(x, 6) for x in vec.tolist()]})


def main() -> None:
    torch.set_num_threads(2)
    model = CLIPModel.from_pretrained(MODEL, torch_dtype=DTYPE, attn_implementation="sdpa").eval().to(DEVICE)
    processor = CLIPProcessor.from_pretrained(MODEL)
    if "--serve" in sys.argv:
        print(json.dumps({"ready": True}), flush=True)
        for text in sys.stdin:
            print(line(embed(model, processor, "text", [json.loads(text)["text"]])[0]), flush=True)
        return
    items = [json.loads(text) for text in sys.stdin if text.strip()]
    out = [""] * len(items)
    for kind in ("image", "text"):
        for rows in DataLoader(Inputs(items, kind), batch_size=BATCH, collate_fn=list):
            indices, values = zip(*rows, strict=True)
            for i, vec in zip(indices, embed(model, processor, kind, list(values)), strict=True):
                out[i] = line(vec)
    print("\n".join(out), flush=True)


if __name__ == "__main__":
    main()
