"""Synthetic policies with KNOWN labels, for evaluation and training.

How it works (the label is decided first, the text is written to match it):
  1. A local LLM splits each requirement into elements (cached).
  2. Code picks a level for the requirement: covered / partial / gap, and which
     elements the policy will state (all / some but not all / none).
  3. The LLM writes a short policy paragraph that states exactly those elements.
     For a gap it writes one vague sentence, or the requirement is simply omitted.
  4. Paragraphs are assembled into a policy under LLM-written section headings.

Because the answer is chosen BEFORE the text is written, the label is known by
construction. Automatic checks reject paragraphs that name a standard or a
requirement number or that copy the requirement's wording. Still:

* the generating LLM can ignore instructions, so audit a sample by hand
  (`policylens synth-audit`);
* generated text tends to be tidier than real policies, so results on it are
  easier than on real documents. Report them separately from hand-written ones;
* use a different model to generate than the one you evaluate with.

Dev and test sets are split by REQUIREMENT, so no requirement used to build or
tune on the dev policies appears in the test policies.
"""
import json
import random
import re
from pathlib import Path

import pandas as pd

from .config import load_requirements
from .verify import parse_llm_json

PROMPT_VERSION = "synth-v5"
COMPANIES = ["Zenith Pay", "Orchid Wallet", "Kestrel Payments", "Meghna Fintech",
             "Lotus Remit", "Padma Finance", "Sundial Money", "Harbor Mobile"]

# Reject text that names a standard or contains a requirement number like 6.4.1.
LEAK_RE = re.compile(
    r"\b(PCI|DSS|OWASP|ASVS|Bangladesh Bank|BB guideline|QSA|ASV|TPSPs?|CDE|"
    r"Qualified Security Assessor|Approved Scanning Vendor)\b|\b\d{1,2}\.\d{1,2}(?:\.\d{1,2}){1,3}\b",
    re.I,
)

DECOMPOSE_SYSTEM = (
    "Split the security requirement into its separate checkable elements: each "
    "bullet or distinct obligation is one element. Exceptions and examples "
    "belong to the obligation they modify. If alternatives are joined by OR, "
    "treat the whole OR as one element. Use between 1 and 6 elements. Reply "
    'with JSON only: {"elements": ["short plain description", "..."]}'
)

SNIPPET_SYSTEM = (
    "You write short paragraphs for a company's internal information security "
    "policy. Write 2 to 4 sentences in plain policy language, with 'the Company' "
    "as the subject. State clearly and specifically ONLY the controls listed "
    "(who does what, how often, where natural). Do NOT mention any other "
    "control on the same topic. Rephrase; do not copy the wording of the "
    "controls, and do not repeat the same idea in different words. Never mention any standard, regulation or requirement number. "
    "Reply with the paragraph only."
)

VAGUE_SYSTEM = (
    "Write exactly ONE sentence for a company's information security policy that "
    "expresses good intent about the topic but states no specific control, "
    "process, owner, frequency or technology. Use 'the Company' as the subject. "
    "Never mention any standard, regulation or requirement number. Reply with "
    "the sentence only."
)

HEADING_SYSTEM = (
    "Give a short section title (2 to 5 words, no numbers) for the policy "
    "paragraphs the user provides. Reply with the title only."
)

BOILERPLATE = (
    "This document describes how the Company protects its systems and data. "
    "It applies to employees, contractors and vendors who work with Company systems."
)


# ---- text helpers -----------------------------------------------------------
def _words(text):
    """Lower-case words cut to 5 letters, so inflections (disseminates/disseminated) match."""
    return [w[:5] for w in re.findall(r"[a-z0-9]+", text.lower())]


def _ngrams(text, n=4):
    w = _words(text)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


STOP = set("the a an of to and or in on for with by is are be as at that this it its all any each "
           "shall must will should may can company entity organization".split())


def _content(text):
    return {w for w in _words(text) if w not in STOP}


def too_similar(snippet, requirement_text, threshold=0.35, word_threshold=0.6, min_words=6):
    """True if the snippet is a near-copy of the requirement.

    Two signals: (1) share of the snippet's 4-word sequences found in the
    requirement; (2) share of the snippet's content words (word stems, no
    stopwords) found in the requirement. A faithful paraphrase scores low on
    both; a copy with changed verb endings is caught by (2).
    """
    a, b = _ngrams(snippet), _ngrams(requirement_text)
    if a and len(a & b) / len(a) > threshold:
        return True
    words = _content(snippet)
    return len(words) >= min_words and len(words & _content(requirement_text)) / len(words) > word_threshold


