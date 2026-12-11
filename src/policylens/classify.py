"""Trained compliance classifier, plus a fair comparison with the simple baselines.

Task
----
Given one requirement and a policy, say whether the policy covers it:
covered | partial | gap.

How an example is built
-----------------------
1. The policy is split into paragraphs.
2. The paragraphs closest to the requirement (by embedding similarity) are
   taken as the evidence: the same retrieval step the other methods use.
3. The pair (requirement, evidence) is the input; the known label is the target.

Methods compared (all see the same evidence, scored on the same rows)
---------------------------------------------------------------------
- majority : always predict the most common dev label.
- embedding: similarity thresholds, tuned on the dev policies only.
- trained  : a small cross-encoder fine-tuned on the dev policies only.

Honest reporting
----------------
- Thresholds and model are fit on dev policies. The test policies are used once.
- Synthetic policies are tidier than real ones, so FinCo (hand-written, hand
  labelled) is reported separately and should be read as the harder test.
"""
import itertools
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd

from .chunking import chunk_markdown
from .evaluate import LABELS, metrics
from .gap import DEFAULT_MODEL, label_from_score

DEFAULT_CLASSIFIER = "cross-encoder/nli-MiniLM2-L6-H768"
SKIP_STARTS = ("*Synthetic policy generated", "This document describes how the Company protects")


# ---- building examples --------------------------------------------------------
def policy_chunks(md_text):
    """Paragraph chunks of a policy, without the generator's boilerplate lines."""
    chunks = chunk_markdown(md_text)
    return [c for c in chunks if not c["text"].startswith(SKIP_STARTS)]


def build_pairs(rows, req_text, chunks, embedder, policy="", top_k=2):
    """One example per (req_id, label) row.

    rows: list of {"req_id", "label", optional "kind"}; req_text: {req_id: text}.
    """
    rows = [r for r in rows if r["req_id"] in req_text]
    if not rows or not chunks:
        return pd.DataFrame(columns=["policy", "req_id", "label", "kind", "score", "req_text", "evidence"])
    r_emb = np.asarray(embedder.encode([req_text[r["req_id"]] for r in rows], normalize_embeddings=True))
    c_emb = np.asarray(embedder.encode([c["text"] for c in chunks], normalize_embeddings=True))
    sims = r_emb @ c_emb.T
    out = []
    for i, r in enumerate(rows):
        order = np.argsort(-sims[i])[:top_k]
        out.append({
            "policy": policy,
            "req_id": r["req_id"],
            "label": r["label"],
            "kind": r.get("kind", ""),
            "score": float(sims[i, order[0]]),
            "req_text": req_text[r["req_id"]],
            "evidence": " ".join(chunks[int(j)]["text"] for j in order),
        })
    return pd.DataFrame(out)


def load_synth_pairs(req_text, embedder, split, synth_dir, top_k=2):
    """All examples of the synthetic policies whose names start with `split` (dev/test)."""
    synth_dir = Path(synth_dir)
    frames = []
    # "dev"/"test" = balanced policies (dev01..), "devp"/"testp" = partial-rich ones.
    # "dev" also loads the partial-rich dev policies as extra training data.
    pats = [f"{split}[0-9]*_labels.csv"]
    if split in ("dev",):
        pats.append(f"{split}p[0-9]*_labels.csv")
    paths = sorted({p for pat in pats for p in synth_dir.glob(pat)})
    if split in ("testp", "devp"):
        paths = sorted(synth_dir.glob(f"{split}[0-9]*_labels.csv"))
    for lab_path in paths:
        name = lab_path.name[: -len("_labels.csv")]
        md = synth_dir / f"{name}.md"
        if not md.exists():
            continue
        rows = pd.read_csv(lab_path, dtype=str).fillna("").to_dict("records")
        frames.append(build_pairs(rows, req_text, policy_chunks(md.read_text(encoding="utf-8")),
                                  embedder, policy=name, top_k=top_k))
    if not frames:
        raise FileNotFoundError(f"No {split}*_labels.csv files in {synth_dir}. Run: policylens synth ...")
    return pd.concat(frames, ignore_index=True)


def load_finco_pairs(req_text, embedder, policy_path, key_path, top_k=2):
    key = pd.read_csv(key_path, dtype=str).fillna("")
    key["label"] = key["label"].str.strip().str.lower()
    rows = key[key["label"].isin(LABELS)][["req_id", "label"]].to_dict("records")
    chunks = policy_chunks(Path(policy_path).read_text(encoding="utf-8"))
    return build_pairs(rows, req_text, chunks, embedder, policy="finco", top_k=top_k)


# ---- baselines -----------------------------------------------------------------
def majority_label(train_df):
    return train_df["label"].value_counts().idxmax()


