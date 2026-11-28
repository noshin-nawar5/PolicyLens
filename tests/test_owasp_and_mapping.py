import numpy as np

from policylens.ingest_owasp import parse_owasp_markdown
from policylens.mapping import map_standards

MD = """# A03:2025 Software Supply Chain Failures ![icon](../assets/x.png){: style="height:80px" align="right"}

## Background.

Not a control.

## How to prevent.

There should be a patch management process in place to:

* Centrally generate and manage the Software Bill of Materials (SBOM) of your entire software.
* Reduce attack surface by removing [unused dependencies](https://x.example) and unnecessary features.

There should be a change management process to track changes to:

* CI/CD settings
* Code repositories
* Artifact repositories

Every organization must ensure an ongoing plan for monitoring and applying updates.

## Example attack scenarios.

Ignored.
"""


def test_owasp_rows_titles_and_grouping():
    rows = parse_owasp_markdown(MD, "owasp")
    assert [r["req_id"] for r in rows] == ["A03-P01", "A03-P02", "A03-P03", "A03-P04"]
    assert rows[0]["section_title"] == "Software Supply Chain Failures"  # no image markup
    assert rows[0]["text"].startswith("There should be a patch management process in place to: Centrally")
    assert "unused dependencies and" in rows[1]["text"]  # link text kept, url removed
    assert "CI/CD settings; Code repositories; Artifact repositories" in rows[2]["text"]  # short list grouped
    assert rows[3]["text"].startswith("Every organization must ensure")


class FakeEmbedder:
    def encode(self, texts, normalize_embeddings=True):
        out = np.zeros((len(texts), 32))
        for i, t in enumerate(texts):
            for w in t.lower().split():
                out[i, hash(w.strip(".,")) % 32] += 1
        n = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(n == 0, 1, n)


def test_mapping_picks_most_similar_target():
    src = [{"standard": "a", "req_id": "1", "title": "t", "text": "encrypt stored card data with strong cryptography"}]
    tgt = [
        {"standard": "b", "req_id": "X", "title": "t", "text": "holiday schedule for staff"},
        {"standard": "b", "req_id": "Y", "title": "t", "text": "stored card data must be encrypted with strong cryptography"},
    ]
    df = map_standards(src, tgt, embedder=FakeEmbedder(), top_k=2)
    assert df.iloc[0]["target_id"] == "Y" and df.iloc[0]["rank"] == 1 and len(df) == 2
