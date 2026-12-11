# PolicyLens

Check a security policy against a public standard (PCI DSS, Bangladesh Bank ICT Guideline, OWASP Top 10): find which requirements the policy covers, only partly covers, or misses. Embeddings, a small trained classifier and an optional local LLM do the checking; a RAG chat answers questions about the policy.

> **Status:** student project. It is a review aid for a human reviewer, **not** an audit or a compliance verdict. Everything here uses public standards and fictional policies. Read [Results](#results) and [Limitations](#limitations) before relying on any output.

**Live demo:** https://policylens-grcasistant.streamlit.app/ (runs the similarity method and the trained model side by side; the app wakes up after a short pause if nobody has used it for a while). The trained classifier is on Hugging Face: https://huggingface.co/noshin-nawar/policylens-classifier

## What it does

1. **Parses standards** into structured requirements: PCI DSS v4.0.1 (239 requirements), Bangladesh Bank ICT Security Guideline v4.0 (738), OWASP Top 10:2025 prevention controls (104).
2. **Detects gaps with embeddings.** Each requirement is matched to the closest part of the policy, and the similarity becomes `covered`, `partial` or `gap`.
3. **Classifies with a trained model.** A small cross-encoder is fine-tuned on synthetic policies with known labels and reads (requirement, closest policy text).
4. **Verifies with a local LLM** (optional, Ollama): splits a requirement into elements and asks whether the policy states each one, quoting evidence.
5. **Generates synthetic test policies** with known labels, so results can be measured on more than one hand-labelled policy.
6. **Answers questions** about a policy (RAG: LangChain + Chroma + local LLM).
7. **Maps controls between standards** (`map`, experimental: only about 2 or 3 of 8 spot checks were right, so treat it as a suggestion list).

## Results

Three ways of labelling a requirement as covered / partial / gap, scored on policies the model never saw. Thresholds and the model were fitted on the *dev* policies only.

| Test set | Method | Accuracy | Macro-F1 | Partial F1 |
|---|---|---|---|---|
| Synthetic test, 132 rows | Always guess the common label (gap) | 0.591 | 0.248 | 0.00 |
| | Embedding thresholds | 0.742 | 0.590 | 0.21 |
| | **Trained cross-encoder** | **0.780** | **0.728** | **0.60** |
| Synthetic partial-rich test, 68 rows | Embedding thresholds | 0.588 | 0.429 | 0.52 |
| | **Trained cross-encoder** | **0.721** | **0.596** | **0.64** |
| FinCo (hand-written, 19 rows) | Always guess gap | 0.368 | 0.179 | 0.00 |
| | Embedding thresholds | 0.474 | 0.306 | 0.33 |
| | Trained cross-encoder | 0.368 | 0.187 | 0.00 |

Full table: [results/RESULTS.md](results/RESULTS.md).

**How to read this**

- **On synthetic policies the trained model beats the embedding method** (macro-F1 0.73 against 0.59). Partial is the hard class: it finds 6 of 9 partial rows on the balanced test set. With so few partial rows, that figure is noisy.
- **It does not transfer to the hand-written FinCo policy.** The model calls almost everything "gap" there (9 of 10 partial rows). FinCo has only 19 rows, so this is a signal, not a measurement. Synthetic policies are tidier and more uniform than real ones, so a model trained on them has not learned real-world wording.
- **Overall accuracy is 78% at best. No 85% claim is made.**
- The earlier LLM-only experiments on FinCo are kept below for context.

### LLM check on FinCo (Requirement 6, 19 rows)

| Method | Accuracy | Macro-F1 |
|---|---|---|
| MiniLM, paragraph chunks, default thresholds | 0.26 | 0.20 |
| MPNet, paragraph chunks, default thresholds | 0.42 | 0.38 |
| llama3.2 3B, prompt v1 | 0.68 | 0.61 |
| llama3.2 3B, prompt v2 | 0.47 | 0.39 |
| qwen2.5 3B, prompt v1 | 0.42 | 0.28 |

Prompt v2 was written after seeing a v1 error, so it is partly tuned to that case. The same model scored 0.68 or 0.47 depending on wording: with 19 rows, the best number may be partly luck.

## How the synthetic data is made, and how far to trust it

Policies are generated so that the label is decided by code *before* the text is written: code chooses which parts of a requirement a policy will state, a local LLM (qwen2.5 3B) writes text for those parts only, and validators reject text that leaks standard names or requirement numbers, copies the requirement, or states a part that was meant to be left out. A different model from the one being evaluated writes the text. Dev and test policies use disjoint sets of requirements.

Labels:

- **covered**: every part of the requirement is stated.
- **partial**: some parts are stated, at least one is missing. Only requirements written as bullet lists can be partial (94 of 239 in PCI DSS).
- **gap**: nothing specific is stated: either omitted, or only a vague good-intention sentence.

**Label noise.** Samples of generated rows were checked by reading each requirement against its policy text. The reader was an AI, not an independent human:

| Sample | Rows | Wrong | Noise |
|---|---|---|---|
| Balanced policies, earlier version | 20 | 2 | about 10% |
| Partial-rich policies, 40-row sample | 40 | 8 | 20% |
| ...of which `partial` labels | 24 | 7 | about 29% |
| ...of which `gap`, `covered` | 16 | 1 | about 6% |

So partial labels are the least reliable: the generated text sometimes states the left-out part loosely, or changes the meaning of a stated part. Partial scores above are measured against labels that are about a quarter wrong, so they are best read as a lower bound on what the classifier could do. An independent human audit would be better. The audit sheet is `data/synth/<standard>/audit_sample.csv` (git-ignored), summarised by `policylens synth-audit`.

## Quick start

Requirements: Python 3.10+. [Ollama](https://ollama.com) is only needed for `verify`, `ask`, the chat tab and for generating new synthetic policies.

```bash
git clone https://github.com/noshin-nawar5/PolicyLens.git
cd PolicyLens
python -m venv .venv
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -e ".[ml,app,dev]"
```

**Get the standards.** PCI DSS is free but copyrighted, so it is not included (save the PDF as `data/standards/PCI-DSS-v4_0_1.pdf`; see [docs/DATA.md](docs/DATA.md)). The Bangladesh Bank guideline is a public PDF. OWASP is fetched automatically.

```bash
policylens ingest pci-dss-4
policylens gap                    # embedding gap report on the sample policy
policylens train                  # fine-tune the classifier on data/synth/pci-dss-4
policylens compare                # write results/RESULTS.md
pytest -q
```

The synthetic policies are in `data/synth/`, so `train` and `compare` work without Ollama.

### Command reference

| Command | Purpose |
|---|---|
| `policylens ingest <standard-id> [--debug]` | PDF (or OWASP markdown) to `data/processed/<id>.json` |
| `policylens gap [--model M] [--chunk-mode paragraph\|sentence]` | Embedding gap report |
| `policylens verify [--llm NAME] [--only 6.5.5,6.4.1]` | LLM element check (needs Ollama) |
| `policylens synth --dev-policies 10 --test-policies 5 [--rich-dev-policies 12 --rich-test-policies 4]` | Generate synthetic policies (needs Ollama) |
| `policylens synth-audit --file FILE` | Summarise a checked audit sheet |
| `policylens train [--epochs 8]` | Fine-tune the classifier |
| `policylens compare` | Score majority / embedding / trained model |
| `policylens map --source bb-ict-4 --target pci-dss-4` | Map controls between standards (experimental) |
| `policylens init-key <id>` / `policylens eval` | Hand-label an answer key and score a report |
| `policylens ask "question"` | One-off RAG question (needs Ollama) |

Add `--help` to any command.

## Project structure

```
config/standards.yaml      registry of supported standards and PDF layout settings
data/policies/             fictional hand-written policy (FinCo)
data/eval/                 hand-labelled answer key for FinCo
data/synth/<standard>/     generated policies + labels (dev01.., devp01.., test01.., testp01..)
data/standards/            standards you download (git-ignored)
data/processed/            parsed requirements and reports (git-ignored)
models/                    trained classifier weights (git-ignored)
results/                   comparison tables
src/policylens/
    ingest.py              PDF / markdown -> requirements
    chunking.py            policy -> chunks
    gap.py                 embeddings, similarity, thresholds
    classify.py            trained cross-encoder, baselines, comparison
    synth.py               synthetic policy generator and validators
    verify.py              LLM element check with evidence guard
    mapping.py             cross-standard mapping (experimental)
    rag.py                 LangChain + Chroma + Ollama chat
    evaluate.py            metrics
    cli.py                 command-line interface
app/streamlit_app.py       web UI (local, with the Ollama chat)
space/                     public demo app (Streamlit Community Cloud), sample policies
tests/                     unit tests (no model download needed)
```

## Limitations

- **Synthetic is not real.** The trained model is fitted to machine-written policies and did not carry over to a hand-written one. FinCo is 19 rows, so more hand-labelled policies would be the most valuable next step.
- **Partial is the weakest class**, both for the model (few examples) and for the labels (about 29% wrong in the sample audited).
- **Labels were checked by an AI, not by an independent human.** The audit samples are small.
- **Similarity is not compliance.** A policy paragraph can discuss a topic without meeting the requirement.
- **The evidence check is shallow.** It confirms a quoted sentence exists in the policy, not that it supports the element.
- **LLM output varies** with model and prompt wording; 3B models are weak at this task. All runs were on a laptop with 8 GB RAM and no GPU.
- **Parsers are layout-specific** (measured on the editions named above).
- Policies must be `.md` or `.txt`.

## Licences and credits

- Code: MIT (see `LICENSE`).
- **PCI DSS** is copyrighted by the PCI Security Standards Council. The standard text is not included in this repo; users download it themselves.
- **OWASP Top 10:2025** is by the OWASP Foundation, licensed [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The tool reads its prevention controls from the public repository. Credit: OWASP Foundation.
- **Bangladesh Bank Guideline on ICT Security v4.0 (2023)** is a public document; the PDF is not included.
- All policies in this repo are fictional or synthetic. No real company data is used.
