import numpy as np

from nonsensical_studio.domain.lake.embedding_map import build_map, choose_k, kmeans, tsne


def _blobs(n: int = 20, dims: int = 16) -> np.ndarray:
    rng = np.random.default_rng(0)
    centres = np.eye(dims)[:3] * 5
    x = np.vstack([c + rng.normal(0, 0.1, (n, dims)) for c in centres])
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def test_kmeans_and_choose_k_find_three_blobs() -> None:
    x = _blobs()
    labels = choose_k(x)
    assert len(set(labels.tolist())) == 3
    assert all(len(set(labels[i * 20 : (i + 1) * 20].tolist())) == 1 for i in range(3))
    assert (kmeans(x, 3) == kmeans(x, 3)).all()  # seeded


def test_tsne_keeps_blobs_apart_and_is_reproducible() -> None:
    x = _blobs()
    y = tsne(x, perplexity=10)
    d = ((y[:, None] - y[None]) ** 2).sum(2)
    np.fill_diagonal(d, np.inf)
    blob = np.repeat(np.arange(3), 20)
    assert (blob[d.argmin(1)] == blob).all()  # every point's nearest 2D neighbour is from its own blob
    assert (choose_k(y / np.abs(y).max()) >= 0).all()
    assert np.allclose(y, tsne(x, perplexity=10))


def test_build_map_splits_modalities_and_names_image_clusters() -> None:
    x = _blobs(8)
    rows = [{"ref_id": f"e{i}", "ref_kind": "contact_sheet", "uri": f"processed/{i}.webp", "embedding": v.tolist()}
            for i, v in enumerate(x)]  # fmt: skip
    names = [{"ref_id": "p", "ref_kind": "motion", "text": "a calm walk", "embedding": x[0].tolist()}]
    out = build_map(rows + names, names)
    assert {r["modality"] for r in out} == {"image", "text"}
    image = [r for r in out if r["modality"] == "image"]
    assert len(image) == 24 and len({r["cluster"] for r in image}) == 3
    assert all(r["cluster_label"] == "a calm walk" for r in image)
    assert all(-1 <= r["x"] <= 1 and -1 <= r["y"] <= 1 for r in out)
