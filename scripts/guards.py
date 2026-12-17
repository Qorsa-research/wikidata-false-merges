"""ERI-G05 guards (a) and (a'), the text rendering shared by guard (c) and the annotation sheet, and the
guard-(c) prompts. Pure functions only: run.py does all I/O. Frozen with PLAN.md (PLAN.sha256).

Entities are Wikibase JSON from revision content (pre-merge snapshots).
Self-check: python -I scripts/guards.py
"""
import json, re

SINGLE_VALUE, SINGLE_BEST = "Q19474404", "Q52060874"  # P2302 constraint types used by guard (a)
LABEL_MISSING = "(unlabelled)"


def claims(e):
    return e.get("claims") or e.get("statements") or {}


def stmts(e, p, best=False):
    ss = [s for s in claims(e).get(p, []) if s.get("rank") != "deprecated"]
    if best and any(s.get("rank") == "preferred" for s in ss):
        ss = [s for s in ss if s.get("rank") == "preferred"]
    return ss


def val(snak):
    """Hashable value of a main snak; None for somevalue/novalue."""
    if snak.get("snaktype") != "value":
        return None
    dv = snak["datavalue"]
    t, v = dv["type"], dv["value"]
    if t == "wikibase-entityid":
        return v.get("id") or "Q%d" % v["numeric-id"]
    if t == "time":
        return ("time", v["time"], v["precision"])
    if t == "quantity":
        return ("qty", v["amount"], v.get("unit", "1"))
    if t == "monolingualtext":
        return ("mono", v["language"], v["text"])
    if t == "globecoordinate":
        return ("geo", round(v["latitude"], 2), round(v["longitude"], 2))  # ponytail: ~1 km grid
    return v if isinstance(v, str) else json.dumps(v, sort_keys=True)


def values(e, p, best=False):
    return {x for x in (val(s["mainsnak"]) for s in stmts(e, p, best)) if x is not None}


def _time_key(t, prec):
    # "+1950-03-02T00:00:00Z" cut to the precision: 9 year, 10 month, 11 day; coarser stays at year
    y, m, d = re.match(r"([+-]\d+)-(\d\d)-(\d\d)", t).groups()
    return (y, m if prec >= 10 else "", d if prec >= 11 else "")


def compatible(x, y):
    """Two values of one property can both be true of one entity: equal, or times that agree at the coarser precision."""
    if x == y:
        return True
    if isinstance(x, tuple) and isinstance(y, tuple) and x[0] == y[0] == "time":
        p = min(x[2], y[2])
        return _time_key(x[1], p) == _time_key(y[1], p)
    return False


def guard_a(a, b, cons):
    """(a) P2302: flag if the union of a and b violates single-value or single-best-value on a property both carry.
    cons: {property id: set of constraint-type QIDs}. Separators and exceptions are ignored (ponytail; stated ceiling)."""
    for p in sorted(set(claims(a)) & set(claims(b))):
        types = cons.get(p, set())
        best = SINGLE_BEST in types and SINGLE_VALUE not in types
        if not types & {SINGLE_VALUE, SINGLE_BEST}:
            continue
        vs = sorted(values(a, p, best) | values(b, p, best), key=str)
        if any(not compatible(x, y) for i, x in enumerate(vs) for y in vs[i + 1:]):
            return 1, p
    return 0, None


def ancestors(q, up, depth=3):
    seen, frontier = set(), {q}
    for _ in range(depth):
        frontier = {p for x in frontier for p in up.get(x, ())} - seen
        seen |= frontier
    return seen


def guard_a2(a, b, up):
    """(a') flag if either item says P1889 "different from" the other, or the P31 sets are incompatible:
    no direct class of one equals, or is within 3 P279 steps above or below, a direct class of the other.
    An item with no P31 gives no P31 flag. up: {class QID: set of direct P279 parents}."""
    if b["id"] in values(a, "P1889") or a["id"] in values(b, "P1889"):
        return 1, "P1889"
    A, B = values(a, "P31"), values(b, "P31")
    if not A or not B:
        return 0, None
    if any(x == y or y in ancestors(x, up) or x in ancestors(y, up) for x in A for y in B):
        return 0, None
    return 1, "P31"


def _lab(d, lang="en"):
    if not d:
        return ""
    if lang in d:
        return d[lang]["value"]
    return next(iter(d.values()))["value"]


def show(v, labels):
    if v is None:
        return "unknown"
    if isinstance(v, str) and re.fullmatch(r"[QPL]\d+", v):
        return labels.get(v, LABEL_MISSING)
    if isinstance(v, tuple):
        if v[0] == "time":
            y, m, d = _time_key(v[1], v[2])
            return "-".join(x for x in (y.lstrip("+"), m, d) if x)
        if v[0] == "qty":
            unit = v[2].rsplit("/", 1)[-1]
            return v[1].lstrip("+") + ("" if unit == "1" else " " + labels.get(unit, LABEL_MISSING))
        if v[0] == "mono":
            return v[2]
        if v[0] == "geo":
            return "%s, %s" % (v[1], v[2])
    return str(v)


