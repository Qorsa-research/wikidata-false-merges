"""ERI-G05 step-0 gate on the saved 30-day restore list (no annotation, no model calls).

Inputs (git-ignored, from two read-only Wikidata API queries on 2026-12-03):
  out/restores_20261203.json   list=recentchanges, rctag=mw-removed-redirect, ns 0
  out/merge_revs_20261203.json the revision each restore undid (old_revid)
Gate (DA step 0, research/synthesis/novelty/ERI-G05-ere.md §5): explicit false-merge wording
in >= 10% of restores after capping each merging user and each restoring user.
Run from research/ere-gaps/eri: python -I scripts/step0_gate.py
"""
import collections, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = 5  # ponytail: one cap for merging and restoring users; batch = same restorer
OTHER = re.compile(r"wrong[- ]way|direction|sentido|older (item|version)|newer item to the older|repurpos|error, will try|self-revert|batch"
                   r"|auditoria|recupera", re.I)  # checked before FALSE: direction swaps and the PT territorial batch
FALSE = re.compile(r"incorrect|wrong(ly)? merge|bad merge|wrong (item|target|ship|redirect)|merged with wrong|erroneous|mistaken"
                   r"|not the same|different|verschieden|distint|distinct|separate|staat los|shouldn'?t have (been )?merged"
                   r"|should not have been merged|not synonymous|inadequate redirect|do not (merge|redirect)|don't merge|not about"
                   r"|conflat|unmerg", re.I)
MERGE = re.compile(r"wbmergeitems|merged? (with|into)|redirect", re.I)


def load(name):
    return json.load(open(os.path.join(ROOT, "out", name), encoding="utf-8"))


def code(comment):
    c = re.sub(r"/\*.*?\*/", " ", comment or "")  # drop the auto-summary block
    if OTHER.search(c):
        return "other"
    if FALSE.search(c):
        return "false"
    return "none" if not c.strip() or c.strip().lower().startswith(("undid", "restored", "reverted")) and not FALSE.search(c) else "reason"


def main():
    rc = load("restores_20261203.json")["query"]["recentchanges"]
    merges = load("merge_revs_20261203.json")
    rows = []
    for r in rc:
        m = merges.get(str(r.get("old_revid")), {})
        rows.append({"restorer": r.get("user"), "merger": m.get("user"), "rereverted": "mw-reverted" in r.get("tags", []),
                     "was_merge": bool(MERGE.search(m.get("comment") or "")), "code": code(r.get("comment"))})
    seen_m, seen_r, kept = collections.Counter(), collections.Counter(), []
    for x in rows:
        if x["rereverted"]:
            continue
        if seen_m[x["merger"]] >= CAP or seen_r[x["restorer"]] >= CAP:
            continue
        seen_m[x["merger"]] += 1
        seen_r[x["restorer"]] += 1
        kept.append(x)
    def share(xs):
        n = len(xs)
        f = sum(x["code"] == "false" for x in xs)
        return {"n": n, "explicit_false": f, "share": round(f / n, 3) if n else None,
                "codes": dict(collections.Counter(x["code"] for x in xs))}
    out = {"all": share(rows), "rereverted": sum(x["rereverted"] for x in rows),
           "undid_a_merge_edit": sum(x["was_merge"] for x in rows),
           "capped": share(kept), "cap": CAP,
           "top_mergers": collections.Counter(x["merger"] for x in rows).most_common(5).__len__(),
           "distinct_mergers": len({x["merger"] for x in rows}), "distinct_restorers": len({x["restorer"] for x in rows})}
    out["gate"] = "PASS" if out["capped"]["share"] is not None and out["capped"]["share"] >= 0.10 else "FAIL"
    json.dump(out, open(os.path.join(ROOT, "out", "step0_gate.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    assert code("Undid revision 1 by X: different person") == "false"
    assert code("wrong-way merge, older item has more history") == "other"
    main()
