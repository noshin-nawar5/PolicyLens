# Synthetic policies with known labels

Hand-labelling every requirement of several standards is not realistic, so
PolicyLens can generate fictional policies where the correct label is known by
construction.

## How it works

1. A local LLM splits each requirement into **elements** (cached).
2. Code (not the LLM) picks the level for each requirement: `covered` (all
   elements stated), `partial` (some but not all), or `gap` (none). A gap is
   either omitted from the policy (`gap_omitted`) or covered by one vague
   sentence that states no control (`gap_vague`).
3. The LLM writes a short paragraph stating exactly the chosen elements.
4. Automatic checks reject text that names a standard or a requirement
   number, copies the requirement's wording, or has the wrong shape. A
   paragraph that cannot be written is dropped, never mislabelled.
5. Paragraphs are assembled into a policy with LLM-written section headings.

The label is decided before the text is written, so the generator does not
judge its own output.

## Dev and test sets

Requirements are split into **dev** and **test** sets (70/30, stratified by
top-level number, fixed by `--seed`). Dev policies use only dev requirements,
and test policies use only test requirements, so nothing tuned on dev reappears
in test. Tune prompts, thresholds and models on dev. Report on test once.

## Commands

```bash
policylens synth --standard pci-dss-4 --llm qwen2.5:3b --dev-policies 1 --test-policies 1 --reqs-per-policy 12   # small trial
policylens synth-audit --file data/synth/pci-dss-4/audit_sample.csv
policylens gap --standard pci-dss-4 --policy data/synth/pci-dss-4/dev01.md --out data/processed/gap_dev01.csv
policylens eval --report data/processed/gap_dev01.csv --key data/synth/pci-dss-4/dev01_labels.csv
```

Output in `data/synth/<standard>/`: `devNN.md` / `testNN.md` (policies),
`*_labels.csv` (answers), `split.json`, `manifest.json`, `audit_sample.csv`
(for your hand check), `elements_cache.json`, `*_detail.json`.

## Be honest about its limits

* **The generating model can ignore instructions.** Check the audit sheet:
  fill `label_ok` (yes/no) for the sample rows and run `synth-audit` to get a
  label-noise estimate. Report it.
* **Generated text is tidier than real policies**, so scores on it are likely
  higher than on real documents. Report synthetic and hand-written results in
  separate rows.
* **Use a different model to generate than the one you evaluate**, otherwise the
  judge may find its own writing style easy.
* **Standards with mostly single-sentence requirements** (such as the BB
  guideline) give few `partial` rows, because partial needs at least two
  elements. Check the label counts in the output.
* `elements_cache.json`, `*_detail.json` and `audit_sample.csv` contain text
  taken from the standards, so keep them out of the public repo (see `.gitignore`).
  The policies and `*_labels.csv` contain only invented text and labels.