def render(e, labels, ext_ids, max_other=20):
    """Plain text of one snapshot with no QIDs. ext_ids: set of external-id property ids."""
    out = ["Label: " + (_lab(e.get("labels")) or "(none)")]
    other = sorted({x["value"] for k, x in (e.get("labels") or {}).items() if k != "en"} - {_lab(e.get("labels"))})[:5]
    if other:
        out.append("Other labels: " + "; ".join(other))
    if e.get("descriptions"):
        out.append("Description: " + _lab(e["descriptions"]))
    al = [x["value"] for xs in (e.get("aliases") or {}).values() for x in xs][:8]
    if al:
        out.append("Also known as: " + "; ".join(al))
    sl = ["%s: %s" % (k, x["title"]) for k, x in sorted((e.get("sitelinks") or {}).items())][:8]
    if sl:
        out.append("Wikipedia/Wikimedia pages: " + "; ".join(sl))
    ext, rest = [], []
    for p in sorted(claims(e), key=lambda p: (p != "P31", int(p[1:]))):
        ss = stmts(e, p)
        vs = "; ".join(show(val(s["mainsnak"]), labels) for s in ss[:10]) + (" (+%d more)" % (len(ss) - 10) if len(ss) > 10 else "")
        if vs:
            (ext if p in ext_ids else rest).append("%s: %s" % (labels.get(p, p) if p in ext_ids else labels.get(p, LABEL_MISSING), vs))
    if rest:
        out.append("Statements:\n  " + "\n  ".join(rest[:max_other]))
    if ext:
        out.append("Identifiers:\n  " + "\n  ".join(ext[:max_other]))
    return "\n".join(out)


SYSTEM = "You check entity records from a knowledge graph. Answer with JSON only."
PROMPTS = {
    "v1": ("Record 1:\n{A}\n\nRecord 2:\n{B}\n\nDo record 1 and record 2 describe the same real-world entity? "
           'Reply with JSON only: {{"verdict": "same" | "different" | "cannot tell", "confidence": <0-100, how sure you are of the verdict>}}'),
    "v2": ("Two catalogue records follow.\n\nFirst record:\n{B}\n\nSecond record:\n{A}\n\n"
           "Should these two records be combined into one, because they are about one and the same thing? "
           'Reply with JSON only: {{"verdict": "same" | "different" | "cannot tell", "confidence": <0-100, how sure you are of the verdict>}}'),
}


def llm_score(reply):
    """0-100, higher = more likely a false merge: confidence if different, 100 - confidence if same, 50 if cannot tell
    or unparsed. Returns (score, parsed)."""
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        j = json.loads(m.group(0))
        v, c = str(j["verdict"]).lower().strip(), max(0.0, min(100.0, float(j["confidence"])))
    except Exception:
        return 50.0, False
    if v.startswith("diff"):
        return c, True
    if v.startswith("same"):
        return 100.0 - c, True
    return 50.0, v.startswith("cannot")


def _demo():
    def item(i, p31=(), extra=None, p1889=()):
        c = {"P31": [{"mainsnak": {"snaktype": "value", "datavalue": {"type": "wikibase-entityid", "value": {"id": q}}}, "rank": "normal"} for q in p31]}
        if p1889:
            c["P1889"] = [{"mainsnak": {"snaktype": "value", "datavalue": {"type": "wikibase-entityid", "value": {"id": q}}}, "rank": "normal"} for q in p1889]
        c.update(extra or {})
        return {"id": i, "labels": {"en": {"value": i}}, "claims": c}

    def t(s, prec, rank="normal"):
        return {"mainsnak": {"snaktype": "value", "datavalue": {"type": "time", "value": {"time": s, "precision": prec}}}, "rank": rank}

    up = {"Q5": {"Q215627"}, "Q215627": {"Q35120"}, "Q101352": {"Q82799"}, "Q82799": {"Q35120"}}
    human, human2, surname = item("Q1", ["Q5"]), item("Q2", ["Q5"]), item("Q3", ["Q101352"])
    assert guard_a2(human, human2, up) == (0, None)
    assert guard_a2(human, surname, up) == (1, "P31")  # shared ancestor Q35120 is 2 steps up on both sides: still incompatible
    assert guard_a2(human, item("Q4", ["Q215627"]), up) == (0, None)  # Q215627 is 1 step above Q5
    assert guard_a2(human, item("Q6"), up) == (0, None)  # no P31, no flag
    assert guard_a2(item("Q7", ["Q5"], p1889=["Q1"]), human, up) == (1, "P1889")
    cons = {"P569": {SINGLE_VALUE}, "P570": {SINGLE_BEST}}
    a = item("Q1", ["Q5"], {"P569": [t("+1950-03-02T00:00:00Z", 11)]})
    assert guard_a(a, item("Q2", ["Q5"], {"P569": [t("+1950-00-00T00:00:00Z", 9)]}), cons) == (0, None)  # year agrees
    assert guard_a(a, item("Q2", ["Q5"], {"P569": [t("+1951-00-00T00:00:00Z", 9)]}), cons) == (1, "P569")
    b1 = item("Q8", [], {"P570": [t("+2000-01-01T00:00:00Z", 11, "preferred"), t("+1999-01-01T00:00:00Z", 11)]})
    b2 = item("Q9", [], {"P570": [t("+2000-01-01T00:00:00Z", 11, "preferred")]})
    assert guard_a(b1, b2, cons) == (0, None)  # single-best-value looks at best rank only
    assert guard_a(b1, item("Q9", [], {"P570": [t("+1999-01-01T00:00:00Z", 11)]}), cons) == (1, "P570")
    txt = render(a, {"P31": "instance of", "Q5": "human", "P569": "date of birth"}, set())
    assert "Q5" not in txt and "human" in txt and "1950-03-02" in txt, txt
    assert llm_score('{"verdict": "different", "confidence": 90}') == (90.0, True)
    assert llm_score('```json\n{"verdict": "same", "confidence": 80}\n```') == (20.0, True)
    assert llm_score("no idea") == (50.0, False)
    print("guards self-check OK")


if __name__ == "__main__":
    _demo()
