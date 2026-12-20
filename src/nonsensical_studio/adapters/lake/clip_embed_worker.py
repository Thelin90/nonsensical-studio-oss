"""CLIP ViT-L/14 embeddings for the lake's search table (docs/data-lake.md, "Explore and query").

Runs in the video-gen venv (the studio never imports torch). Text and images share one 768-dim space, so text finds
images. Two modes, both JSON lines on stdin/stdout:
  batch:  {"text": "..."} or {"image": "/path.webp"} per line in, {"embedding": [...]} per line out, then exit
  serve:  `--serve`, text only, one request per line, stays up (the explorer's embed() SQL function)
Vectors are L2-normalised, so cosine distance is 1 - dot product.
"""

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