def tune_thresholds(train_df):
    """Pick (covered_th, partial_th) that maximise macro-F1 on the TRAIN rows only."""
    best = None
    scores = train_df["score"].astype(float).tolist()
    labels = train_df["label"].tolist()
    for c, p in itertools.product(np.arange(0.30, 0.91, 0.02), np.arange(0.10, 0.81, 0.02)):
        if p >= c:
            continue
        preds = [label_from_score(s, c, p) for s in scores]
        f1 = metrics(labels, preds)["macro_f1"]
        if best is None or f1 > best[0]:
            best = (f1, round(float(c), 2), round(float(p), 2))
    return best[1], best[2]


def predict_thresholds(df, covered_th, partial_th):
    return [label_from_score(s, covered_th, partial_th) for s in df["score"].astype(float)]


# ---- trained cross-encoder -------------------------------------------------------
def _encode(tok, df, max_len):
    return tok(df["req_text"].tolist(), df["evidence"].tolist(), truncation=True,
               max_length=max_len, padding=True, return_tensors="pt")


def predict(model_dir, df, batch=16, max_len=256):
    """Return (labels, probabilities[n, 3] in LABELS order) for the rows of df."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir)
    model.eval()
    probs = []
    with torch.no_grad():
        for i in range(0, len(df), batch):
            enc = _encode(tok, df.iloc[i:i + batch], max_len)
            probs.append(torch.softmax(model(**enc).logits, dim=-1).numpy())
    probs = np.concatenate(probs) if probs else np.zeros((0, 3))
    return [LABELS[int(i)] for i in probs.argmax(axis=1)], probs


def train_classifier(train_df, val_df, model_name, out_dir, epochs=6, lr=3e-5, batch=8,
                     max_len=256, seed=7, log=print):
    """Fine-tune `model_name` as a 3-way classifier. Keeps the best epoch on val_df."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tok = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name, num_labels=3, ignore_mismatched_sizes=True,
        id2label={i: l for i, l in enumerate(LABELS)}, label2id={l: i for i, l in enumerate(LABELS)},
    )
    y = np.array([LABELS.index(l) for l in train_df["label"]])
    counts = np.bincount(y, minlength=3).clip(min=1)
    weights = torch.tensor(len(y) / (3 * counts), dtype=torch.float)
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    n_steps = max(1, epochs * int(np.ceil(len(train_df) / batch)))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: max(0.0, 1 - s / n_steps))

    best, history = -1.0, []
    for epoch in range(1, epochs + 1):
        model.train()
        order = np.random.permutation(len(train_df))
        total = 0.0
        for i in range(0, len(order), batch):
            idx = order[i:i + batch]
            enc = _encode(tok, train_df.iloc[idx], max_len)
            loss = loss_fn(model(**enc).logits, torch.tensor(y[idx]))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            total += float(loss.detach()) * len(idx)
        row = {"epoch": epoch, "train_loss": round(total / len(order), 4)}
        if val_df is not None and len(val_df):
            model.save_pretrained(out_dir / "_tmp")
            tok.save_pretrained(out_dir / "_tmp")  # predict() reloads the tokenizer from here
            preds, _ = predict(out_dir / "_tmp", val_df, max_len=max_len)
            m = metrics(val_df["label"].tolist(), preds)
            row.update(val_macro_f1=round(m["macro_f1"], 3), val_acc=round(m["accuracy"], 3))
            score = m["macro_f1"]
        else:
            score = float(epoch)  # no validation set: keep the last epoch
        history.append(row)
        log("  " + "  ".join(f"{k} {v}" for k, v in row.items()))
        if score > best:
            best = score
            model.save_pretrained(out_dir)
            tok.save_pretrained(out_dir)
    tmp = out_dir / "_tmp"
    if tmp.exists():
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
    (out_dir / "train_log.json").write_text(
        json.dumps({"model": model_name, "epochs": epochs, "lr": lr, "batch": batch,
                    "seed": seed, "train_rows": len(train_df),
                    "val_rows": 0 if val_df is None else len(val_df), "history": history},
                   indent=2), encoding="utf-8")
    return history


# ---- reporting --------------------------------------------------------------------
def confusion(true, pred):
    return pd.crosstab(pd.Series(true, name="true"), pd.Series(pred, name="predicted"),
                       dropna=False).reindex(index=LABELS, columns=LABELS, fill_value=0)


def result_row(method, eval_set, true, pred):
    m = metrics(true, pred)
    return {
        "method": method, "eval_set": eval_set, "n": len(true),
        "accuracy": round(m["accuracy"], 3), "macro_f1": round(m["macro_f1"], 3),
        "f1_covered": round(m["covered"]["f1"], 3), "f1_partial": round(m["partial"]["f1"], 3),
        "f1_gap": round(m["gap"]["f1"], 3), "n_partial": m["partial"]["support"],
    }


def results_markdown(df, notes):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(lines) + "\n\n" + "\n".join(f"- {n}" for n in notes) + "\n"
