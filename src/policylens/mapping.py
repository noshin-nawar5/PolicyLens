"""Cross-standard mapping: for each control in one standard, find the most
similar controls in another (for example Bangladesh Bank -> PCI DSS).

These are suggestions ranked by embedding similarity. Similar wording is not
the same as equivalent obligations, so a person must confirm each mapping.
"""
import numpy as np
import pandas as pd

from .gap import DEFAULT_MODEL, get_embedder, similarity_matrix


def map_standards(source, target, model_name=DEFAULT_MODEL, top_k=3,
                  min_score=0.0, embedder=None):
    """Return one row per (source control, rank) with the matching target control."""
    if not source or not target:
        raise ValueError("Both standards need parsed requirements (run `policylens ingest`).")
    embedder = embedder or get_embedder(model_name)
    sims = similarity_matrix(source, target, embedder)
    rows = []
    for i, s in enumerate(source):
        for rank, j in enumerate(np.argsort(-sims[i])[:top_k], start=1):
            score = float(sims[i, j])
            if score < min_score:
                continue
            t = target[int(j)]
            rows.append(
                {
                    "source_standard": s.get("standard", ""),
                    "source_id": s["req_id"],
                    "source_title": s["title"],
                    "rank": rank,
                    "target_standard": t.get("standard", ""),
                    "target_id": t["req_id"],
                    "target_title": t["title"],
                    "score": round(score, 3),
                    "source_text": s["text"],
                    "target_text": t["text"],
                }
            )
    return pd.DataFrame(rows)
