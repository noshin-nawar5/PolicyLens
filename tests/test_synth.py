import json
import random

import pandas as pd

from policylens.synth import (audit_report, choose_level, generate_policy, generate_text,
                              pick_elements, split_ids, too_similar, valid_text)

REQS = [
    {"standard": "s", "req_id": f"{c}.{i}", "title": f"Requirement {c}.{i}",
     "text": f"Systems must apply control number {i} in area {c} and keep records of it.",
     "section_id": f"{c}", "section_title": f"Area {c}"}
    for c in range(1, 6) for i in range(1, 9)
]


def fake_json(system, user):
    return json.dumps({"elements": ["state the owner", "state the frequency", "keep a record"]})


def fake_text(system, user):
    if "short section title" in system.lower():
        return "Operational Controls"
    if "exactly ONE sentence" in system:
        return "The Company takes this subject seriously and will handle it sensibly."
    # write exactly the controls it was asked to state (like a faithful LLM would)
    controls = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
    return ("The Company will " + "; and will ".join(controls) + ". This is part of how the "
            "business runs day to day across every team.")


def test_split_is_disjoint_and_stratified():
    sp = split_ids(REQS, dev_frac=0.7, seed=1)
    assert not set(sp["dev"]) & set(sp["test"])
    assert len(sp["dev"]) + len(sp["test"]) == len(REQS)
    assert {i.split(".")[0] for i in sp["test"]} == {"1", "2", "3", "4", "5"}


def test_levels_and_elements_follow_the_rules():
    rng = random.Random(0)
    assert choose_level(1, rng) in ("covered", "gap")  # partial impossible with 1 element
    els = ["a", "b", "c"]
    assert pick_elements(els, "covered", rng) == els
    assert pick_elements(els, "gap", rng) == []
    for _ in range(50):
        part = pick_elements(els, "partial", rng)
        assert 1 <= len(part) < len(els)


def test_validators_reject_leaks_copies_and_bad_shapes():
    req = "The entity shall review all audit logs at least once daily and keep them for a year."
    good = "The Company checks its audit trails every day and retains them for twelve months."
    assert valid_text(good, req, "snippet")
    assert not valid_text("Under PCI DSS the Company reviews logs daily as a rule here.", req, "snippet")
    assert not valid_text("See requirement 10.4.1 for how the Company handles log review.", req, "snippet")
    assert not valid_text(req, req, "snippet") and too_similar(req, req)
    assert not valid_text("Too short.", req, "snippet")
    assert not valid_text("The Company cares a lot. It also cares about much more than this.", req, "vague")


def test_generate_text_retries_then_gives_up():
    calls = []

    def flaky(system, user):
        calls.append(1)
        return "Per OWASP guidance the Company does something specific and rather detailed here."

    assert generate_text(flaky, "s", "u", "req", "snippet", retries=3) is None
    assert len(calls) == 3


def test_generate_policy_labels_match_construction():
    res = generate_policy(REQS, "dev01", "Orchid Wallet", fake_json, fake_text, {}, 20,
                          random.Random(3), progress=None)
    df = pd.DataFrame(res["labels"])
    assert len(df) == 20 and not res["dropped"]
    assert set(df["label"]) <= {"covered", "partial", "gap"}
    cov = df[df["label"] == "covered"]
    par = df[df["label"] == "partial"]
    gap = df[df["label"] == "gap"]
    assert (cov["n_included"] == cov["n_elements"]).all()
    assert ((par["n_included"] >= 1) & (par["n_included"] < par["n_elements"])).all()
    assert (gap["n_included"] == 0).all()
    assert set(gap["kind"]) <= {"gap_vague", "gap_omitted"}
    md = res["markdown"]
    assert md.startswith("# Orchid Wallet Information Security Policy")
    assert "## 1. Purpose and Scope" in md and "Operational Controls" in md
    # every gap_omitted requirement has no paragraph, every covered one has text
    for rid in gap[gap["kind"] == "gap_omitted"]["req_id"]:
        assert res["details"][rid]["snippet"] is None
    for rid in cov["req_id"]:
        assert res["details"][rid]["snippet"] in md


def test_unwritable_rows_are_dropped_not_mislabelled():
    def always_bad(system, user):
        return "Per PCI DSS the Company does something specific and rather detailed here."

    res = generate_policy(REQS, "dev01", "Orchid Wallet", fake_json, always_bad, {}, 10,
                          random.Random(5), progress=None)
    kept = {r["req_id"] for r in res["labels"]}
    assert all(r["label"] == "gap" for r in res["labels"])  # only gaps can be kept
    assert res["dropped"] and not kept & set(res["dropped"])


def test_audit_report(tmp_path):
    p = tmp_path / "audit.csv"
    pd.DataFrame({"kind": ["covered", "partial", "gap_vague", "covered"],
                  "label_ok": ["yes", "no", "yes", ""]}).to_csv(p, index=False)
    out = audit_report(p)
    assert "Checked 3 of 4" in out and "2 correct" in out and "partial=1" in out


def test_inflected_copy_and_pci_jargon_are_rejected():
    req = "A policy is: Established. Published. Maintained. Disseminated to all relevant personnel, as well as to relevant vendors."
    copy = "The Company establishes, publishes, maintains, disseminates to relevant personnel, disseminates to relevant vendors the policy."
    assert too_similar(copy, req)
    assert not valid_text("The Company hires an independent tester that holds no QSA or ASV status and reports findings.", "x", "snippet")
    assert not valid_text("Each TPSP acknowledges in writing that it is responsible for the data it holds here.", "x", "snippet")


