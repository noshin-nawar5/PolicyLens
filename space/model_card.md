---
license: mit
base_model: cross-encoder/nli-MiniLM2-L6-H768
tags:
  - text-classification
  - compliance
  - policy
language: en
---

# PolicyLens classifier

A small cross-encoder (6 layers) fine-tuned to read a security **requirement** plus the two closest
paragraphs of a **policy** and answer `covered`, `partial` or `gap`.

Part of the student project https://github.com/noshin-nawar5/PolicyLens (review aid, not an audit tool).

## Training data
457 rows from 20 machine-generated policies written for PCI DSS-style requirements (labels decided by code before
the text was written). 8 epochs, learning rate 3e-5, batch 8, seed 7, CPU only.

## Results on held-out policies
| Test set | Accuracy | Macro-F1 |
|---|---|---|
| Synthetic test, 132 rows | 0.78 | 0.73 |
| Synthetic partial-rich test, 68 rows | 0.72 | 0.60 |
| Hand-written FinCo policy, 19 rows | 0.37 | 0.19 |

## Limits
- Did **not** transfer to the hand-written policy (it predicts "gap" for almost everything there).
- Partial is the weakest class; about 29% of sampled partial training labels were judged wrong in a small AI-read audit.
- Not validated on OWASP, the Bangladesh Bank guideline or any text other than PCI-style requirements.
- Do not use it for compliance decisions.
