# Results

| method | eval_set | n | accuracy | macro_f1 | f1_covered | f1_partial | f1_gap | n_partial |
|---|---|---|---|---|---|---|---|---|
| majority label | synthetic test | 132 | 0.591 | 0.248 | 0.0 | 0.0 | 0.743 | 9 |
| embedding thresholds | synthetic test | 132 | 0.742 | 0.59 | 0.703 | 0.214 | 0.852 | 9 |
| trained cross-encoder | synthetic test | 132 | 0.78 | 0.728 | 0.772 | 0.6 | 0.811 | 9 |
| majority label | synthetic test (partial-rich) | 68 | 0.441 | 0.204 | 0.0 | 0.0 | 0.612 | 30 |
| embedding thresholds | synthetic test (partial-rich) | 68 | 0.588 | 0.429 | 0.0 | 0.517 | 0.769 | 30 |
| trained cross-encoder | synthetic test (partial-rich) | 68 | 0.721 | 0.596 | 0.222 | 0.642 | 0.923 | 30 |
| majority label | FinCo (hand-labelled) | 19 | 0.368 | 0.179 | 0.0 | 0.0 | 0.538 | 10 |
| embedding thresholds | FinCo (hand-labelled) | 19 | 0.474 | 0.306 | 0.0 | 0.333 | 0.583 | 10 |
| trained cross-encoder | FinCo (hand-labelled) | 19 | 0.368 | 0.187 | 0.0 | 0.0 | 0.56 | 10 |

- Fit on 509 dev rows; scored on 132 synthetic test rows and 19 FinCo rows.
- Embedding thresholds and the classifier were fit on dev policies only.
- Synthetic policies are tidier than real ones; read the FinCo rows as the harder test.
- n_partial is the number of partial rows in that set: F1 on few rows is noisy.
