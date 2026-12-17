"""ERI-G05 scale-up runner (scale/PLAN.md). Everything the plan leaves unchanged is the pilot's code: scripts/run.py
(API client and cache, caches, Lift Wing, guards (a), (a'), (b), sheets, label merging) and scripts/guards.py.
New here: sampling from the mediawiki_history rows, snapshots with continuation, and guard (c) with token logprobs.

Steps, in order:
  sample  snapshots  caches  [freeze]  sheet  [Opus raters A, B]  labels  [Opus ADJ]  labels  liftwing  llm  llm --pilot  guards
Run from research/ere-gaps/eri: python -I -X utf8 scale/run_scale.py <step> [--pilot] [--dry]
"""
import collections, json, math, os, random, sys, threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]  # -I drops the script dir
import run, guards, step0_gate, llm_client

PILOT_OUT = run.OUT
run.OUT = OUT = os.path.join(ROOT, "out", "scale")
run.LABELS = LABELS = os.path.join(HERE, "labels")
run.OPUS = os.path.join(LABELS, "opus")
run.SEED = SEED = 20261207
N_CASES, N_CTRL, N_REPEAT, LLM_CAP = 1000, 1000, 100, 2600
WINDOW, MODEL = "2025-12-01", run.MODEL
HIST = os.path.join(OUT, "history")
# 0-based columns of the mediawiki_history TSV (78 fields; wikitech "MediaWiki history dumps", checked 2026-12-04)
ENTITY, TYPE, TS, COMMENT, USER_HIST, USER, TITLE, NS, REDIR, REV, PARENT, TAGS = 2, 3, 4, 5, 8, 9, 30, 33, 35, 60, 61, 77
Row = collections.namedtuple("Row", "revid parent ts user comment title tags redir")


def iso(t):
    return t[:10] + "T" + t[11:19] + "Z"  # "2025-12-01 00:14:16.0" -> "2025-12-01T00:14:16Z"


def parse(line):
    """One dump line -> Row, or None when it is not a revision-create event in namespace 0."""
    x = line.rstrip("\n").split("\t")
    if len(x) != 78 or x[ENTITY] != "revision" or x[TYPE] != "create" or x[NS] != "0" or not x[REV].isdigit():
        return None
    return Row(int(x[REV]), int(x[PARENT]) if x[PARENT].isdigit() else 0, iso(x[TS]), x[USER] or x[USER_HIST] or None, x[COMMENT], x[TITLE],
               frozenset(x[TAGS].split(",")) if x[TAGS] else frozenset(), x[REDIR] == "true")


def dump_rows(stats):
    for n in sorted(os.listdir(HIST)):
        if n.endswith(".tsv"):
            assert os.path.exists(os.path.join(HIST, n[:-4] + ".ok")), n + " is incomplete"
            with open(os.path.join(HIST, n), encoding="utf-8", newline="\n") as f:
                for line in f:
                    r = parse(line)
                    stats["lines"] += 1
                    if r:
                        yield r
                    else:
                        stats["skipped"] += 1


