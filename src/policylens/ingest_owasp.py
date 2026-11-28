"""OWASP Top 10 (markdown source) -> control rows from each "How to prevent" section.

OWASP Top 10 lists risks, not requirements. Each risk page has a "How to
prevent" section; every bullet there becomes one control row, prefixed by the
sentence that introduces its group (for example "There should be a patch
management process in place to: ..."). Licence: CC BY 3.0 - credit OWASP.
"""
import json
import re
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://raw.githubusercontent.com/OWASP/Top10/master/2025/docs/en/"
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")


IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)(\{:[^}]*\})?")


def _clean(text):
    text = IMG_RE.sub("", text)  # images first, so "![icon](...)" leaves nothing behind
    text = LINK_RE.sub(r"\1", text)
    text = re.sub(r"\{:[^}]*\}|[*`_]{1,3}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_owasp_markdown(md, standard_id, edition="2025"):
    """Return control rows from one risk page's markdown."""
    h1 = re.search(r"^#\s+(A\d{2}):\d{4}\s+(.+)$", md, re.M)
    if not h1:
        return []
    risk_id, risk_title = h1.group(1), _clean(h1.group(2))
    sec = re.search(r"^##\s+How to prevent\.?\s*$(.*?)(?=^##\s|\Z)", md, re.M | re.S | re.I)
    if not sec:
        return []

    rows, intro, n = [], "", 0

    def add(text):
        nonlocal n
        n += 1
        text = _clean(text)
        rows.append(
            {
                "standard": standard_id,
                "req_id": f"{risk_id}-P{n:02d}",
                "title": text if len(text) <= 110 else text[:107].rstrip() + "...",
                "text": text,
                "section_id": risk_id,
                "section_title": risk_title,
                "chapter": f"OWASP Top 10:{edition}",
            }
        )

    for block in re.split(r"\n\s*\n", sec.group(1).strip()):
        lines = block.split("\n")
        bullets, cur = [], None
        for ln in lines:
            if re.match(r"^[*-]\s+", ln):
                cur = re.sub(r"^[*-]\s+", "", ln)
                bullets.append(cur)
            elif cur is not None and ln.strip():  # nested bullet or wrapped line
                bullets[-1] += " " + ln.strip().lstrip("*- ")
        if bullets:
            short = all(len(_clean(b)) < 70 for b in bullets)
            if intro and short and len(bullets) > 1:
                # a list of short items (e.g. names of systems) is one control
                add(f"{intro} " + "; ".join(_clean(b) for b in bullets))
            else:
                for b in bullets:
                    add(f"{intro} {b}" if intro else b)
        else:
            para = _clean(block)
            if para.endswith(":"):
                intro = para
            elif para:
                add(para)
                intro = ""
    return rows


def ingest_owasp(std):
    src = std["source"]
    base = src.get("base_url", DEFAULT_BASE)
    cache = Path(src.get("cache_dir", "data/standards/owasp-top10-2025"))
    cache.mkdir(parents=True, exist_ok=True)
    reqs = []
    for name in src["files"]:
        path = cache / name
        if not path.exists():
            print(f"Downloading {name} ...")
            with urllib.request.urlopen(base + name, timeout=30) as r:
                path.write_bytes(r.read())
        reqs.extend(parse_owasp_markdown(path.read_text(encoding="utf-8"), std["id"]))
    out = Path(std["output"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(reqs, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(reqs)} control rows to {out}")
    return reqs
