"""Command-line interface: `policylens <command>` (run from the repo root)."""
import argparse
from pathlib import Path

import pandas as pd

from .chunking import chunk_markdown
from .config import load_requirements


def _read_policy(path, mode="paragraph"):
    return chunk_markdown(Path(path).read_text(encoding="utf-8"), mode=mode)


def cmd_ingest(a):
    from .ingest import ingest

    ingest(a.standard, debug=a.debug)


def cmd_gap(a):
    from .gap import detect_gaps

    df = detect_gaps(
        load_requirements(a.standard),
        _read_policy(a.policy, a.chunk_mode),
        model_name=a.model,
        covered_th=a.covered,
        partial_th=a.partial,
    )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(df[["req_id", "status", "score", "best_section"]].to_string(index=False))
    print("\n" + df["status"].value_counts().to_string())
    print(f"\nFull report: {out}")


def cmd_verify(a):
    from .verify import ollama_caller, verify_policy

    reqs = load_requirements(a.standard)
    if a.only:
        wanted = {x.strip() for x in a.only.split(",")}
        reqs = [r for r in reqs if r["req_id"] in wanted]
    try:
        df = verify_policy(
            reqs,
            _read_policy(a.policy, a.chunk_mode),
            ollama_caller(a.llm),
            model_name=a.model,
            top_k=a.top_k,
            prompt=a.prompt,
        )
    except Exception as exc:  # most often: Ollama not installed/running or model not pulled
        raise SystemExit(
            f"Verification failed ({type(exc).__name__}: {exc}).\n"
            f"Is Ollama running and the model pulled? Try: ollama pull {a.llm}"
        )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print("\n" + df["status"].value_counts().to_string())
    print(f"\nFull report: {out}")
    print(f"Score it with: policylens eval --report {out}")


def cmd_map(a):
    from .mapping import map_standards

    df = map_standards(
        load_requirements(a.source),
        load_requirements(a.target),
        model_name=a.model,
        top_k=a.top_k,
        min_score=a.min_score,
    )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    best = df[df["rank"] == 1]
    print(best[["source_id", "target_id", "score"]].head(15).to_string(index=False))
    print(f"\n{len(best)} source controls mapped; {int((best['score'] >= 0.6).sum())} with a top score of 0.60 or more.")
    print(f"Full mapping: {out}")
    print("These are similarity-based suggestions. A person must confirm each one.")


def cmd_synth(a):
    from .synth import ollama_text_caller, run_synth
    from .verify import ollama_caller

    out = a.out or f"data/synth/{a.standard}"
    try:
        manifest = run_synth(
            a.standard,
            out,
            ollama_caller(a.llm),
            ollama_text_caller(a.llm),
            dev_policies=a.dev_policies,
            test_policies=a.test_policies,
            reqs_per_policy=a.reqs_per_policy,
            seed=a.seed,
            llm_name=a.llm,
            overwrite=a.overwrite,
            rich_dev_policies=a.rich_dev_policies,
            rich_test_policies=a.rich_test_policies,
        )
    except FileNotFoundError:
        raise  # e.g. standard not ingested yet: the message already says what to do
    except Exception as exc:
        raise SystemExit(
            f"Generation failed ({type(exc).__name__}: {exc}).\n"
            f"Is Ollama running and the model pulled? Try: ollama pull {a.llm}"
        )
    print(f"\nDone. Files are in {out}")
    for p in manifest["policies"]:
        print(f"  {p['name']} ({p['split']}): {p['labels']}  dropped={len(p['dropped'])}")
    print(f"Next: open {out}/audit_sample.csv, fill the label_ok column, then run:")
    print(f"  policylens synth-audit --file {out}/audit_sample.csv")


def cmd_synth_audit(a):
    from .synth import audit_report, interactive_audit

    if a.interactive:
        print(interactive_audit(a.file))
    else:
        print(audit_report(a.file))


def cmd_init_key(a):
    from .evaluate import init_answer_key

    path = init_answer_key(load_requirements(a.standard), a.out)
    print(f"Blank answer key written to {path}. Fill the 'label' column.")


def cmd_eval(a):
    from .evaluate import evaluate, format_metrics, load_key, sweep_thresholds

    report, key = pd.read_csv(a.report, dtype={"req_id": str}), load_key(a.key)
    m, _ = evaluate(report, key)
    print(format_metrics(m))
    if a.sweep:
        print("\nTop threshold settings:")
        print(sweep_thresholds(report, key).head(10).to_string(index=False))


def cmd_ask(a):
    from .rag import PolicyRAG

    rag = PolicyRAG(_read_policy(a.policy, a.chunk_mode), llm=a.llm)
    answer, sources = rag.ask(a.question)
    print(answer)
    print("\nSources:")
    for s in sources:
        print(f"- [{s['section']}] {s['text'][:120]}...")


