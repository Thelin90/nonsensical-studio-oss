from nonsensical_studio.config import REFERENCE_LICENCES
from nonsensical_studio.domain.research.references import file_name, fresh, licence_ok, not_gathered


def test_open_licences_pass_and_nc_nd_sa_fail() -> None:
    kept = ["Public domain", "PD-US", "PD-old-70", "CC0", "CC BY 4.0", "CC-BY-2.0", "No known restrictions"]
    refused = ["CC BY-SA 4.0", "CC BY-NC 2.0", "CC BY-ND 3.0", "All rights reserved", ""]
    assert all(licence_ok(x, REFERENCE_LICENCES) for x in kept)
    assert not any(licence_ok(x, REFERENCE_LICENCES) for x in refused)


def test_fresh_drops_listed_urls_repeats_and_closed_licences() -> None:
    pics = [{"url": u, "licence": lic} for u, lic in [("a", "CC0"), ("b", "CC0"), ("b", "CC0"), ("c", "CC BY-SA 4.0")]]
    assert [p["url"] for p in fresh(pics, [{"url": "a"}], REFERENCE_LICENCES)] == ["b"]


def test_only_a_named_real_subject_is_gathered() -> None:
    assert not_gathered(True, "a subject") == ""
    assert "fictional" in not_gathered(False, "a subject")
    assert "neither real nor fictional" in not_gathered(None, "a subject")
    assert "no name" in not_gathered(True, " ")


def test_file_name_keeps_a_picture_suffix() -> None:
    assert file_name("ab" * 32, "https://x/y/Photo.PNG") == "ab" * 8 + ".png"
    assert file_name("ab" * 32, "https://x/y/item?id=1") == "ab" * 8 + ".jpg"
