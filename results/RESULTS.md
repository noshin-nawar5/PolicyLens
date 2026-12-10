# Results

| method | eval_set | n | accuracy | macro_f1 | f1_covered | f1_partial | f1_gap | n_partial |
|---|---|---|---|---|---|---|---|---|
| majority label | synthetic test | 132 | 0.591 | 0.248 | 0.0 | 0.0 | 0.743 | 9 |
| embedding thresholds | synthetic test | 132 | 0.765 | 0.552 | 0.676 | 0.111 | 0.869 | 9 |
| trained cross-encoder | synthetic test | 132 | 0.758 | 0.516 | 0.742 | 0.0 | 0.807 | 9 |
| majority label | FinCo (hand-labelled) | 19 | 0.368 | 0.179 | 0.0 | 0.0 | 0.538 | 10 |
| embedding thresholds | FinCo (hand-labelled) | 19 | 0.368 | 0.179 | 0.0 | 0.0 | 0.538 | 10 |
| trained cross-encoder | FinCo (hand-labelled) | 19 | 0.368 | 0.307 | 0.4 | 0.0 | 0.522 | 10 |

- Fit on 252 dev rows; scored on 132 synthetic test rows and 19 FinCo rows.
- Embedding thresholds and the classifier were fit on dev policies only.
- Synthetic policies are tidier than real ones; read the FinCo rows as the harder test.
- n_partial is the number of partial rows in that set: F1 on few rows is noisy.