def cmd_train(a):
    from .classify import load_synth_pairs, train_classifier
    from .gap import get_embedder

    req_text = {r["req_id"]: r["text"] for r in load_requirements(a.standard)}
    embedder = get_embedder(a.model)
    synth = Path(a.synth_dir or f"data/synth/{a.standard}")
    dev = load_synth_pairs(req_text, embedder, "dev", synth, a.top_k)
    names = sorted(dev["policy"].unique())
    plain = [n for n in names if not n.startswith("devp")]  # validate on the balanced ones
    val_names = plain[len(plain) - a.val_policies:] if a.val_policies else []
    val = dev[dev["policy"].isin(val_names)]
    train = dev[~dev["policy"].isin(val_names)]
    print(f"Training on {len(train)} rows from {len(names) - len(val_names)} dev policies; "
          f"validating on {len(val)} rows from {val_names}.")
    print("Train labels:", train["label"].value_counts().to_dict())
    train_classifier(train, val, a.classifier, a.out, epochs=a.epochs, lr=a.lr,
                     batch=a.batch, seed=a.seed)
    print(f"\nBest epoch saved to {a.out}. Next: policylens compare")


def cmd_compare(a):
    from .classify import (confusion, load_finco_pairs, load_synth_pairs, majority_label,
                           predict, predict_thresholds, result_row, results_markdown,
                           tune_thresholds)
    from .gap import get_embedder

    req_text = {r["req_id"]: r["text"] for r in load_requirements(a.standard)}
    embedder = get_embedder(a.model)
    synth = Path(a.synth_dir or f"data/synth/{a.standard}")
    dev = load_synth_pairs(req_text, embedder, "dev", synth, a.top_k)
    test = load_synth_pairs(req_text, embedder, "test", synth, a.top_k)
    sets = {"synthetic test": test}
    try:
        sets["synthetic test (partial-rich)"] = load_synth_pairs(
            req_text, embedder, "testp", synth, a.top_k)
    except FileNotFoundError:
        pass
    if Path(a.key).exists() and Path(a.policy).exists():
        sets["FinCo (hand-labelled)"] = load_finco_pairs(req_text, embedder, a.policy, a.key, a.top_k)

    major = majority_label(dev)
    cov_th, par_th = tune_thresholds(dev)
    print(f"Majority label (dev): {major}. Embedding thresholds tuned on dev: covered>={cov_th}, partial>={par_th}")

    rows, matrices = [], {}
    for name, df in sets.items():
        true = df["label"].tolist()
        rows.append(result_row("majority label", name, true, [major] * len(df)))
        rows.append(result_row("embedding thresholds", name, true, predict_thresholds(df, cov_th, par_th)))
        if Path(a.classifier_dir).exists():
            pred, _ = predict(a.classifier_dir, df)
            rows.append(result_row("trained cross-encoder", name, true, pred))
            matrices[name] = confusion(true, pred)
    table = pd.DataFrame(rows)
    print("\n" + table.to_string(index=False))
    for name, mat in matrices.items():
        print(f"\nConfusion matrix, trained cross-encoder on {name} (rows = true):\n{mat}")
    if not Path(a.classifier_dir).exists():
        print(f"\n(No trained model in {a.classifier_dir}: run `policylens train` first.)")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "results.csv", index=False)
    notes = [
        f"Fit on {len(dev)} dev rows; scored on {len(test)} synthetic test rows"
        + (f" and {len(sets['FinCo (hand-labelled)'])} FinCo rows." if len(sets) > 1 else "."),
        "Embedding thresholds and the classifier were fit on dev policies only.",
        "Synthetic policies are tidier than real ones; read the FinCo rows as the harder test.",
        "n_partial is the number of partial rows in that set: F1 on few rows is noisy.",
    ]
    (out / "RESULTS.md").write_text("# Results\n\n" + results_markdown(table, notes), encoding="utf-8")
    print(f"\nSaved {out / 'results.csv'} and {out / 'RESULTS.md'}")


def _common(s, with_model=True):
    s.add_argument("--policy", default="data/policies/finco_policy.md")
    s.add_argument("--chunk-mode", choices=["paragraph", "sentence"], default="paragraph")
    if with_model:
        s.add_argument("--model", default="all-MiniLM-L6-v2", help="embedding model")


