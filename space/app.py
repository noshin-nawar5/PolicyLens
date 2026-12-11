"""PolicyLens demo (Hugging Face Space).

Compares a security policy with a list of requirements using two methods side by
side: similarity thresholds and a small trained cross-encoder. A review aid, not
an audit verdict.
"""
import hashlib
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from policylens.classify import build_pairs, policy_chunks, predict
from policylens.gap import DEFAULT_MODEL, get_embedder, label_from_score

HERE = Path(__file__).parent
MODEL_DIR = HERE / "models" / "classifier"      # used if the weights sit next to the app
MODEL_REPO = "noshin-nawar/policylens-classifier"  # otherwise downloaded from Hugging Face
OWASP = HERE / "data" / "owasp-top10-2025.json"
SAMPLES = {
    "FinCo (hand-written fictional policy)": HERE / "samples" / "finco_policy.md",
    "Synthetic policy (machine-generated)": HERE / "samples" / "synthetic_policy_example.md",
}
COLORS = {"covered": "#c8e6c9", "partial": "#fff3c4", "gap": "#ffcdd2"}
EXAMPLE_REQUIREMENTS = [
    "Every code change is reviewed by a second person before it is released.",
    "Developers complete secure coding training when they join and at least once a year.",
    "Live customer data is never used in development or test environments.",
    "Changes to production need a documented approval and a tested rollback plan.",
    "Security vulnerabilities are fixed within a set time that depends on their severity.",
    "Third-party libraries are listed in an inventory and updated when security fixes are released.",
    "Web applications are protected against common attacks such as injection and cross-site scripting.",
    "Penetration testing is performed at least once a year and after major changes.",
    "Wireless access points are inventoried and each one has a documented business reason.",
    "Audit logs are kept for at least twelve months, with the last three months available immediately.",
    "A named executive is accountable for information security.",
    "Users are given guidance on how often and when to change their passwords.",
]
MAX_POLICY_CHARS = 30_000
MAX_REQS = 120

st.set_page_config(page_title="PolicyLens demo", layout="wide")
st.title("PolicyLens")
st.caption("Compare a security policy with requirements: covered, partial or gap. "
           "A review aid for a human reviewer, not an audit or compliance verdict.")

st.warning(
    "**Read this first.** The trained model was fitted on machine-written policies for "
    "PCI DSS-style requirements. On those it reaches about 78% accuracy, but on a "
    "hand-written policy it did **not** work (see *About this demo*). On OWASP or your own "
    "text it has not been checked at all. Treat every label as a suggestion. "
    "This is a public page: do not paste confidential policies."
)


@st.cache_resource(show_spinner="Loading the embedding model (first run only)...")
def embedder():
    return get_embedder(DEFAULT_MODEL)


@st.cache_resource(show_spinner="Downloading the trained model (first run only)...")
def model_path():
    """Folder holding the trained classifier, or None if it cannot be found."""
    if MODEL_DIR.exists():
        return str(MODEL_DIR)
    try:
        from huggingface_hub import snapshot_download
        return snapshot_download(MODEL_REPO)
    except Exception:  # offline, repo missing, etc.: fall back to the similarity method only
        return None


@st.cache_data(show_spinner="Reading the policy...")
def analyse(policy_text, req_rows_json):
    rows = json.loads(req_rows_json)
    req_text = {r["req_id"]: r["text"] for r in rows}
    pairs = build_pairs([{"req_id": r["req_id"], "label": ""} for r in rows], req_text,
                        policy_chunks(policy_text), embedder(), policy="demo", top_k=2)
    if pairs.empty:
        return pairs
    mp = model_path()
    if mp:
        labels, probs = predict(mp, pairs)
        pairs["model"] = labels
        pairs["model_conf"] = probs.max(axis=1).round(2)
    return pairs


# ---- inputs -----------------------------------------------------------------
left, right = st.columns(2)
with left:
    st.subheader("1. Policy")
    choice = st.radio("Policy source", list(SAMPLES) + ["Upload a file", "Paste text"])
    if choice in SAMPLES:
        policy_text = SAMPLES[choice].read_text(encoding="utf-8")
    elif choice == "Upload a file":
        up = st.file_uploader("A .md or .txt policy", type=["md", "txt"])
        policy_text = up.read().decode("utf-8", errors="ignore") if up else ""
    else:
        policy_text = st.text_area("Policy text (headings with #, paragraphs separated by a blank line)",
                                   height=200)
    policy_text = policy_text[:MAX_POLICY_CHARS]