def sample():
    rnd, stats = random.Random(SEED), collections.Counter()
    rev, restores, tos, froms, botred = {}, [], collections.defaultdict(list), collections.defaultdict(list), []
    for r in dump_rows(stats):
        rev[r.revid] = r
        if "mw-removed-redirect" in r.tags:
            restores.append(r)
        if "wbmergeitems-from" in r.comment:
            froms[(r.title, run.target(r.comment, r.title))].append(r)
        elif "wbmergeitems-to" in r.comment and r.redir and not run.isbot(r.user):
            tos[r.ts[:7]].append(r)
        elif "wbcreateredirect" in r.comment and r.redir and run.isbot(r.user) and run.target(r.comment, r.title):
            botred.append(r)

    def from_parent(tgt, src, when):
        """Target's revision just before the merge: the parent of its wbmergeitems-from edit, within 10 minutes of `when`."""
        best = None
        for f in froms.get((tgt, src), ()):
            d = abs((run.ts(f.ts) - run.ts(when)).total_seconds())
            if d <= 600 and (best is None or d < best[0]):
                best = (d, f.parent)
        return best[1] if best else None

    # the revision each restore undid: from the dump rows, else (merges before the 12 months) from the API
    info = {}
    for ch in run.chunks(sorted({r.parent for r in restores if r.parent and r.parent not in rev})):
        for pg in run.api(action="query", prop="revisions", revids="|".join(map(str, ch)), rvprop="ids|timestamp|user|comment|tags")["query"].get("pages", []):
            for rv in pg.get("revisions", []):
                info[rv["revid"]] = {"revid": rv["revid"], "timestamp": rv["timestamp"], "user": rv.get("user"), "comment": rv.get("comment")}

    def undone(r):
        m = rev.get(r.parent)
        return {"revid": m.revid, "timestamp": m.ts, "user": m.user, "comment": m.comment} if m else info.get(r.parent, {})

    restores.sort(key=lambda r: (r.ts, r.revid), reverse=True)  # newest first, like the pilot's recentchanges list
    seen_m, seen_r, elig = collections.Counter(), collections.Counter(), []
    for r in restores:  # the pilot's exclusions and caps, with the caps counted per calendar month of the undo
        m, mon = undone(r), r.ts[:7]
        if "mw-reverted" in r.tags:
            stats["restores_rereverted"] += 1
            continue
        if seen_m[(mon, m.get("user"))] >= step0_gate.CAP or seen_r[(mon, r.user)] >= step0_gate.CAP:
            stats["restores_capped"] += 1
            continue
        seen_m[(mon, m.get("user"))] += 1
        seen_r[(mon, r.user)] += 1
        tgt = run.target(m.get("comment"), r.title)
        if step0_gate.MERGE.search(m.get("comment") or "") and tgt:
            elig.append({"kind": "case", "src": r.title, "tgt": tgt, "start_rev": m["revid"], "merge_ts": m["timestamp"], "merge_user": m["user"],
                         "bot": run.isbot(m["user"]), "code": step0_gate.code(r.comment), "undo_ts": r.ts, "undo_rev": r.revid,
                         "tgt_pre_rev": from_parent(tgt, r.title, m["timestamp"])})
    elig.sort(key=lambda p: p["undo_rev"])
    cases, remerged, checked = [], 0, 0
    for ch in run.chunks(rnd.sample(elig, len(elig)), 25):  # random order; the first N that are not merged again = a simple random sample of them
        red = run.redirects(sorted({t for p in ch for t in (p["src"], p["tgt"])}))
        for p in ch:
            checked += 1
            if red.get(p["src"]) == p["tgt"] or red.get(p["tgt"]) == p["src"]:
                remerged += 1
            elif len(cases) < N_CASES:
                cases.append(p)
        if len(cases) >= N_CASES:
            break

    ctrls, short = [], {}
    win = [c for c in cases if c["merge_ts"] >= WINDOW]
    n_win = round(N_CTRL * len(win) / len(cases))
    n_bot = round(n_win * sum(c["bot"] for c in win) / len(win)) if win else 0
    for mon, q in sorted(run.quota(collections.Counter(c["merge_ts"][:7] for c in win), n_win - n_bot).items()):
        pool = sorted(tos[mon], key=lambda r: r.revid)
        cand = rnd.sample(pool, min(len(pool), math.ceil(q * 1.25) + 5))
        red = run.redirects([r.title for r in cand])
        keep = [r for r in cand if r.title in red and run.target(r.comment, r.title)][:q]
        short[mon] = q - len(keep)
        for r in keep:
            tgt = run.target(r.comment, r.title)
            ctrls.append({"kind": "control", "stratum": "window", "src": r.title, "tgt": tgt, "start_rev": r.revid, "merge_ts": r.ts, "merge_user": r.user,
                          "bot": False, "tgt_pre_rev": from_parent(tgt, r.title, r.ts)})
    cand = rnd.sample(sorted(botred, key=lambda r: r.revid), min(len(botred), 3 * n_bot))
    red = run.redirects([r.title for r in cand])
    for r in [r for r in cand if r.title in red][:n_bot]:
        ctrls.append({"kind": "control", "stratum": "window-bot", "src": r.title, "tgt": run.target(r.comment, r.title), "start_rev": r.revid, "merge_ts": r.ts,
                      "merge_user": r.user, "bot": True})
    older = collections.Counter(run.era(c["merge_ts"]) for c in cases if c["merge_ts"] < WINDOW)
    want = run.quota(older, N_CTRL - len(ctrls)) if older else {}
    pool, cont = collections.defaultdict(list), {}
    for _ in range(30 if want else 0):  # the pilot's older controls: random current redirects, traced to the redirect revision
        d = run.api(action="query", list="random", rnnamespace=0, rnfilterredir="redirects", rnlimit=500, **cont)
        for ch in run.chunks([x["title"] for x in d["query"]["random"]]):
            for pg in run.api(action="query", prop="revisions", titles="|".join(ch), rvprop="ids|timestamp|user|comment|tags")["query"]["pages"]:
                rv = (pg.get("revisions") or [None])[0]
                tgt = rv and run.MERGEY.search(rv.get("comment") or "") and run.target(rv["comment"], pg["title"])
                if tgt and rv["timestamp"] < WINDOW:
                    pool[run.era(rv["timestamp"])].append({"kind": "control", "stratum": "older", "src": pg["title"], "tgt": tgt, "start_rev": rv["revid"],
                                                           "merge_ts": rv["timestamp"], "merge_user": rv.get("user"), "bot": run.isbot(rv.get("user"))})
        if all(len(pool[k]) >= v for k, v in want.items()):
            break
        cont = {"rncontinue": d["continue"]["rncontinue"]}
    for k, v in sorted(want.items()):
        ctrls += rnd.sample(sorted(pool[k], key=lambda p: p["start_rev"]), min(v, len(pool[k])))
    pairs = [{"pair": "c%04d" % i, **p} for i, p in enumerate(cases)] + [{"pair": "k%04d" % i, **p} for i, p in enumerate(ctrls)]
    run.save("pairs.json", pairs)
    rep = {"dump_lines": stats["lines"], "dump_lines_skipped": stats["skipped"], "restores": len(restores),
           "restores_by_month": dict(sorted(collections.Counter(r.ts[:7] for r in restores).items())),
           "restores_rereverted": stats["restores_rereverted"], "restores_capped": stats["restores_capped"],
           "undone_revision_from_api": len(info), "eligible": len(elig), "eligible_by_month": dict(sorted(collections.Counter(p["undo_ts"][:7] for p in elig).items())),
           "checked_for_remerge": checked, "remerged_excluded": remerged, "cases": len(cases), "window_cases": len(win),
           "case_tgt_pre_from_dump": sum(bool(c["tgt_pre_rev"]) for c in cases),
           "controls": dict(collections.Counter(p["stratum"] for p in ctrls)), "window_shortfall": {k: v for k, v in short.items() if v},
           "frame_tos": sum(map(len, tos.values())), "frame_bot_redirects": len(botred), "older_quota": want,
           "older_pool": {k: len(v) for k, v in pool.items()}, "calls": dict(run.calls)}
    run.save("sample_stats.json", rep)
    print(json.dumps(rep, indent=1))


