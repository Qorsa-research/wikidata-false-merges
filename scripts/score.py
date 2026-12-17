"""ERI-G05 pilot scorer: applies the PLAN.md §5 decision table. Frozen with PLAN.md (PLAN.sha256).

Inputs (research/ere-gaps/eri/): out/pairs.json, out/guards.json, out/blind_key.json,
labels/annotator_A.csv, labels/annotator_B.csv, labels/adjudicated.csv (columns: sheet_id,label,error_type).
Run: python -I scripts/score.py   Self-check: python -I scripts/score.py --demo
"""
import csv, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = {"same": "same", "different": "false", "partial conflation": "false", "partial": "false", "cannot tell": "ct"}
ARMS = ("a", "a2", "b", "c1", "c2")  # c1 = prompt v1 (primary), c2 = prompt v2 (robustness, reported only)
RATE, POST, PRE = 0.05, "2026-11-01", "2025-01-01"  # contamination strata: surely after vs likely before the cutoff


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def kappa(x, y):
    n = len(x)
    if not n:
        return None
    po = sum(a == b for a, b in zip(x, y)) / n
    pe = sum((x.count(c) / n) * (y.count(c) / n) for c in set(x) | set(y))
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def threshold(scores, rate=RATE):
    """Smallest t with share(score >= t) <= rate on stood 'same' controls; flag = score >= t."""
    s = sorted(x for x in scores if x is not None)
    for t in sorted(set(s)):
        if sum(x >= t for x in s) <= rate * len(s):
            return t
    return math.inf


def arm(rows, k):
    cases = [r for r in rows if r["kind"] == "case" and r["gold"] == "false"]
    ctrls = [r for r in rows if r["kind"] == "control" and r["gold"] == "same"]
    t = 0.5 if k in ("a", "a2") else threshold([r[k] for r in ctrls])
    fl = lambda r: r[k] is not None and r[k] >= t
    rk, fk = sum(map(fl, cases)), sum(map(fl, ctrls))
    return {"threshold": t, "recall": round(rk / len(cases), 3) if cases else None, "recall_ci": wilson(rk, len(cases)),
            "flag_rate": round(fk / len(ctrls), 3) if ctrls else None, "flag_ci": wilson(fk, len(ctrls)), "n_false": len(cases), "n_same": len(ctrls),
            "flagged_case_ids": [r["pair"] for r in cases if fl(r)]}


def decide(rows, kap, n_planned):
    """rows: pairs with snapshots and a gold label. Returns (row name, report)."""
    rep = {"kappa": kap, "pairs_scored": len(rows), "missing_share": round(1 - len(rows) / n_planned, 3)}
    cs = [r for r in rows if r["kind"] == "case" and r["gold"] != "ct"]
    k = sum(r["gold"] == "false" for r in cs)
    rep["share"], rep["share_ci"], rep["cases_decided"] = (round(k / len(cs), 3) if cs else None), wilson(k, len(cs)), len(cs)
    rep["arms"] = {a: arm(rows, a) for a in ARMS}
    c1 = rep["arms"]["c1"]["threshold"]
    strata = {}
    for name, keep in (("post", lambda r: r["merge_ts"] >= POST), ("pre", lambda r: r["merge_ts"] < PRE)):
        xs = [r for r in rows if r["kind"] == "case" and r["gold"] == "false" and keep(r)]
        strata[name] = (round(sum(r["c1"] is not None and r["c1"] >= c1 for r in xs) / len(xs), 3), len(xs)) if len(xs) >= 10 else (None, len(xs))
    rep["c1_recall_post_pre"] = strata
    rep["contamination_flag"] = None not in (strata["post"][0], strata["pre"][0]) and abs(strata["post"][0] - strata["pre"][0]) > 0.15
    hit = lambda a: rep["arms"][a]["recall"] is not None and rep["arms"][a]["recall"] >= 0.80 and rep["arms"][a]["flag_rate"] <= RATE
    if kap is None or kap < 0.6 or rep["missing_share"] > 0.10:
        return "INVALID", rep
    if rep["share"] is None or rep["share"] < 0.30 or rep["share_ci"][1] < 0.38:
        return "KILL-GOLD", rep
    if hit("a2"):
        return "RULE WINS", rep
    if any(hit(a) for a in ("a", "b", "c1")):
        return "SATURATED", rep
    rep["arms_not_run"] = [a for a in ("a", "a2", "b", "c1") if all(r[a] is None for r in rows)]
    if rep["arms_not_run"]:  # only an unrun arm can still turn GO into SATURATED
        return "GO (provisional: arm %s not run)" % ", ".join(rep["arms_not_run"]), rep
    return "GO", rep


