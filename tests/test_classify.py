import hashlib

import numpy as np
import pandas as pd
import pytest

from policylens.classify import (build_pairs, confusion, load_synth_pairs, majority_label,
                                 policy_chunks, predict_thresholds, result_row,
                                 results_markdown, tune_thresholds)
from policylens.evaluate import LABELS


class FakeEmbedder:
    """Bag-of-words hashing embedder: similar words give similar vectors, no download."""

    def encode(self, texts, normalize_embeddings=True):
        out = np.zeros((len(texts), 64))
        for i, t in enumerate(texts):
            for w in t.lower().split():
                out[i, int(hashlib.md5(w.strip('.,').encode()).hexdigest(), 16) % 64] += 1
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


REQ = {
    "1.1": "Audit logs are reviewed daily by the security team.",
    "1.2": "Visitors are escorted at all times in the data center.",
    "1.3": "Backups are encrypted before leaving the site.",
}
POLICY = """# Orchid Wallet Information Security Policy

*Synthetic policy generated for testing PolicyLens. Orchid Wallet does not exist.*

## 1. Purpose and Scope

This document describes how the Company protects its systems and data. It applies to employees.

## 2. Logging

Audit logs are reviewed daily by the security team, and the review is signed off.

## 3. Visitors

Visitors are escorted at all times in the data center by staff.
"""


def test_policy_chunks_drop_generator_boilerplate():
    texts = [c["text"] for c in policy_chunks(POLICY)]
    assert len(texts) == 2
    assert not any("Synthetic policy" in t or "describes how" in t for t in texts)


def test_build_pairs_retrieves_the_matching_paragraph():
    rows = [{"req_id": "1.1", "label": "covered"}, {"req_id": "1.2", "label": "covered"},
            {"req_id": "9.9", "label": "gap"}]  # unknown id is skipped
    df = build_pairs(rows, REQ, policy_chunks(POLICY), FakeEmbedder(), policy="p", top_k=1)
    assert list(df["req_id"]) == ["1.1", "1.2"]
    assert "audit logs" in df.loc[0, "evidence"].lower()
    assert "escorted" in df.loc[1, "evidence"]
    assert (df["score"] > 0).all()


def test_load_synth_pairs_reads_dev_and_test_separately(tmp_path):
    for name, labels in [("dev01", "covered"), ("dev02", "gap"), ("test01", "covered")]:
        (tmp_path / f"{name}.md").write_text(POLICY, encoding="utf-8")
        pd.DataFrame({"req_id": ["1.1", "1.2"], "label": [labels, labels],
                      "kind": [labels, labels]}).to_csv(tmp_path / f"{name}_labels.csv", index=False)
    dev = load_synth_pairs(REQ, FakeEmbedder(), "dev", tmp_path)
    test = load_synth_pairs(REQ, FakeEmbedder(), "test", tmp_path)
    assert set(dev["policy"]) == {"dev01", "dev02"} and set(test["policy"]) == {"test01"}
    with pytest.raises(FileNotFoundError):
        load_synth_pairs(REQ, FakeEmbedder(), "nothing", tmp_path)


def test_threshold_tuning_uses_train_rows_and_beats_majority():
    df = pd.DataFrame({
        "score": [0.9, 0.85, 0.8, 0.57, 0.53, 0.49, 0.2, 0.15, 0.1, 0.05],
        "label": ["covered"] * 3 + ["partial"] * 3 + ["gap"] * 4,
    })
    cov, par = tune_thresholds(df)
    assert par < cov
    assert predict_thresholds(df, cov, par) == df["label"].tolist()
    assert majority_label(df) == "gap"


def test_result_row_and_markdown_and_confusion():
    true = ["covered", "gap", "gap", "partial"]
    pred = ["covered", "gap", "partial", "partial"]
    row = result_row("m", "set", true, pred)
    assert row["n"] == 4 and row["accuracy"] == 0.75 and row["n_partial"] == 1
    md = results_markdown(pd.DataFrame([row]), ["a note"])
    assert md.startswith("| method |") and "- a note" in md
    cm = confusion(true, pred)
    assert list(cm.index) == LABELS and cm.values.sum() == 4


def test_train_and_predict_smoke_with_a_tiny_local_model(tmp_path):
    pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    from policylens.classify import predict, train_classifier

    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"] + list(
        "the company logs audit visitors escorted backups encrypted review daily data center".split())
    (tmp_path / "vocab.txt").write_text("\n".join(vocab), encoding="utf-8")
    tok = transformers.BertTokenizerFast(vocab_file=str(tmp_path / "vocab.txt"))
    cfg = transformers.BertConfig(vocab_size=len(vocab), hidden_size=16, num_hidden_layers=1,
                                  num_attention_heads=2, intermediate_size=32,
                                  max_position_embeddings=64)
    base = tmp_path / "tiny"
    transformers.BertForSequenceClassification(cfg).save_pretrained(base)
    tok.save_pretrained(base)

    rows = []
    for i in range(12):
        lab = LABELS[i % 3]
        rows.append({"req_text": "audit logs review", "evidence": "the company reviews audit logs daily",
                     "label": lab})
    df = pd.DataFrame(rows)
    out = tmp_path / "model"
    history = train_classifier(df.iloc[:9], df.iloc[9:], str(base), out, epochs=2, batch=4,
                               max_len=32, log=lambda *_: None)
    assert len(history) == 2 and (out / "train_log.json").exists()
    labels, probs = predict(out, df, max_len=32)
    assert len(labels) == 12 and set(labels) <= set(LABELS)
    assert probs.shape == (12, 3) and np.allclose(probs.sum(axis=1), 1, atol=1e-4)


def test_plain_and_partial_rich_policies_are_loaded_separately(tmp_path):
    for name in ["dev01", "devp01", "test01", "testp01"]:
        (tmp_path / f"{name}.md").write_text(POLICY, encoding="utf-8")
        pd.DataFrame({"req_id": ["1.1"], "label": ["covered"], "kind": ["covered"]}).to_csv(
            tmp_path / f"{name}_labels.csv", index=False)
    emb = FakeEmbedder()
    assert set(load_synth_pairs(REQ, emb, "dev", tmp_path)["policy"]) == {"dev01", "devp01"}
    assert set(load_synth_pairs(REQ, emb, "test", tmp_path)["policy"]) == {"test01"}
    assert set(load_synth_pairs(REQ, emb, "testp", tmp_path)["policy"]) == {"testp01"}