def empty(e):
    return not (e.get("labels") or e.get("claims") or e.get("sitelinks") or e.get("descriptions") or e.get("aliases"))


def content(revids):
    """{revid: item JSON} for the given revisions, following API continuation when a batch is too large."""
    out, cont = {}, {}
    for _ in range(30):
        d = run.api(action="query", prop="revisions", revids="|".join(map(str, revids)), rvprop="ids|content", rvslots="main", **cont)
        for pg in d["query"].get("pages", []):
            for rv in pg.get("revisions", []):
                try:
                    e = json.loads(rv["slots"]["main"]["content"])
                except (KeyError, ValueError):
                    continue
                if e.get("type") == "item" and "redirect" not in e:
                    out[rv["revid"]] = e
        if "continue" not in d:
            break
        cont = {k: v for k, v in d["continue"].items() if k != "continue"}
    return out


def snapshots():
    """The pilot's snapshots() (with its D3 rule), plus: the target's pre-merge revision comes from the dump when
    sample() found it, content batches follow continuation, and a pair with an emptied record counts as missing."""
    pairs = run.load("pairs.json")
    cur, first, pre = {p["pair"]: p["start_rev"] for p in pairs}, {}, {}
    for _ in range(8):  # walk back over the source's merge-related edits
        todo = sorted({r for k, r in cur.items() if k not in pre})
        if not todo:
            break
        info = {}
        for ch in run.chunks(todo):
            for pg in run.api(action="query", prop="revisions", revids="|".join(map(str, ch)), rvprop="ids|timestamp|comment|tags|user")["query"].get("pages", []):
                info.update({rv["revid"]: rv for rv in pg.get("revisions", [])})
        for k, r in cur.items():
            if k in pre:
                continue
            rv = info.get(r)
            if rv is not None and run.merge_related(rv):
                first[k], cur[k] = rv, rv.get("parentid") or 0
            else:
                pre[k] = r if rv is not None else None
    for p in pairs:
        k = p["pair"]
        p["src_pre_rev"], p["merge_rev"] = pre.get(k), first.get(k, {}).get("revid")
        p["merge_ts"] = first.get(k, {}).get("timestamp", p["merge_ts"])
        if p.get("tgt_pre_rev") or not p["merge_rev"]:
            continue
        revs = run.api(action="query", prop="revisions", titles=p["tgt"], rvstart=p["merge_ts"], rvdir="older", rvlimit=5,
                       rvprop="ids|timestamp|comment|tags")["query"]["pages"][0].get("revisions", [])
        near = lambda rv: (run.ts(p["merge_ts"]) - run.ts(rv["timestamp"])).total_seconds() <= 60
        p["tgt_pre_rev"] = next((rv["revid"] for rv in revs if not (p["src"] in (rv.get("comment") or "") or (run.merge_related(rv) and near(rv)))), None)
    want, ents = sorted({r for p in pairs for r in (p["src_pre_rev"], p.get("tgt_pre_rev")) if r}), {}
    for ch in run.chunks(want, 25):
        ents.update(content(ch))
    singles = [r for r in want if r not in ents]
    for r in singles[:400]:  # a batch can drop revisions; ask again one at a time
        ents.update(content([r]))
    snaps, emptied = {}, 0
    for p in pairs:
        s, t = ents.get(p["src_pre_rev"]), ents.get(p.get("tgt_pre_rev"))
        ok = bool(s and t and s.get("id") == p["src"] and t.get("id") == p["tgt"])
        if ok and (empty(s) or empty(t)):
            ok, emptied = False, emptied + 1
        p["snap_ok"] = ok
        if ok:
            snaps[p["pair"]] = {"src": s, "tgt": t}
    run.save("pairs.json", pairs)
    run.save("snapshots.json", snaps)
    rep = {"pairs": len(pairs), "snap_ok": len(snaps), "missing": len(pairs) - len(snaps), "emptied_records": emptied, "refetched_singly": len(singles),
           "missing_by_kind": dict(collections.Counter(p["kind"] for p in pairs if not p["snap_ok"])), "calls": dict(run.calls)}
    run.save("snapshot_stats.json", rep)
    print(rep)