def read_labels(name):
    p = os.path.join(ROOT, "labels", name)
    if not os.path.exists(p):
        return {}
    return {r["sheet_id"]: GOLD[r["label"].strip().lower()] for r in csv.DictReader(open(p, encoding="utf-8-sig")) if r.get("label", "").strip()}


def main():
    load = lambda n: json.load(open(os.path.join(ROOT, "out", n), encoding="utf-8"))
    pairs, guards, key = load("pairs.json"), load("guards.json"), load("blind_key.json")
    A, B, adj = read_labels("annotator_A.csv"), read_labels("annotator_B.csv"), read_labels("adjudicated.csv")
    both = sorted(set(A) & set(B))
    kap = kappa([A[s] for s in both], [B[s] for s in both])
    gold = {}
    for s, p in key.items():
        if s in both:
            gold[p] = adj.get(s, A[s] if A[s] == B[s] else None)
        elif s in A:
            gold[p] = A[s]
    unlabelled = [p["pair"] for p in pairs if p.get("snap_ok") and gold.get(p["pair"]) is None and p["pair"] not in
                  {key[s] for s in both if A[s] != B[s]}]
    if unlabelled:
        sys.exit(f"{len(unlabelled)} pairs with a snapshot have no label; rerun the rater batches first")
    unadj = [s for s in both if A[s] != B[s] and s not in adj]
    if unadj:
        sys.exit(f"{len(unadj)} disagreements without an adjudicated label")
    rows = [{**p, **guards[p["pair"]], "gold": gold[p["pair"]]} for p in pairs if p.get("snap_ok") and p["pair"] in gold]
    row, rep = decide(rows, kap, len(pairs))
    rep["decision"], rep["double_annotated"] = row, len(both)
    json.dump(rep, open(os.path.join(ROOT, "out", "score.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "arms"}, indent=1))
    for a, v in rep["arms"].items():
        print(a, {k: v[k] for k in ("threshold", "recall", "recall_ci", "flag_rate", "flag_ci", "n_false", "n_same")})
    print("DECISION:", row)


def _demo():
    import random
    rnd = random.Random(0)

    def rows(share, a2_hit):
        out = []
        for i in range(150):
            f = i < share * 150
            out.append({"pair": f"c{i}", "kind": "case", "gold": "false" if f else "same", "merge_ts": "2026-11-10" if i % 2 else "2020-01-01",
                        "a": 0, "a2": int(f and a2_hit), "b": rnd.random(), "c1": rnd.random() * 100, "c2": 50.0})
        for i in range(200):
            out.append({"pair": f"k{i}", "kind": "control", "gold": "same", "merge_ts": "2026-11-10", "a": int(i < 30),
                        "a2": int(i < 4), "b": rnd.random(), "c1": rnd.random() * 100, "c2": 50.0})
        return out

    assert decide(rows(0.5, False), 0.5, 350)[0] == "INVALID"
    assert decide(rows(0.5, False), 0.8, 400)[0] == "INVALID"  # 12.5% missing snapshots
    assert decide(rows(0.2, False), 0.8, 350)[0] == "KILL-GOLD"
    assert decide(rows(0.5, True), 0.8, 350)[0] == "RULE WINS"
    r, rep = decide(rows(0.5, False), 0.8, 350)
    assert r == "GO" and rep["arms"]["b"]["flag_rate"] <= RATE and rep["arms"]["a"]["flag_rate"] == 0.15, rep["arms"]["a"]
    nc = [{**r, "c1": None, "c2": None} for r in rows(0.5, False)]
    assert decide(nc, 0.8, 350)[0] == "GO (provisional: arm c1 not run)"
    assert threshold([0] * 19 + [100]) == 100 and threshold([0, 0, 0, 0, 100] * 4) == math.inf and threshold([50] * 20) == math.inf
    assert kappa(["same", "false"] * 5, ["same", "false"] * 5) == 1.0
    lo, hi = wilson(45, 150)
    assert lo < 0.30 < hi < 0.38 + 0.02
    print("score self-check OK")


if __name__ == "__main__":
    _demo() if "--demo" in sys.argv else main()