def _sentences(text):
    return len(re.findall(r"[.!?](?:\s|$)", text.strip()))


def coverage(element, text):
    """Share of an element's content words (stems) that appear in the text."""
    words = _content(element)
    return len(words & _content(text)) / len(words) if words else 1.0


def valid_text(text, requirement_text, kind, included=None, omitted=None):
    """kind: 'snippet' (covered/partial paragraph), 'vague' (one sentence), 'heading'.

    For snippets, `included` elements must each be visible in the text, and
    `omitted` elements must not be (so a 'partial' really leaves something out).
    """
    if not text or LEAK_RE.search(text):
        return False
    n = len(text)
    if kind == "heading":
        return 3 <= n <= 60 and not re.search(r"\d", text)
    if too_similar(text, requirement_text):
        return False
    if kind == "vague":
        # stricter: a vague line must not restate the requirement, even a short one
        if too_similar(text, requirement_text, 0.2, 0.25, min_words=3):
            return False
        return 45 <= n <= 240 and _sentences(text) <= 1
    if not 60 <= n <= 1000:
        return False
    for e in included or []:
        n_words = len(_content(e))
        need = 0.5 if n_words >= 8 else (0.8 if n_words >= 4 else (0.6 if n_words == 3 else 0.5))
        if coverage(e, text) < need:
            return False
    if any(coverage(e, text) >= 0.6 for e in (omitted or [])):
        return False
    return True