def llm(pilot=False, dry=False):
    """Guard (c): the pilot's v1 prompt on every pair plus N_REPEAT repeats, one call each at temperature 0 with token
    logprobs. The reply gives the pilot's coarse score (c1); the verdict token's logprob gives the fine score (cf)."""
    snaps = json.load(open(os.path.join(PILOT_OUT if pilot else OUT, "snapshots.json"), encoding="utf-8"))
    if pilot:
        c = json.load(open(os.path.join(PILOT_OUT, "caches.json"), encoding="utf-8"))
        labels, ext = {**c["labels"], **{k: v["label"] for k, v in c["props"].items()}}, {k for k, v in c["props"].items() if v["datatype"] == "external-id"}
    else:
        labels, ext, _ = run.texts()
    ok, out = sorted(snaps), "llm_pilot.jsonl" if pilot else "llm.jsonl"
    jobs = [(k, "v1") for k in ok] + ([] if pilot else [(k, "v1r") for k in sorted(random.Random(SEED).sample(ok, min(N_REPEAT, len(ok))))])
    prompt = lambda k: guards.PROMPTS["v1"].format(A=guards.render(snaps[k]["src"], labels, ext), B=guards.render(snaps[k]["tgt"], labels, ext))
    if dry:
        print("calls", len(jobs), "prompt tokens ~%.2fM" % (sum(len(guards.SYSTEM) + len(prompt(k)) for k, _ in jobs) / 4e6))
        return
    rows = run.jsonl(out)
    done = {(r["pair"], r["variant"]) for r in rows if r["reply"]}
    todo = [j for j in jobs if j not in done]
    llm_client.creds()  # fail before any call if the key is missing
    made_before = len(run.jsonl("llm.jsonl")) + len(run.jsonl("llm_pilot.jsonl"))
    lock, made = threading.Lock(), [made_before]

    def work(job):
        with lock:
            if made[0] >= LLM_CAP:
                return
            made[0] += 1
        reply, lp, meta = llm_client.call(MODEL, guards.SYSTEM, prompt(job[0]), logprobs=True)
        v, p = llm_client.verdict_token(lp)
        with lock:
            f.write(json.dumps({"pair": job[0], "variant": job[1], "reply": reply.strip(), "fine": llm_client.fine_score(lp), "verdict_token": v,
                                "verdict_p": p, "model": MODEL, "meta": meta}, ensure_ascii=False) + "\n")
            f.flush()

    with open(os.path.join(OUT, out), "a", encoding="utf-8") as f, ThreadPoolExecutor(3) as ex:
        list(ex.map(work, todo))
    rows = run.jsonl(out)
    print({"file": out, "rows": len(rows), "calls_total": made[0], "parsed": sum(guards.llm_score(r["reply"])[1] for r in rows),
           "fine_read": sum(r.get("fine") is not None for r in rows), "cap": LLM_CAP})
    if made[0] >= LLM_CAP:
        sys.exit("call cap reached; stop and log a deviation")