with right:
    st.subheader("2. Requirements")
    EX = "Example requirements (short, written for this demo)"
    src = st.radio("Requirement source", [EX, "OWASP Top 10:2025 prevention controls", "Type my own"])
    if src == EX:
        reqs = [{"req_id": f"E{i + 1}", "text": t} for i, t in enumerate(EXAMPLE_REQUIREMENTS)]
        st.caption("Generic one-line controls in my own words, not quotes from any standard. "
                   "They suit the two sample policies. Nobody has labelled the right answers, so judge the "
                   "output yourself.")
    elif src.startswith("OWASP"):
        owasp = json.loads(OWASP.read_text(encoding="utf-8"))
        cats = sorted({f"{r['section_id']} {r['section_title']}" for r in owasp})
        pick = st.multiselect("Categories (leave empty for a small default set)", cats)
        chosen = [r for r in owasp if f"{r['section_id']} {r['section_title']}" in pick] or \
                 [r for r in owasp if r["section_id"] in ("A01", "A07")]
        reqs = [{"req_id": r["req_id"], "text": r["text"]} for r in chosen][:MAX_REQS]
        st.caption("OWASP Top 10:2025, CC BY 3.0, OWASP Foundation.")
    else:
        raw = st.text_area("One requirement per line", height=200,
                           value="Passwords must be changed at least every 90 days.\n"
                                 "All traffic into the cardholder data environment is denied unless necessary.")
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()][:MAX_REQS]
        reqs = [{"req_id": f"R{i + 1}", "text": t} for i, t in enumerate(lines)]

with st.sidebar:
    st.header("Similarity thresholds")
    cov = st.slider("Covered at or above", 0.2, 0.95, 0.76, 0.01)
    par = st.slider("Partial at or above", 0.1, 0.9, 0.60, 0.01)
    st.caption("Defaults were tuned on the synthetic dev policies. They were too strict for "
               "the hand-written FinCo policy.")
    if par >= cov:
        st.warning("Partial should be below covered.")

if not policy_text.strip() or not reqs:
    st.info("Choose or paste a policy and at least one requirement.")
    st.stop()

# ---- results ----------------------------------------------------------------
pairs = analyse(policy_text, json.dumps(reqs))
if pairs.empty:
    st.error("The policy has no paragraphs of at least 40 characters. Separate paragraphs with a blank line.")
    st.stop()

pairs["similarity_verdict"] = [label_from_score(s, cov, par) for s in pairs["score"]]
has_model = "model" in pairs
cols = ["req_id", "req_text", "similarity_verdict"] + (["model", "model_conf"] if has_model else [])
view = pairs[cols].rename(columns={"req_text": "requirement", "similarity_verdict": "similarity method",
                                   "model": "trained model", "model_conf": "model confidence"})
view["requirement"] = view["requirement"].str.slice(0, 110)

st.subheader("3. Results")
if not has_model:
    st.info("The trained model could not be loaded, so only the similarity method is shown.")
cs = st.columns(3)
src_col = "model" if has_model else "similarity_verdict"
for c, lab in zip(cs, ["covered", "partial", "gap"]):
    c.metric(f"{lab.title()} ({'trained model' if has_model else 'similarity'})",
             int((pairs[src_col] == lab).sum()))

style_cols = [c for c in ["similarity method", "trained model"] if c in view]
st.dataframe(view.style.map(lambda v: f"background-color: {COLORS.get(v, '')}", subset=style_cols),
             hide_index=True, width="stretch")

with st.expander("Look at the evidence for one requirement"):
    rid = st.selectbox("Requirement", pairs["req_id"])
    row = pairs[pairs["req_id"] == rid].iloc[0]
    st.markdown(f"**Requirement:** {row['req_text']}")
    st.markdown(f"**Closest policy text** (similarity {row['score']:.2f}):")
    st.write(row["evidence"])
    st.caption("A close match means the policy talks about the same topic. "
               "It does not prove that every part of the requirement is stated.")

st.download_button("Download results (CSV)", pairs.drop(columns=["policy", "label", "kind"]).to_csv(index=False),
                   "policylens_results.csv", "text/csv")

with st.expander("About this demo"):
    st.markdown(
        """
**What it does.** For each requirement, it finds the two most similar paragraphs of the policy.
The *similarity method* turns the best similarity score into a label with two thresholds.
The *trained model* is a small cross-encoder (MiniLM, 6 layers) fine-tuned to read
(requirement, policy paragraphs) and answer covered, partial or gap.

**How well it works** (held-out policies, PCI DSS-style requirements):

| Test set | Method | Accuracy | Macro-F1 |
|---|---|---|---|
| Synthetic test (132 rows) | Similarity thresholds | 0.74 | 0.59 |
| Synthetic test | Trained model | 0.78 | 0.73 |
| FinCo, hand-written (19 rows) | Similarity thresholds | 0.47 | 0.31 |
| FinCo | Trained model | 0.37 | 0.19 |

No 85% claim is made. The model learned from machine-written policies and did not carry over
to a hand-written one. Partial is the weakest class. Labels in the training data are
about 10 to 30% wrong depending on type. Full details and code:
[github.com/noshin-nawar5/PolicyLens](https://github.com/noshin-nawar5/PolicyLens).

The PCI DSS text is copyrighted and is not included here. OWASP Top 10:2025 is by the OWASP
Foundation under CC BY 3.0. Built by Noshin Nawar.
"""
    )
