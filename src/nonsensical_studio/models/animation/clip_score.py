from dataclasses import dataclass


@dataclass(frozen=True)
class ClipScore:
    """How good an animated clip is, compared with the still it was made from (see clip_score_worker.py)."""

    regrowth: float  # increase in strongly red pixels, share of frame; 0 unless the subject is missing a part
    head: float  # rise in CLIP "missing part is back" probability (parts growing back: 0.55+); 0 unless one is missing
    motion: float  # mean optical flow, px per frame at 256 px wide
    drift: float  # lowest CLIP similarity of any frame to the still
    aesthetic: float  # LAION aesthetic score, 1-10
    sharpness: float  # detail relative to the still (1 = as sharp)
    grow: float = 1.0  # largest subject area over the clip / area in frame 1 (1 = no subject tracked)
    shrink: float = 1.0  # smallest subject area over the clip / area in frame 1
    peak_motion: float = 1.0  # mean over frames of the 99th percentile of flow: frozen shots stay below ~0.3
    restyle: float = 0.0  # |saturation change| frame 0 -> 6 (0-255): a model repainting the still (FastWan +30)
    jitter: float = 0.0  # mean |second difference| of the subject's mask area x100 (reported, not gated yet)
    subject_motion: float = 1.0  # flow inside the subject's mask / flow outside it
    identity: float = 1.0  # lowest DINOv2 similarity of the subject's crop to the reference picture
    identity_drop: float = 0.0  # fall in that similarity from frame 1: the subject turning into another animal