def test_interactive_audit_saves_answers(tmp_path):
    from policylens.synth import interactive_audit
    p = tmp_path / "a.csv"
    pd.DataFrame({"policy": ["dev01"] * 3, "req_id": ["1", "2", "3"], "label": ["covered"] * 3,
                  "kind": ["covered", "partial", "gap_vague"], "requirement": ["r"] * 3,
                  "elements_stated": ["e"] * 3, "policy_text": ["t"] * 3, "label_ok": [""] * 3}).to_csv(p, index=False)
    answers = iter(["x", "y", "n", "q"])  # invalid key, yes, no, then quit
    out = interactive_audit(p, input_fn=lambda _: next(answers), print_fn=lambda *_: None)
    saved = pd.read_csv(p, dtype=str).fillna("")
    assert list(saved["label_ok"]) == ["yes", "no", ""]
    assert "Checked 2 of 3" in out and "1 correct" in out


# ---- v3: element-aware checks (added after the first audit found ~20% noise) ----
def test_included_elements_must_appear_in_text():
    req = "Pre-production environments are separated from production environments."
    elements = ["Pre-production environments are separated from production"]
    off_topic = "Access controls are enforced so that changes to system components are managed securely and approved."
    assert not valid_text(off_topic, req, "snippet", included=elements)
    assert valid_text("The Company keeps pre-production systems separated from production systems at all times.",
                      "Segregation exists", "snippet", included=elements)


def test_partial_must_leave_the_omitted_element_out():
    req = "Passwords are set unique and forced to change after first use."
    inc = ["Passwords are unique for each user"]
    omit = ["Passwords are changed immediately after first use"]
    leaks = "Each user has a unique password that is changed immediately after first use by the user."
    clean = "Each user is given a unique password by the Company when the account is created today."
    assert not valid_text(leaks, req, "snippet", included=inc, omitted=omit)
    assert valid_text(clean, "x", "snippet", included=inc, omitted=omit)


def test_vague_line_must_not_restate_a_short_requirement():
    req = 'The access control system(s) is set to "deny all" by default.'
    restated = 'The access control system(s) shall be set to "deny all" by default, ensuring strong security for the Company.'
    vague = "The Company values careful and thoughtful protection of the information it looks after."
    assert not valid_text(restated, req, "vague")
    assert valid_text(vague, req, "vague")


# ---- v4: partial only for real lists ------------------------------------------
from policylens.synth import bullet_elements


def test_bullet_elements_only_for_real_lists():
    listy = "Access is controlled as follows: - Visitors are authorized before entering. - Visitors are escorted at all times."
    assert bullet_elements(listy) == ["Visitors are authorized before entering.", "Visitors are escorted at all times."]
    assert bullet_elements("Change passwords every 90 days, OR - Analyse the posture of accounts dynamically.") == []
    assert bullet_elements("Roles and responsibilities are documented, assigned, and understood.") == []


def test_partial_never_appears_for_requirements_without_a_list():
    res = generate_policy(REQS, "dev01", "Orchid Wallet", fake_json, fake_text, {}, 30,
                          random.Random(11), progress=None)
    assert all(r["label"] != "partial" for r in res["labels"])


def test_partial_uses_the_bullets_as_elements():
    reqs = [{"standard": "s", "req_id": f"9.{i}", "title": f"List {i}",
             "text": "Controls apply as follows: - The owner reviews the register each quarter. "
                     "- The register records every change made by staff. - Results go to the board.",
             "section_id": "9", "section_title": "Lists"} for i in range(1, 25)]

    def echo(system, user):
        if "short section title" in system.lower():
            return "Register Controls"
        if "exactly ONE sentence" in system:
            return "The Company values careful and thoughtful protection of what it looks after."
        controls = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
        body = " ".join(controls).replace("The owner", "A named manager").replace("staff", "personnel")
        return "The Company confirms that " + body[0].lower() + body[1:] + " This is part of daily practice here."

    res = generate_policy(reqs, "dev01", "Orchid Wallet", fake_json, echo, {}, 24,
                          random.Random(2), progress=None)
    par = [r for r in res["labels"] if r["label"] == "partial"]
    for r in res["labels"]:
        assert r["n_elements"] == 3
    for r in par:
        assert 1 <= r["n_included"] < 3


def test_partial_rich_policies_only_use_lists_and_have_many_partials():
    reqs = [{"standard": "s", "req_id": f"9.{i}", "title": f"List {i}",
             "text": "Controls apply as follows: - The owner reviews the register each quarter. "
                     "- The register records every change made by staff. - Results go to the board.",
             "section_id": "9", "section_title": "Lists"} for i in range(1, 41)]
    mixed = reqs + REQS  # REQS have no bullet list: they must be ignored

    def echo(system, user):
        if "short section title" in system.lower():
            return "Register Controls"
        if "exactly ONE sentence" in system:
            return "The Company values careful and thoughtful protection of what it looks after."
        controls = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
        body = " ".join(controls).replace("The owner", "A named manager").replace("staff", "personnel")
        return "The Company confirms that " + body[0].lower() + body[1:] + " This is part of daily practice here."

    res = generate_policy(mixed, "devp01", "Orchid Wallet", fake_json, echo, {}, 40,
                          random.Random(3), progress=None, partial_rich=True)
    ids = {r["req_id"] for r in res["labels"]}
    assert ids and all(i.startswith("9.") for i in ids)
    assert sum(r["label"] == "partial" for r in res["labels"]) >= 0.3 * len(res["labels"])
