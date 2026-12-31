"""Runs inside ~/code/video-gen/.venv (torch, transformers), never imported by the studio.

usage: python still_identity_worker.py [--crop OUT.png] [--references K] SUBJECT REFERENCE.png ... STILL.png ...
-> one JSON line. --crop saves the first reference's subject crop: an edit model given the whole scene as its subject
picture copies nothing. --references K: the first K pictures are references, and each still scores its closest one.

Is the recurring subject the same animal in every still? OWLv2 (Apache 2.0) finds SUBJECT in each picture and
DINOv2-small (Apache 2.0) embeds the crop: DINO features separate individual animals and breeds far better than
CLIP's semantic ones. identity = cosine similarity of each crop to the closest reference crop (1 = the same picture).
A still where the subject is not found gets identity null. Pictures go through a DataLoader in batches.
"""

import json
import sys
from pathlib import Path

import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from transformers import AutoImageProcessor, AutoModel, Owlv2ForObjectDetection, Owlv2Processor

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE, loader  # noqa: E402

DETECTOR = "google/owlv2-base-patch16-ensemble"
EMBEDDER = "facebook/dinov2-small"
BATCH = 8


class Pictures(Dataset[Image.Image]):
    def __init__(self, paths: list[str]) -> None:
        self.paths = paths

    def __len__(self) -> int:
        return len(self.paths)

    def __getitem__(self, k: int) -> Image.Image:
        return Image.open(self.paths[k]).convert("RGB")


def main() -> None:
    crop_to, args = (sys.argv[2], sys.argv[3:]) if sys.argv[1] == "--crop" else ("", sys.argv[1:])
    k, args = (int(args[1]), args[2:]) if args[0] == "--references" else (1, args)
    subject, references, stills = args[0], args[1 : 1 + k], args[1 + k :]
    owl_p, owl = Owlv2Processor.from_pretrained(DETECTOR), Owlv2ForObjectDetection.from_pretrained(DETECTOR)
    dino_p, dino = AutoImageProcessor.from_pretrained(EMBEDDER), AutoModel.from_pretrained(EMBEDDER)
    owl, dino = owl.eval().to(DEVICE), dino.eval().to(DEVICE)

    vectors: list[torch.Tensor | None] = []  # per picture, references first
    for images in DataLoader(Pictures([*references, *stills]), collate_fn=list, **loader(BATCH)):
        inputs = owl_p(text=[[subject]] * len(images), images=images, return_tensors="pt").to(DEVICE)
        with torch.inference_mode():
            found = owl(**inputs)
        found.logits, found.pred_boxes = found.logits.cpu(), found.pred_boxes.cpu()  # one copy per batch
        sides = [(max(im.size), max(im.size)) for im in images]  # OWLv2 pads to a square
        hits = owl_p.post_process_grounded_object_detection(found, threshold=0.1, target_sizes=sides)
        crops = {}
        for k, (image, hit) in enumerate(zip(images, hits, strict=True)):
            if len(hit["scores"]):
                x0, y0, x1, y1 = (float(v) for v in hit["boxes"][int(hit["scores"].argmax())])
                crops[k] = image.crop((max(0, x0), max(0, y0), min(image.width, x1), min(image.height, y1)))
        if crop_to and not vectors and 0 in crops:  # the first batch holds the reference
            crops[0].save(crop_to)
        vecs = {}
        if crops:
            with torch.inference_mode():
                out = dino(**dino_p(images=list(crops.values()), return_tensors="pt").to(DEVICE)).last_hidden_state
            vecs = dict(zip(crops, torch.nn.functional.normalize(out[:, 0], dim=-1).cpu(), strict=True))
        vectors += [vecs.get(k) for k in range(len(images))]

    refs = [v for v in vectors[:k] if v is not None]
    if not refs:
        raise SystemExit(f"subject {subject!r} not found in the references {references}")
    pairs = zip(stills, vectors[k:], strict=True)
    scores = {path: None if v is None else round(max(float(v @ r) for r in refs), 4) for path, v in pairs}
    print(json.dumps({"identity": scores}), flush=True)


if __name__ == "__main__":
    main()