def _clean(text):
    text = str(text).strip().strip('"').strip()
    text = re.sub(r"^#+\s*|\*\*|__", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def generate_text(call, system, user, requirement_text, kind, retries=3,
                  included=None, omitted=None):
    for _ in range(retries):
        text = _clean(call(system, user))
        if valid_text(text, requirement_text, kind, included, omitted):
            return text
    return None


# ---- decisions made by code (not by the LLM) --------------------------------
def decompose(req, call_json, cache):
    key = f"{req['standard']}|{req['req_id']}"
    if key in cache:
        return cache[key]
    data = parse_llm_json(
        call_json(DECOMPOSE_SYSTEM, f"Requirement {req['req_id']}:\n{req['text'][:1500]}")
    )
    elements = []
    if isinstance(data, dict) and isinstance(data.get("elements"), list):
        for e in data["elements"]:
            e = e.get("element", "") if isinstance(e, dict) else e
            if str(e).strip():
                elements.append(str(e).strip())
    cache[key] = elements[:6] or [req["title"]]
    return cache[key]


def bullet_elements(text):
    """Explicit bullet items of a requirement, or [] if it has no usable bullet list.

    Only requirements written as a list ("...as follows: - A. - B.") can be
    partly met in a way a person would agree on. Alternatives joined by OR,
    very short bullets and very long lists are not used.
    """
    if re.search(r"\bOR\b", text):
        return []
    parts = re.split(r"\s-\s(?=[A-Z])", text)
    items = [p.strip() for p in parts[1:]]
    if not 2 <= len(items) <= 6 or any(len(i) < 15 for i in items):
        return []
    return items


def elements_for(req, call_json, cache):
    """(elements, structured). Bullets are exact; otherwise the LLM splits the text."""
    items = bullet_elements(req["text"])
    if items:
        return items, True
    return decompose(req, call_json, cache), False


def choose_level(n_elements, rng):
    """Partial needs at least 2 elements (one stated, one left out)."""
    r = rng.random()
    if n_elements >= 2:
        return "covered" if r < 0.35 else ("partial" if r < 0.70 else "gap")
    return "covered" if r < 0.55 else "gap"


def choose_level_rich(rng):
    """Partial-rich policies: only used on requirements written as bullet lists."""
    r = rng.random()
    return "covered" if r < 0.25 else ("partial" if r < 0.75 else "gap")


def pick_elements(elements, level, rng):
    if level == "covered":
        return list(elements)
    if level == "partial":
        k = rng.randint(1, len(elements) - 1)
        keep = set(rng.sample(range(len(elements)), k))
        return [e for i, e in enumerate(elements) if i in keep]
    return []


def split_ids(reqs, dev_frac=0.7, seed=7):
    """Split requirement ids into dev and test, stratified by top-level number."""
    rng = random.Random(seed)
    groups = {}
    for r in reqs:
        groups.setdefault(r["req_id"].split(".")[0], []).append(r["req_id"])
    dev, test = [], []
    for g in sorted(groups):
        ids = groups[g][:]
        rng.shuffle(ids)
        k = len(ids) if len(ids) == 1 else max(1, round(len(ids) * dev_frac))
        k = min(k, len(ids) - 1) if len(ids) > 1 else k
        dev += ids[:k]
        test += ids[k:]
    return {"seed": seed, "dev": sorted(dev), "test": sorted(test)}


def _section_key(req):
    return req.get("section_id") or ".".join(req["req_id"].split(".")[:2])


# ---- one policy ---------------------------------------------------------------
def generate_policy(reqs, name, company, call_json, call_text, cache, n_reqs, rng,
                    progress=print, partial_rich=False):
    """Return {"markdown", "labels", "details", "dropped"} for one policy.

    partial_rich=True keeps only requirements written as a bullet list and makes
    half of them partial, so a classifier gets enough partial examples to learn from.
    """
    if partial_rich:
        reqs = [r for r in reqs if bullet_elements(r["text"])]
    order = {r["req_id"]: i for i, r in enumerate(reqs)}
    chosen = sorted(rng.sample(reqs, min(n_reqs, len(reqs))), key=lambda r: order[r["req_id"]])
    sections, labels, details, dropped = {}, [], {}, []

    for req in chosen:
        elements, structured = elements_for(req, call_json, cache)
        # 'partial' only where the requirement is a real list; otherwise covered/gap
        level = choose_level_rich(rng) if partial_rich else \
            choose_level(len(elements) if structured else 1, rng)
        included = pick_elements(elements, level, rng)
        kind, snippet = level, None

        if level == "gap":
            kind = "gap_vague" if rng.random() < 0.5 else "gap_omitted"
            if kind == "gap_vague":
                snippet = generate_text(call_text, VAGUE_SYSTEM, f"Topic: {req['title']}",
                                        req["text"], "vague")
                if snippet is None:
                    kind = "gap_omitted"  # still a correct gap label
        else:
            controls = "\n".join(f"- {e}" for e in included)
            topic = req.get("section_title") or req["title"]
            snippet = generate_text(call_text, SNIPPET_SYSTEM,
                                    f"Topic: {topic}\nControls to state:\n{controls}",
                                    req["text"], "snippet", included=included,
                                    omitted=[e for e in elements if e not in included])
            if snippet is None:
                dropped.append(req["req_id"])  # never keep a row we could not write
                continue

        if snippet:
            sections.setdefault(_section_key(req), []).append(snippet)
        labels.append({
            "req_id": req["req_id"],
            "label": "gap" if kind.startswith("gap") else level,
            "kind": kind,
            "n_elements": len(elements),
            "n_included": len(included),
        })
        details[req["req_id"]] = {"requirement": req["text"], "elements": elements,
                                  "included": included, "snippet": snippet}
        if progress:
            progress(f"  {name} {req['req_id']:<9} {kind}")

    parts = [f"# {company} Information Security Policy",
             f"*Synthetic policy generated for testing PolicyLens. {company} does not exist.*",
             "## 1. Purpose and Scope", BOILERPLATE]
    for n, (key, snippets) in enumerate(sections.items(), start=2):
        heading = generate_text(call_text, HEADING_SYSTEM, "\n\n".join(snippets), "", "heading")
        parts.append(f"## {n}. {heading or 'Security Controls ' + str(n - 1)}")
        parts.extend(snippets)
    return {"markdown": "\n\n".join(parts) + "\n", "labels": labels,
            "details": details, "dropped": dropped}


# ---- whole dataset ------------------------------------------------------------
def run_synth(standard, out_dir, call_json, call_text, dev_policies=3, test_policies=2,
              reqs_per_policy=40, seed=7, llm_name="", overwrite=False, progress=print,
              rich_dev_policies=0, rich_test_policies=0):
    reqs = load_requirements(standard)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    split_path = out / "split.json"
    if split_path.exists():
        split = json.loads(split_path.read_text(encoding="utf-8"))
    else:
        split = split_ids(reqs, seed=seed)
        split_path.write_text(json.dumps(split, indent=2), encoding="utf-8")

    cache_path = out / "elements_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    by_id = {r["req_id"]: r for r in reqs}
    manifest = {"standard": standard, "prompt_version": PROMPT_VERSION, "generator_llm": llm_name,
                "seed": seed, "policies": []}
    old_manifest = out / "manifest.json"
    if old_manifest.exists():  # keep entries of policies generated in earlier runs
        try:
            manifest["policies"] = json.loads(old_manifest.read_text(encoding="utf-8")).get("policies", [])
        except ValueError:
            pass
    audit_rows = []

    plan = [(f"dev{i + 1:02d}", "dev") for i in range(dev_policies)] + \
           [(f"test{i + 1:02d}", "test") for i in range(test_policies)] + \
           [(f"devp{i + 1:02d}", "dev") for i in range(rich_dev_policies)] + \
           [(f"testp{i + 1:02d}", "test") for i in range(rich_test_policies)]
    for idx, (name, which) in enumerate(plan):
        md_path = out / f"{name}.md"
        if md_path.exists() and not overwrite:
            progress(f"{name}: exists, skipping (use --overwrite to regenerate)")
            continue
        pool = [by_id[i] for i in split[which] if i in by_id]
        rng = random.Random(f"{seed}-{name}")
        progress(f"Generating {name} ({which}, up to {reqs_per_policy} requirements)...")
        res = generate_policy(pool, name, COMPANIES[idx % len(COMPANIES)], call_json, call_text,
                              cache, reqs_per_policy, rng, progress,
                              partial_rich=name.startswith(("devp", "testp")))
        md_path.write_text(res["markdown"], encoding="utf-8")
        pd.DataFrame(res["labels"]).to_csv(out / f"{name}_labels.csv", index=False)
        (out / f"{name}_detail.json").write_text(
            json.dumps(res["details"], indent=2, ensure_ascii=False), encoding="utf-8")
        cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
        counts = pd.DataFrame(res["labels"])["label"].value_counts().to_dict()
        manifest["policies"] = [p for p in manifest["policies"] if p["name"] != name]
        manifest["policies"].append({"name": name, "split": which, "labels": counts,
                                     "dropped": res["dropped"]})
        for row in random.Random(f"{seed}-audit-{name}").sample(
                res["labels"], min(10, len(res["labels"]))):
            d = res["details"][row["req_id"]]
            audit_rows.append({"policy": name, "req_id": row["req_id"], "label": row["label"],
                               "kind": row["kind"], "requirement": d["requirement"],
                               "elements_stated": " | ".join(d["included"]),
                               "policy_text": d["snippet"] or "(omitted from the policy)",
                               "label_ok": ""})
        progress(f"{name}: {counts}; dropped {len(res['dropped'])}")

    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if audit_rows:
        pd.DataFrame(audit_rows).to_csv(out / "audit_sample.csv", index=False)
    return manifest


def audit_report(path):
    """Summarise a hand-filled audit sheet (label_ok = yes / no)."""
    df = pd.read_csv(path, dtype=str).fillna("")
    done = df[df["label_ok"].str.strip() != ""]
    if done.empty:
        return "No rows filled in yet. Put yes or no in the label_ok column."
    ok = (done["label_ok"].str.strip().str.lower().isin(["yes", "y"])).sum()
    lines = [f"Checked {len(done)} of {len(df)} rows: {ok} correct, "
             f"label noise about {100 * (len(done) - ok) / len(done):.0f}%."]
    bad = done[~done["label_ok"].str.strip().str.lower().isin(["yes", "y"])]
    if len(bad):
        lines.append("Wrong labels by kind: " + ", ".join(
            f"{k}={v}" for k, v in bad["kind"].value_counts().items()))
    return "\n".join(lines)


def interactive_audit(path, input_fn=input, print_fn=print):
    """Walk through unchecked audit rows in the terminal; saves after every answer."""
    df = pd.read_csv(path, dtype=str).fillna("")
    todo = df.index[df["label_ok"].str.strip() == ""].tolist()
    for n, i in enumerate(todo, start=1):
        r = df.loc[i]
        print_fn(f"\n--- {n}/{len(todo)} | {r['policy']} | requirement {r['req_id']} | "
                 f"LABEL: {r['label'].upper()} ({r['kind']})")
        print_fn("REQUIREMENT: " + r["requirement"][:700])
        print_fn("ELEMENTS THE POLICY SHOULD STATE: " + (r["elements_stated"] or "(none)"))
        print_fn("POLICY TEXT: " + r["policy_text"])
        while True:
            ans = input_fn("Does the policy text match the label? [y / n / s=skip / q=quit]: ").strip().lower()
            if ans in ("y", "n", "s", "q"):
                break
        if ans == "q":
            break
        if ans in ("y", "n"):
            df.loc[i, "label_ok"] = "yes" if ans == "y" else "no"
            df.to_csv(path, index=False)
    return audit_report(path)


def ollama_text_caller(model="llama3.2", temperature=0.4):
    from langchain_ollama import ChatOllama

    llm = ChatOllama(model=model, temperature=temperature)

    def call(system, user):
        return llm.invoke([("system", system), ("human", user)]).content

    return call