def main(argv=None):
    p = argparse.ArgumentParser(prog="policylens")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ingest", help="parse a standard PDF into JSON")
    s.add_argument("standard")
    s.add_argument("--debug", action="store_true", help="also dump raw PDF lines")
    s.set_defaults(fn=cmd_ingest)

    s = sub.add_parser("gap", help="run embedding-based gap detection")
    s.add_argument("--standard", default="pci-dss-4")
    _common(s)
    s.add_argument("--covered", type=float, default=0.55)
    s.add_argument("--partial", type=float, default=0.40)
    s.add_argument("--out", default="data/processed/gap_report.csv")
    s.set_defaults(fn=cmd_gap)

    s = sub.add_parser("verify", help="LLM check of each requirement element (needs Ollama)")
    s.add_argument("--standard", default="pci-dss-4")
    _common(s)
    s.add_argument("--llm", default="llama3.2")
    s.add_argument("--top-k", type=int, default=3, help="policy chunks shown to the LLM")
    s.add_argument("--prompt", choices=["v1", "v2"], default="v1", help="instruction wording")
    s.add_argument("--only", help="comma-separated req ids, e.g. 6.5.5,6.4.1")
    s.add_argument("--out", default="data/processed/verified_report.csv")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("map", help="map controls of one standard to the closest controls of another")
    s.add_argument("--source", required=True, help="standard id, e.g. bb-ict-4")
    s.add_argument("--target", required=True, help="standard id, e.g. pci-dss-4")
    s.add_argument("--model", default="all-MiniLM-L6-v2", help="embedding model")
    s.add_argument("--top-k", type=int, default=3)
    s.add_argument("--min-score", type=float, default=0.0)
    s.add_argument("--out", default="data/processed/mapping.csv")
    s.set_defaults(fn=cmd_map)

    s = sub.add_parser("synth", help="generate synthetic policies with known labels (needs Ollama)")
    s.add_argument("--standard", required=True, help="standard id, e.g. bb-ict-4")
    s.add_argument("--llm", default="llama3.2", help="generator model (use a different one than you evaluate)")
    s.add_argument("--dev-policies", type=int, default=3)
    s.add_argument("--test-policies", type=int, default=2)
    s.add_argument("--rich-dev-policies", type=int, default=0,
                   help="extra dev policies made only of bullet-list requirements, half of them partial")
    s.add_argument("--rich-test-policies", type=int, default=0,
                   help="same, for the test split (reported separately)")
    s.add_argument("--reqs-per-policy", type=int, default=40)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--out", help="output folder (default data/synth/<standard>)")
    s.add_argument("--overwrite", action="store_true", help="regenerate policies that already exist")
    s.set_defaults(fn=cmd_synth)

    s = sub.add_parser("synth-audit", help="summarise your hand check of generated labels")
    s.add_argument("--file", required=True, help="path to audit_sample.csv with label_ok filled in")
    s.add_argument("--interactive", action="store_true", help="walk through unchecked rows in the terminal")
    s.set_defaults(fn=cmd_synth_audit)

    s = sub.add_parser("train", help="fine-tune the compliance classifier on the dev policies")
    s.add_argument("--standard", default="pci-dss-4")
    s.add_argument("--synth-dir", help="default data/synth/<standard>")
    s.add_argument("--model", default="all-MiniLM-L6-v2", help="embedding model used to pick evidence")
    s.add_argument("--classifier", default="cross-encoder/nli-MiniLM2-L6-H768", help="model to fine-tune")
    s.add_argument("--top-k", type=int, default=2, help="evidence paragraphs per requirement")
    s.add_argument("--val-policies", type=int, default=2, help="last N dev policies held out to pick the best epoch")
    s.add_argument("--epochs", type=int, default=6)
    s.add_argument("--lr", type=float, default=3e-5)
    s.add_argument("--batch", type=int, default=8)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--out", default="models/classifier")
    s.set_defaults(fn=cmd_train)

    s = sub.add_parser("compare", help="score majority / embedding / trained model on test policies and FinCo")
    s.add_argument("--standard", default="pci-dss-4")
    s.add_argument("--synth-dir", help="default data/synth/<standard>")
    s.add_argument("--model", default="all-MiniLM-L6-v2")
    s.add_argument("--top-k", type=int, default=2)
    s.add_argument("--classifier-dir", default="models/classifier")
    s.add_argument("--policy", default="data/policies/finco_policy.md")
    s.add_argument("--key", default="data/eval/answer_key.csv")
    s.add_argument("--out", default="results")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("init-key", help="create a blank answer key to label by hand")
    s.add_argument("standard")
    s.add_argument("--out", default="data/eval/answer_key.csv")
    s.set_defaults(fn=cmd_init_key)

    s = sub.add_parser("eval", help="score a report against the answer key")
    s.add_argument("--report", default="data/processed/gap_report.csv")
    s.add_argument("--key", default="data/eval/answer_key.csv")
    s.add_argument("--sweep", action="store_true", help="try threshold combinations")
    s.set_defaults(fn=cmd_eval)

    s = sub.add_parser("ask", help="ask one question about a policy (needs Ollama)")
    s.add_argument("question")
    _common(s, with_model=False)
    s.add_argument("--llm", default="llama3.2")
    s.set_defaults(fn=cmd_ask)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