def fine_scores(name):
    """{(pair, variant): fine score}; a reply whose verdict token could not be read falls back to its coarse score."""
    return {(r["pair"], r["variant"]): r["fine"] if r.get("fine") is not None else guards.llm_score(r["reply"])[0] for r in run.jsonl(name) if r["reply"]}


def scale_guards():
    run.run_guards()  # (a), (a'), (b) and c1 exactly as in the pilot; c2 stays empty (v2 is dropped)
    out, fine = run.load("guards.json"), fine_scores("llm.jsonl")
    for k, v in out.items():
        v["cf"], v["cf_repeat"] = fine.get((k, "v1")), fine.get((k, "v1r"))
    run.save("guards.json", out)
    rep = [v for v in out.values() if v["cf_repeat"] is not None]
    print({"cf_missing": sum(v["cf"] is None for v in out.values()), "cf_distinct_values": len({v["cf"] for v in out.values()}),
           "cf_repeat_mean_abs_diff": round(sum(abs(v["cf"] - v["cf_repeat"]) for v in rep) / len(rep), 3) if rep else None})


if __name__ == "__main__":
    line = "\t".join(["wikidatawiki", "", "revision", "create", "2025-12-01 00:14:16.0", "/* wbmergeitems-to:0||Q2 */"] + [""] * 3 + ["Ann"] + [""] * 20
                     + ["Q1", "", "", "0", "", "true"] + [""] * 24 + ["7", "6"] + [""] * 15 + ["a,mw-removed-redirect"])
    r = parse(line + "\n")
    assert r == Row(7, 6, "2025-12-01T00:14:16Z", "Ann", "/* wbmergeitems-to:0||Q2 */", "Q1", frozenset({"a", "mw-removed-redirect"}), True), r
    assert parse(line.replace("\t0\t", "\t4\t", 1)) is None and parse("x\ty\n") is None
    assert empty({"id": "Q1", "labels": {}, "claims": {}}) and not empty({"labels": {"en": {"value": "x"}}})
    step, flags = (sys.argv[1:] or ["-"])[0], sys.argv[2:]
    steps = {"sample": sample, "snapshots": snapshots, "caches": run.caches, "liftwing": run.liftwing, "guards": scale_guards, "sheet": run.sheet,
             "labels": run.merge_labels, "llm": lambda: llm(pilot="--pilot" in flags, dry="--dry" in flags), "check": lambda: print("run_scale self-check OK")}
    if step not in steps:
        sys.exit("steps: " + " ".join(steps))
    steps[step]()
