"""CLIP ViT-L/14 embeddings for the lake's search table; runs in the video-gen venv. JSON lines in and out:
{"text"} or {"image"} -> {"embedding"} (L2-normalised), then exit; `--serve` stays up for text (the explorer)."""

import json
import sys

import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

MODEL = "openai/clip-vit-large-patch14"


def main() -> None:
    torch.set_num_threads(2)
    model = CLIPModel.from_pretrained(MODEL).eval()
    processor = CLIPProcessor.from_pretrained(MODEL)
    serve = "--serve" in sys.argv
    if serve:
        print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        item = json.loads(line)
        with torch.no_grad():
            if "image" in item:
                with Image.open(item["image"]) as im:
                    inputs = processor(images=im.convert("RGB"), return_tensors="pt")
                # pooled output -> projection, spelled out: get_*_features changed return type across versions
                vec = model.visual_projection(model.vision_model(**inputs).pooler_output)
            else:
                inputs = processor(text=[item["text"]], return_tensors="pt", padding=True, truncation=True)
                vec = model.text_projection(model.text_model(**inputs).pooler_output)
        vec = torch.nn.functional.normalize(vec, dim=-1)[0]
        print(json.dumps({"embedding": [round(float(x), 6) for x in vec]}), flush=True)


if __name__ == "__main__":
    main()
