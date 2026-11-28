from policylens.ingest import clean_lines, parse_numbered

LINES = [
    "Guideline on ICT Security, Version 4.0 2023",
    "Chapter 5: Infrastructure Security Management",
    "5.6.3 Wi-Fi Management",
    "5.6.3.1 The Organization shall maintain an inventory of all Access Points",
    "(AP) and wireless devices.",
    "Bangladesh Bank Page | 40",
    "5.6.3.2 The Organization shall segregate the corporate network from the",
    "Wi-Fi network.",
    "5.7 Backup",
    "The Organization shall back up critical data regularly and test restores.",
    "a) daily incremental backups",
    "5.8 Short heading",
    "Chapter 7: Cloud Security Management",
    "7.1.1 There shall be a clear cloud strategy aligned with business goals.",
    "1.3.1 Introductory item that should be skipped by the chapter filter.",
]
NOISE = [r"^Guideline on ICT Security, Version 4\.0 2023$", r"^Bangladesh Bank Page \| \d+$"]


def run(keep=("5", "7")):
    return parse_numbered(clean_lines(LINES, NOISE), "bb", list(keep))


def test_headings_are_skipped_and_leaves_kept():
    ids = [r["req_id"] for r in run()]
    assert ids == ["5.6.3.1", "5.6.3.2", "5.7", "7.1.1"]


def test_wrapped_lines_join_and_noise_removed():
    r = run()[0]
    assert r["text"].endswith("(AP) and wireless devices.")
    assert "Page |" not in r["text"]


def test_section_and_chapter_are_recorded():
    r = run()[0]
    assert r["section_id"] == "5.6.3" and r["section_title"] == "Wi-Fi Management"
    assert r["chapter"].startswith("Chapter 5")


def test_two_level_leaf_with_body_is_kept_but_bare_heading_is_dropped():
    ids = [r["req_id"] for r in run()]
    assert "5.7" in ids and "5.8" not in ids


def test_chapter_filter():
    assert "1.3.1" not in [r["req_id"] for r in run()]
