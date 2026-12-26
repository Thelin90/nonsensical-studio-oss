"""Stray marks in a still: a signature, watermark or caption the image model drew near an edge."""

Box = tuple[float, float, float, float]
QUERIES = ("a signature", "handwritten text", "a watermark", "printed text", "a logo")


def stray_marks(
    hits: list[tuple[float, Box]],
    width: int,
    height: int,
    min_score: float = 0.15,
    edge: float = 0.08,
    max_area: float = 0.03,
) -> list[Box]:
    """Boxes of confident, small detections in the top or bottom `edge` band, where image models sign; text inside
    the scene (a sign, a badge) stays."""
    marks = []
    for score, (x0, y0, x1, y1) in hits:
        small = (x1 - x0) * (y1 - y0) / (width * height) < max_area
        near_edge = min(y0 / height, 1 - y1 / height) < edge
        if score >= min_score and small and near_edge:
            marks.append((x0, y0, x1, y1))
    return marks
