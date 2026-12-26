"""CLIP ViT-L/14 embeddings for the lake's search table; runs in the video-gen venv. JSON lines in and out:
{"text"} or {"image"} -> {"embedding"} (L2-normalised) in input order; `--serve` answers text lines one by one."""

import json
import sys
from pathlib import Path
from typing import Any

import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from transformers import CLIPModel, CLIPProcessor

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE, HALF, loader  # noqa: E402

MODEL = "openai/clip-vit-large-patch14"
DTYPE = HALF  # half precision stays within 1e-3 cosine of fp32
BATCH = 32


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
        for rows in DataLoader(Inputs(items, kind), collate_fn=list, **loader(BATCH)):
            indices, values = zip(*rows, strict=True)
            for i, vec in zip(indices, embed(model, processor, kind, list(values)), strict=True):
                out[i] = line(vec)
    print("\n".join(out), flush=True)


if __name__ == "__main__":
    main()
