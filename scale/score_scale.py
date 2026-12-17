"""ERI-G05 scale-up scorer: applies the scale/PLAN.md section 5 decision table and the owner's three bars.
Frozen with scale/PLAN.md (scale/PLAN.sha256). Statistics (Wilson CI, kappa, the 5% threshold rule, per-arm recall)
are the pilot's, imported from scripts/score.py.

Inputs: out/scale/pairs.json, guards.json, blind_key.json; scale/labels/annotator_A.csv, annotator_B.csv,
adjudicated.csv; scale/labels/opus/out/*.jsonl (exposure flags).
Run from research/ere-gaps/eri: python -I -X utf8 scale/score_scale.py     Self-check: ... --demo
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "scripts")]
import score

OUT, LABELS = os.path.join(ROOT, "out", "scale"), os.path.join(HERE, "labels")
ARMS = ("a", "a2", "b", "c1", "cf")  # cf = guard (c) with the fine score
LLM_ARMS = ("c1", "cf")
RATES = (0.01, 0.02, 0.05, 0.10, 0.15, 0.20)
QUARTERS = (("Q1", "2025-12", "2026-02"), ("Q2", "2026-03", "2026-05"), ("Q3", "2026-06", "2026-08"), ("Q4", "2026-09", "2026-11"))


def quarter(undo_ts):
    return next((q for q, lo, hi in QUARTERS if lo <= undo_ts[:7] <= hi), None)


def curve(rows, k):
    """Recall on silver false merges at each flag budget on stood 'same' controls (the pilot's threshold rule)."""
    cases = [r for r in rows if r["kind"] == "case" and r["gold"] == "false"]
    ctrls = [r for r in rows if r["kind"] == "control" and r["gold"] == "same"]
    out = {}
    for rate in RATES:
        t = score.threshold([r[k] for r in ctrls], rate)
        fl = lambda r: r[k] is not None and r[k] >= t
        out[str(rate)] = {"threshold": t, "recall": round(sum(map(fl, cases)) / len(cases), 3) if cases else None,
                          "flag_rate": round(sum(map(fl, ctrls)) / len(ctrls), 3) if ctrls else None}
    return out


def decide(rows, kap, n_planned, exposure_share):
    """rows: pairs with snapshots, a gold label ('same' / 'false' / 'ct') and a raw label. Returns (row name, report)."""
    rep = {"kappa": kap, "pairs_scored": len(rows), "missing_share": round(1 - len(rows) / n_planned, 3), "exposure_share": exposure_share}
    cs = [r for r in rows if r["kind"] == "case" and r["gold"] != "ct"]
    k, s = sum(r["gold"] == "false" for r in cs), sum(r["label"] == "different" for r in cs)
    rep["cases_decided"] = len(cs)
    rep["share"], rep["share_ci"] = (round(k / len(cs), 3) if cs else None), score.wilson(k, len(cs))
    rep["strict_share"], rep["strict_ci"] = (round(s / len(cs), 3) if cs else None), score.wilson(s, len(cs))
    rep["arms"] = {}
    for a in ARMS:
        rep["arms"][a] = score.arm(rows, a)
        del rep["arms"][a]["flagged_case_ids"]
    rep["curves"] = {a: curve(rows, a) for a in ("b", "c1", "cf")}
    by_q = {}
    for q, _, _ in QUARTERS:
        xs = [r for r in cs if quarter(r["undo_ts"]) == q]
        d = sum(r["label"] == "different" for r in xs)
        by_q[q] = {"n": len(xs), "strict_share": round(d / len(xs), 3) if xs else None, "ci": score.wilson(d, len(xs))}
    rep["strict_by_quarter"] = by_q
    qs = [v["strict_share"] for v in by_q.values() if v["strict_share"] is not None]
    rep["quarter_spread"] = round(max(qs) - min(qs), 3) if len(qs) == len(QUARTERS) else None
    c1, strata = rep["arms"]["c1"]["threshold"], {}
    for name, keep in (("post", lambda r: r["merge_ts"] >= score.POST), ("pre", lambda r: r["merge_ts"] < score.PRE)):
        xs = [r for r in rows if r["kind"] == "case" and r["gold"] == "false" and keep(r)]
        strata[name] = (round(sum(r["c1"] is not None and r["c1"] >= c1 for r in xs) / len(xs), 3), len(xs)) if len(xs) >= 10 else (None, len(xs))
    rep["c1_recall_post_pre"] = strata
    rep["contamination_flag"] = None not in (strata["post"][0], strata["pre"][0]) and abs(strata["post"][0] - strata["pre"][0]) > 0.15
    hit = lambda a: rep["arms"][a]["recall"] is not None and rep["arms"][a]["recall"] >= 0.80 and rep["arms"][a]["flag_rate"] <= score.RATE
    rep["rule_arm_hit"] = [a for a in ("a", "a2", "b") if hit(a)]  # reported; the plan's bar 2 is about the LLM arms
    rep["bars"] = {"1_strict_share_lower_ci_ge_0.30": rep["strict_ci"][0] is not None and rep["strict_ci"][0] >= 0.30,
                   "2_no_llm_arm_at_0.80_recall_le_0.05_flags": not any(hit(a) for a in LLM_ARMS),
                   "3_quarter_spread_le_0.15": rep["quarter_spread"] is not None and rep["quarter_spread"] <= 0.15}
    rep["arms_not_run"] = [a for a in ARMS if all(r[a] is None for r in rows)]
    if kap is None or kap < 0.6 or rep["missing_share"] > 0.10 or (exposure_share or 0) > 0.10:
        return "INVALID", rep
    if rep["share"] is None or rep["share"] < 0.30 or rep["share_ci"][1] < 0.38:
        return "KILL-GOLD", rep
    if not rep["bars"]["2_no_llm_arm_at_0.80_recall_le_0.05_flags"]:
        return "NO HEADROOM", rep
    failed = [b[0] for b, ok in rep["bars"].items() if not ok]
    if failed:
        return "SILVER ONLY (bar %s fails)" % " and ".join(failed), rep
    if set(rep["arms_not_run"]) & set(LLM_ARMS):  # only an unrun LLM arm can still turn PROMISE into NO HEADROOM
        return "PROMISE (provisional: arm %s not run)" % ", ".join(rep["arms_not_run"]), rep
    return "PROMISE", rep


def read_raw(name):
    p = os.path.join(LABELS, name)
    if not os.path.exists(p):
        return {}
    return {r["sheet_id"]: r["label"].strip().lower() for r in csv.DictReader(open(p, encoding="utf-8-sig")) if r.get("label", "").strip()}


def exposure(key):
    """Share of labelled pairs where a rater pass set the exposure flag."""
    d, flagged = os.path.join(LABELS, "opus", "out"), set()
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        for l in open(os.path.join(d, n), encoding="utf-8"):
            if l.strip():
                try:
                    r = json.loads(l)
                except ValueError:
                    continue
                if r.get("exposure") is True and r.get("sheet_id") in key:
                    flagged.add(r["sheet_id"])
    return round(len(flagged) / len(key), 3) if key else None


def main():
    load = lambda n: json.load(open(os.path.join(OUT, n), encoding="utf-8"))
    pairs, guards, key = load("pairs.json"), load("guards.json"), load("blind_key.json")
    A, B, adj = read_raw("annotator_A.csv"), read_raw("annotator_B.csv"), read_raw("adjudicated.csv")
    both = sorted(set(A) & set(B))
    g = score.GOLD
    kap = score.kappa([g[A[s]] for s in both], [g[B[s]] for s in both])
    raw = {}
    for s, p in key.items():  # the pilot's rule: the adjudicated label where there is one, else pass A's
        if s in both:
            raw[p] = adj.get(s, A[s] if A[s] == B[s] else None)
        elif s in A:
            raw[p] = A[s]
    unlabelled = [p["pair"] for p in pairs if p.get("snap_ok") and raw.get(p["pair"]) is None]
    if unlabelled:
        sys.exit(f"{len(unlabelled)} pairs with a snapshot have no final label; finish the rater and adjudication batches first")
    rows = [{**p, **guards[p["pair"]], "label": raw[p["pair"]], "gold": g[raw[p["pair"]]]} for p in pairs if p.get("snap_ok")]
    row, rep = decide(rows, kap, len(pairs), exposure(key))
    rep["decision"], rep["double_annotated"] = row, len(both)
    rep["labels"] = {kind: {lab: sum(r["kind"] == kind and r["label"] == lab for r in rows) for lab in ("same", "different", "partial conflation", "cannot tell")}
                     for kind in ("case", "control")}
    json.dump(rep, open(os.path.join(OUT, "score.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("arms", "curves")}, indent=1))
    for a, v in rep["arms"].items():
        print(a, v)
    for a, v in rep["curves"].items():
        print(a, {r: (x["recall"], x["flag_rate"]) for r, x in v.items()})
    print("DECISION:", row)


def _demo():
    import random
    rnd = random.Random(0)

    def rows(strict, partial=0.2, cf_hit=False, drift=0.0):
        out, months = [], ["2025-12", "2026-03", "2026-06", "2026-09"]
        for i in range(1000):
            q = i % 4
            u = rnd.random()
            lab = "different" if u < strict + (drift if q == 3 else 0) else "partial conflation" if u < strict + partial else "same"
            f = lab != "same"
            out.append({"pair": f"c{i}", "kind": "case", "label": lab, "gold": "false" if f else "same", "merge_ts": "2026-11-10" if i % 2 else "2020-01-01",
                        "undo_ts": months[q] + "-15T00:00:00Z", "a": 0, "a2": 0, "b": rnd.random(), "c1": rnd.random() * 100,
                        "cf": (99.0 if f and cf_hit else rnd.random() * 90)})
        for i in range(1000):
            out.append({"pair": f"k{i}", "kind": "control", "label": "same", "gold": "same", "merge_ts": "2026-11-10", "undo_ts": "", "a": int(i < 150),
                        "a2": int(i < 20), "b": rnd.random(), "c1": rnd.random() * 100, "cf": rnd.random() * 90})
        return out

    assert decide(rows(0.4), 0.5, 2000, 0.0)[0] == "INVALID"
    assert decide(rows(0.4), 0.9, 2000, 0.2)[0] == "INVALID"  # too many exposures
    assert decide(rows(0.4), 0.9, 2400, 0.0)[0] == "INVALID"  # 16.7% missing snapshots
    assert decide(rows(0.1, 0.1), 0.9, 2000, 0.0)[0] == "KILL-GOLD"
    assert decide(rows(0.4, cf_hit=True), 0.9, 2000, 0.0)[0] == "NO HEADROOM"
    assert decide(rows(0.28), 0.9, 2000, 0.0)[0] == "SILVER ONLY (bar 1 fails)"
    assert decide(rows(0.36, drift=0.3), 0.9, 2000, 0.0)[0] == "SILVER ONLY (bar 3 fails)"
    r, rep = decide(rows(0.4), 0.9, 2000, 0.0)
    assert r == "PROMISE" and all(rep["bars"].values()) and rep["quarter_spread"] <= 0.15, (r, rep["bars"], rep["quarter_spread"])
    nc = [{**x, "c1": None, "cf": None} for x in rows(0.4)]
    assert decide(nc, 0.9, 2000, 0.0)[0].startswith("PROMISE (provisional")
    assert quarter("2026-02-28T23:59:59Z") == "Q1" and quarter("2026-11-30T00:00:00Z") == "Q4" and quarter("2025-11-30T00:00:00Z") is None
    print("score_scale self-check OK")


if __name__ == "__main__":
    _demo() if "--demo" in sys.argv else main()
