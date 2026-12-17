"""ERI-G05 pilot runner (PLAN.md §2-§4): sampling, pre-merge snapshots, caches, Lift Wing, DeepSeek, guards, sheets.

Wikidata and Lift Wing calls are read-only with a generic User-Agent: Wikidata at one call per 7 s, Lift Wing at one per second. Wikidata responses are cached
under out/cache/ (git-ignored), so a rerun makes no new calls. Steps, in order:
  sample  snapshots  caches  llm --smoke  [freeze]  sheet  [Opus raters A, B]  labels  [Opus ADJ]  labels  liftwing  llm  guards
Run from research/ere-gaps/eri: python -I -X utf8 scripts/run.py <step> [--smoke] [--dry]
"""
import collections, csv, datetime, hashlib, json, os, random, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.dirname(os.path.dirname(os.path.dirname(ROOT)))  # workspace root
OUT, LABELS = os.path.join(ROOT, "out"), os.path.join(ROOT, "labels")
sys.path[:0] = [HERE, os.path.join(RES, "research", "adj-pdf-killtest", "scripts")]  # -I drops the script dir
import guards, step0_gate

SEED, N_CASES, N_CTRL, N_REPEAT, LLM_CAP = 20261206, 150, 200, 50, 900
WINDOW, BOTS, MODEL = "2026-11-04", ("DeltaBot", "PLbot"), "DeepSeek-V4-Flash"
PACE = 7  # seconds per Wikidata call: the "unidentified" client limit is 10 per minute (no contact in our User-Agent)
UA = {"User-Agent": "ere-gaps-research/0.1 (research script)"}
API = "https://www.wikidata.org/w/api.php"
LW = "https://api.wikimedia.org/service/lw/inference/v1/models/revertrisk-wikidata:predict"
MERGEY = re.compile(r"wbmergeitems|wbcreateredirect|wbeditentity-override")  # override = bots clearing the item before the redirect (deviation D3)
calls = collections.Counter()


def load(n):
    return json.load(open(os.path.join(OUT, n), encoding="utf-8"))


def save(n, x):
    json.dump(x, open(os.path.join(OUT, n), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def jsonl(n):
    p = os.path.join(OUT, n)
    return [json.loads(l) for l in open(p, encoding="utf-8")] if os.path.exists(p) else []


def chunks(xs, n=50):
    xs = list(xs)
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def api(**params):
    url = API + "?" + urllib.parse.urlencode(sorted({"format": "json", "formatversion": 2, **params}.items()))
    f = os.path.join(OUT, "cache", hashlib.sha1(url.encode()).hexdigest() + ".json")
    if os.path.exists(f):
        return json.load(open(f, encoding="utf-8"))
    for wait in (0, 30, 60, 120, 240, 480):  # back off on 429/503 (Wikimedia: respect Retry-After, else back off)
        time.sleep(PACE + wait)
        calls["wikidata"] += 1
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120))
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            calls["backoff"] += 1
    else:
        raise RuntimeError("Wikidata API still rate-limited after backoff")
    if "error" in d:
        raise RuntimeError(d["error"])
    os.makedirs(os.path.dirname(f), exist_ok=True)
    json.dump(d, open(f, "w", encoding="utf-8"))
    return d


def target(comment, src):
    """Merge target named in an auto-summary: the last QID in /* ... */ that is not the source."""
    m = re.search(r"/\*(.*?)\*/", comment or "")
    qs = [q for q in re.findall(r"Q\d+", m.group(1) if m else "") if q != src]
    return qs[-1] if qs else None


def isbot(u):
    return "bot" in (u or "").lower()


def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def redirects(titles):
    """{title: current redirect target} for the titles that are redirects now."""
    out = {}
    for ch in chunks(titles):
        out.update({r["from"]: r["to"] for r in api(action="query", titles="|".join(ch), redirects=1)["query"].get("redirects", [])})
    return out


def era(t):
    return "2026-early" if t >= "2026" else "2023-25" if t >= "2023" else "2020-22" if t >= "2020" else "<=2019"


def quota(counts, n):
    """Largest-remainder split of n over counts."""
    tot = sum(counts.values())
    raw = {k: n * v / tot for k, v in counts.items()}
    q = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: q[k] - raw[k])[:n - sum(q.values())]:
        q[k] += 1
    return q


def sample():
    rnd = random.Random(SEED)
    rc = load("restores_20261203.json")["query"]["recentchanges"]
    merges = load("merge_revs_20261203.json")
    seen_m, seen_r, elig = collections.Counter(), collections.Counter(), []
    for r in rc:  # same order, exclusions and caps as step0_gate (222 kept)
        m = merges.get(str(r.get("old_revid")), {})
        if "mw-reverted" in r.get("tags", []) or seen_m[m.get("user")] >= step0_gate.CAP or seen_r[r.get("user")] >= step0_gate.CAP:
            continue
        seen_m[m.get("user")] += 1
        seen_r[r.get("user")] += 1
        tgt = target(m.get("comment"), r["title"])
        if step0_gate.MERGE.search(m.get("comment") or "") and tgt:
            elig.append({"kind": "case", "src": r["title"], "tgt": tgt, "start_rev": m["revid"], "merge_ts": m["timestamp"],
                         "merge_user": m["user"], "bot": isbot(m["user"]), "code": step0_gate.code(r.get("comment"))})
    red = redirects(sorted({t for p in elig for t in (p["src"], p["tgt"])}))
    remerged = [p for p in elig if red.get(p["src"]) == p["tgt"] or red.get(p["tgt"]) == p["src"]]
    elig = sorted((p for p in elig if p not in remerged), key=lambda p: p["start_rev"])
    cases = rnd.sample(elig, min(N_CASES, len(elig)))
    win = [c for c in cases if c["merge_ts"] >= WINDOW]
    n_win = round(N_CTRL * len(win) / len(cases))
    n_bot = round(n_win * sum(c["bot"] for c in win) / len(win)) if win else 0
    frame = load("gadget_merges_20261203.json")
    froms = {(r["title"], target(r["comment"], r["title"])): r for r in frame if "wbmergeitems-from" in (r.get("comment") or "")}
    tos = sorted((r for r in frame if "wbmergeitems-to" in (r.get("comment") or "") and "redirect" in r and not isbot(r["user"])),
                 key=lambda r: r["revid"])
    ctrls = []
    for r in rnd.sample(tos, n_win - n_bot):
        tgt = target(r["comment"], r["title"])
        f = froms.get((tgt, r["title"]))
        ctrls.append({"kind": "control", "stratum": "window", "src": r["title"], "tgt": tgt, "start_rev": r["revid"], "merge_ts": r["timestamp"],
                      "merge_user": r["user"], "bot": False, "tgt_pre_rev": f["old_revid"] if f else None})
    bots, cont = [], {}
    for _ in range(10):  # ponytail: at most 5,000 bot contributions scanned
        d = api(action="query", list="usercontribs", ucuser="|".join(BOTS), ucstart="2026-11-18T12:00:00Z", ucend="2026-11-05T00:00:00Z",
                ucnamespace=0, uclimit=500, ucprop="ids|title|timestamp|comment", **cont)
        bots += [x for x in d["query"]["usercontribs"] if "wbcreateredirect" in (x.get("comment") or "") and target(x["comment"], x["title"])]
        if "continue" not in d:
            break
        cont = {"uccontinue": d["continue"]["uccontinue"]}
    cand = rnd.sample(sorted(bots, key=lambda x: x["revid"]), min(len(bots), 3 * n_bot))
    red = redirects([x["title"] for x in cand])
    for x in [x for x in cand if x["title"] in red][:n_bot]:
        ctrls.append({"kind": "control", "stratum": "window-bot", "src": x["title"], "tgt": target(x["comment"], x["title"]), "start_rev": x["revid"],
                      "merge_ts": x["timestamp"], "merge_user": x["user"], "bot": True})
    want = quota(collections.Counter(era(c["merge_ts"]) for c in cases if c["merge_ts"] < WINDOW), N_CTRL - len(ctrls))
    pool, cont = collections.defaultdict(list), {}
    for _ in range(30):  # ponytail: at most 30 random batches of 500 redirects
        d = api(action="query", list="random", rnnamespace=0, rnfilterredir="redirects", rnlimit=500, **cont)
        for ch in chunks([x["title"] for x in d["query"]["random"]]):
            for pg in api(action="query", prop="revisions", titles="|".join(ch), rvprop="ids|timestamp|user|comment|tags")["query"]["pages"]:
                rv = (pg.get("revisions") or [None])[0]
                tgt = rv and MERGEY.search(rv.get("comment") or "") and target(rv["comment"], pg["title"])
                if tgt and rv["timestamp"] < WINDOW:
                    pool[era(rv["timestamp"])].append({"kind": "control", "stratum": "older", "src": pg["title"], "tgt": tgt, "start_rev": rv["revid"],
                                                       "merge_ts": rv["timestamp"], "merge_user": rv.get("user"), "bot": isbot(rv.get("user"))})
        if all(len(pool[k]) >= v for k, v in want.items()):
            break
        cont = {"rncontinue": d["continue"]["rncontinue"]}
    for k, v in sorted(want.items()):
        ctrls += rnd.sample(sorted(pool[k], key=lambda p: p["start_rev"]), min(v, len(pool[k])))
    pairs = [{"pair": "c%03d" % i, **p} for i, p in enumerate(cases)] + [{"pair": "k%03d" % i, **p} for i, p in enumerate(ctrls)]
    save("pairs.json", pairs)
    print({"eligible": len(elig) + len(remerged), "remerged_excluded": len(remerged), "cases": len(cases), "window_cases": len(win),
           "controls": collections.Counter(p["stratum"] for p in ctrls), "older_quota": want, "older_pool": {k: len(v) for k, v in pool.items()},
           "bot_candidates": len(bots), "calls": dict(calls)})


def merge_related(rv):
    return bool(MERGEY.search(rv.get("comment") or "")) or "gadget-merge" in rv.get("tags", [])


def snapshots():
    pairs = load("pairs.json")
    cur, first, pre = {p["pair"]: p["start_rev"] for p in pairs}, {}, {}
    for _ in range(8):  # walk back over the source's merge-related edits
        todo = sorted({r for k, r in cur.items() if k not in pre})
        if not todo:
            break
        info = {}
        for ch in chunks(todo):
            for pg in api(action="query", prop="revisions", revids="|".join(map(str, ch)), rvprop="ids|timestamp|comment|tags|user")["query"].get("pages", []):
                info.update({rv["revid"]: rv for rv in pg.get("revisions", [])})
        for k, r in cur.items():
            if k in pre:
                continue
            rv = info.get(r)
            if rv is not None and merge_related(rv):
                first[k], cur[k] = rv, rv.get("parentid") or 0
            else:
                pre[k] = r if rv is not None else None
    for p in pairs:
        k = p["pair"]
        p["src_pre_rev"], p["merge_rev"] = pre.get(k), first.get(k, {}).get("revid")
        p["merge_ts"] = first.get(k, {}).get("timestamp", p["merge_ts"])
        if p.get("tgt_pre_rev") or not p["merge_rev"]:
            continue
        revs = api(action="query", prop="revisions", titles=p["tgt"], rvstart=p["merge_ts"], rvdir="older", rvlimit=5,
                   rvprop="ids|timestamp|comment|tags")["query"]["pages"][0].get("revisions", [])
        near = lambda rv: (ts(p["merge_ts"]) - ts(rv["timestamp"])).total_seconds() <= 60
        p["tgt_pre_rev"] = next((rv["revid"] for rv in revs if not (p["src"] in (rv.get("comment") or "") or (merge_related(rv) and near(rv)))), None)
    ents = {}
    for ch in chunks(sorted({r for p in pairs for r in (p["src_pre_rev"], p.get("tgt_pre_rev")) if r})):
        for pg in api(action="query", prop="revisions", revids="|".join(map(str, ch)), rvprop="ids|content", rvslots="main")["query"].get("pages", []):
            for rv in pg.get("revisions", []):
                try:
                    e = json.loads(rv["slots"]["main"]["content"])
                except (KeyError, ValueError):
                    continue
                if e.get("type") == "item" and "redirect" not in e:
                    ents[rv["revid"]] = e
    snaps = {}
    for p in pairs:
        s, t = ents.get(p["src_pre_rev"]), ents.get(p.get("tgt_pre_rev"))
        p["snap_ok"] = bool(s and t and s.get("id") == p["src"] and t.get("id") == p["tgt"])
        if p["snap_ok"]:
            snaps[p["pair"]] = {"src": s, "tgt": t}
    save("pairs.json", pairs)
    save("snapshots.json", snaps)
    print({"pairs": len(pairs), "snap_ok": sum(p["snap_ok"] for p in pairs), "missing": [p["pair"] for p in pairs if not p["snap_ok"]], "calls": dict(calls)})


def entities(ids, **kw):
    out = {}
    for ch in chunks(sorted(ids, key=lambda q: int(q[1:]))):
        for k, e in api(action="wbgetentities", ids="|".join(ch), **kw).get("entities", {}).items():
            out[(e.get("redirects") or {}).get("from", k)] = e
    return out


def caches():
    snaps = load("snapshots.json")
    es = [e for s in snaps.values() for e in s.values()]
    props = {}
    for k, e in entities({p for e in es for p in guards.claims(e)}, props="claims|labels|datatype", languages="en").items():
        props[k] = {"label": guards._lab(e.get("labels")) or k, "datatype": e.get("datatype"),
                    "cons": sorted(guards.values(e, "P2302")), "fmt": sorted(guards.values(e, "P1630"))[:1]}
    up, frontier = {}, {q for e in es for q in guards.values(e, "P31")}
    for _ in range(3):  # P279 parents for depths 0-2, enough for ancestors(depth=3)
        got = entities(frontier - set(up), props="claims")
        up.update({k: sorted(guards.values(e, "P279")) for k, e in got.items()})
        frontier = {p for k in got for p in up[k]} - set(up)
    qids = set()
    for e in es:
        for ss in guards.claims(e).values():
            for s in ss:
                v = guards.val(s["mainsnak"])
                if isinstance(v, str) and re.fullmatch(r"Q\d+", v):
                    qids.add(v)
                elif isinstance(v, tuple) and v[0] == "qty" and "/Q" in v[2]:
                    qids.add(v[2].rsplit("/", 1)[-1])
    labels = {k: guards._lab(e.get("labels")) or guards.LABEL_MISSING for k, e in entities(qids, props="labels", languages="en", languagefallback=1).items()}
    save("caches.json", {"props": props, "up": up, "labels": labels})
    print({"properties": len(props), "classes": len(up), "labels": len(labels), "calls": dict(calls)})


def texts():
    c = load("caches.json")
    labels = {**c["labels"], **{k: v["label"] for k, v in c["props"].items()}}
    ext = {k for k, v in c["props"].items() if v["datatype"] == "external-id"}
    return labels, ext, c


def llm(smoke=False, dry=False):
    import grok
    grok.MODEL = MODEL
    snaps, (labels, ext, _) = load("snapshots.json"), texts()
    ok = sorted(snaps)
    jobs = [(k, "v1") for k in ok] + [(k, "v2") for k in ok] + [(k, "v1r") for k in sorted(random.Random(SEED).sample(ok, min(N_REPEAT, len(ok))))]
    out = "llm.jsonl"
    if smoke:
        jobs, out = [(k, "v1") for k in random.Random(SEED + 2).sample(ok, 10)], os.path.join("smoke", "llm_smoke.jsonl")
    prompt = lambda k, v: guards.PROMPTS[v[:2]].format(A=guards.render(snaps[k]["src"], labels, ext), B=guards.render(snaps[k]["tgt"], labels, ext))
    if dry:
        print("calls", len(jobs), "prompt tokens ~%.2fM" % (sum(len(guards.SYSTEM) + len(prompt(k, v)) for k, v in jobs) / 4e6))
        return
    rows = jsonl(out)
    todo = [j for j in jobs if j not in {(r["pair"], r["variant"]) for r in rows if r["reply"]}]
    grok.creds()  # fail before any call if the key is missing
    cap, lock, made = LLM_CAP if not smoke else 12, threading.Lock(), [len(rows)]

    def work(job):
        with lock:
            if made[0] >= cap:
                return
            made[0] += 1
        reply, meta = grok.call(guards.SYSTEM, prompt(*job), max_tokens=100)
        with lock:
            f.write(json.dumps({"pair": job[0], "variant": job[1], "reply": reply.strip(), "model": MODEL, "meta": meta}, ensure_ascii=False) + "\n")
            f.flush()

    with open(os.path.join(OUT, out), "a", encoding="utf-8") as f, ThreadPoolExecutor(3) as ex:
        list(ex.map(work, todo))
    rows = jsonl(out)
    print({"rows": len(rows), "calls_total": made[0], "parsed": sum(guards.llm_score(r["reply"])[1] for r in rows), "cap": cap})
    if smoke:
        for r in rows[:10]:
            print(r["pair"], r["reply"][:120], r["meta"])
    if made[0] >= cap and not smoke:
        sys.exit("call cap reached; stop and log a deviation")


def liftwing():
    pairs = [p for p in load("pairs.json") if p.get("snap_ok")]
    cur = {p["pair"]: p["merge_rev"] for p in pairs}
    done = {r["pair"] for r in jsonl("liftwing.jsonl") if "score" in r and r["rev"] == cur.get(r["pair"])}
    with open(os.path.join(OUT, "liftwing.jsonl"), "a", encoding="utf-8") as f:
        for p in pairs:
            if p["pair"] in done:
                continue
            req = urllib.request.Request(LW, data=json.dumps({"rev_id": p["merge_rev"]}).encode(), headers={**UA, "Content-Type": "application/json"})
            for wait in (1, 30, 60, 120):  # back off on 429/503; reruns retry only the pairs without a score
                time.sleep(wait)
                try:
                    d = json.load(urllib.request.urlopen(req, timeout=60))
                    rec = {"pair": p["pair"], "rev": p["merge_rev"], "score": d["output"]["probabilities"]["true"], "model_version": d.get("model_version")}
                    break
                except urllib.error.HTTPError as e:
                    rec = {"pair": p["pair"], "rev": p["merge_rev"], "error": "HTTP %d %s" % (e.code, e.read()[:150].decode("utf-8", "replace"))}
                    if e.code not in (429, 503):
                        break
                except (KeyError, ValueError, OSError) as e:
                    rec = {"pair": p["pair"], "rev": p["merge_rev"], "error": str(e)[:200]}
                    break
            f.write(json.dumps(rec) + "\n")
            f.flush()
    rows = jsonl("liftwing.jsonl")
    print({"rows": len(rows), "scored": sum("score" in r for r in rows)})


def run_guards():
    snaps, (_, _, c) = load("snapshots.json"), texts()
    cons, up = {k: set(v["cons"]) for k, v in c["props"].items()}, {k: set(v) for k, v in c["up"].items()}
    rev = {p["pair"]: p.get("merge_rev") for p in load("pairs.json")}
    lw = {r["pair"]: r["score"] for r in jsonl("liftwing.jsonl") if "score" in r and r["rev"] == rev.get(r["pair"])}
    llm_ = {(r["pair"], r["variant"]): guards.llm_score(r["reply"])[0] for r in jsonl("llm.jsonl") if r["reply"]}
    out = {}
    for k, s in snaps.items():
        a, why_a = guards.guard_a(s["src"], s["tgt"], cons)
        a2, why_a2 = guards.guard_a2(s["src"], s["tgt"], up)
        out[k] = {"a": a, "a_prop": why_a, "a2": a2, "a2_why": why_a2, "b": lw.get(k), "c1": llm_.get((k, "v1")), "c2": llm_.get((k, "v2")),
                  "c1_repeat": llm_.get((k, "v1r"))}
    save("guards.json", out)
    rep = [v for v in out.values() if v["c1_repeat"] is not None]
    print({"pairs": len(out), "a_flags": sum(v["a"] for v in out.values()), "a2_flags": sum(v["a2"] for v in out.values()),
           "b_missing": sum(v["b"] is None for v in out.values()), "c1_missing": sum(v["c1"] is None for v in out.values()),
           "repeat_agreement": round(sum(v["c1"] == v["c1_repeat"] for v in rep) / len(rep), 3) if rep else None})


BATCH, OPUS = 35, os.path.join(LABELS, "opus")
VALID = {"same", "different", "partial conflation", "cannot tell"}


def sheet():
    """Blind batches for the two Opus rater passes (owner 2026-12-03): both passes see every pair, in different
    orders and with the two records swapped between passes. The key (sheet_id -> pair) stays in git-ignored out/."""
    rnd = random.Random(SEED + 1)
    pairs, snaps, (labels, ext, c) = load("pairs.json"), load("snapshots.json"), texts()
    ok = [p for p in pairs if p.get("snap_ok")]
    rnd.shuffle(ok)

    def links(e):
        out = []
        for prop in sorted(ext & set(guards.claims(e)), key=lambda q: int(q[1:])):
            fmt = c["props"][prop]["fmt"]
            for v in guards.values(e, prop):
                out.append("%s: %s" % (labels.get(prop, prop), fmt[0].replace("$1", urllib.parse.quote(str(v), safe="")) if fmt else v))
        return "\n".join(out)

    key, rows = {}, []
    for i, p in enumerate(ok, 1):
        sid = "S%03d" % i
        key[sid] = p["pair"]
        a, b = snaps[p["pair"]]["src"], snaps[p["pair"]]["tgt"]
        if rnd.random() < 0.5:
            a, b = b, a
        rows.append({"sheet_id": sid, "record_1": guards.render(a, labels, ext), "record_2": guards.render(b, labels, ext),
                     "links_1": links(a), "links_2": links(b)})
    flipped = [{"sheet_id": r["sheet_id"], "record_1": r["record_2"], "record_2": r["record_1"], "links_1": r["links_2"], "links_2": r["links_1"]} for r in rows]
    random.Random(SEED + 3).shuffle(flipped)
    os.makedirs(os.path.join(OPUS, "batches"), exist_ok=True)
    os.makedirs(os.path.join(OPUS, "out"), exist_ok=True)
    for tag, rs in (("A", rows), ("B", flipped)):
        for n, ch in enumerate(chunks(rs, BATCH), 1):
            with open(os.path.join(OPUS, "batches", "%s%02d.jsonl" % (tag, n)), "w", encoding="utf-8") as f:
                f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in ch)
    save("blind_key.json", key)
    print({"pairs": len(rows), "batches_per_pass": len(chunks(rows, BATCH))})


def batch_name(prefix, n):
    return re.fullmatch(prefix + r"\d+\.jsonl", n) is not None  # "A" must not match "ADJ01.jsonl"


def read_opus(prefix):
    out = {}
    for n in sorted(os.listdir(os.path.join(OPUS, "out"))):
        if batch_name(prefix, n):
            for l in open(os.path.join(OPUS, "out", n), encoding="utf-8"):
                if l.strip():
                    r = json.loads(l)
                    if str(r.get("label", "")).strip().lower() in VALID:
                        out[r["sheet_id"]] = {**r, "label": r["label"].strip().lower()}
    return out


def merge_labels():
    """Opus outputs -> labels/annotator_A.csv, annotator_B.csv; disagreements -> ADJ batches; ADJ outputs -> adjudicated.csv."""
    cols = ["sheet_id", "label", "error_type", "notes"]
    A, B, adj = read_opus("A"), read_opus("B"), read_opus("ADJ")
    for name, d in (("annotator_A.csv", A), ("annotator_B.csv", B), ("adjudicated.csv", adj)):
        with open(os.path.join(LABELS, name), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(d[k] for k in sorted(d))
    rows = {json.loads(l)["sheet_id"]: json.loads(l) for n in sorted(os.listdir(os.path.join(OPUS, "batches"))) if batch_name("A", n)
            for l in open(os.path.join(OPUS, "batches", n), encoding="utf-8")}
    rnd, dis = random.Random(SEED + 4), sorted(k for k in set(A) & set(B) if A[k]["label"] != B[k]["label"])
    if os.path.exists(os.path.join(LABELS, "adj_set.json")):  # the ADJ set is fixed at its first write
        dis = json.load(open(os.path.join(LABELS, "adj_set.json")))
    else:
        json.dump(dis, open(os.path.join(LABELS, "adj_set.json"), "w"))
    adj_rows = []
    for k in dis:
        r1, r2 = (A[k], B[k]) if rnd.random() < 0.5 else (B[k], A[k])
        adj_rows.append({**rows[k], "rater_1": {x: r1.get(x) for x in cols[1:]}, "rater_2": {x: r2.get(x) for x in cols[1:]}})
    for n, ch in enumerate(chunks(adj_rows, BATCH), 1):
        with open(os.path.join(OPUS, "batches", "ADJ%02d.jsonl" % n), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in ch)
    print({"A": len(A), "B": len(B), "both": len(set(A) & set(B)), "disagreements": len(dis), "adjudicated": len(set(adj) & set(dis)),
           "missing_A": len(rows) - len(A), "missing_B": len(rows) - len(B)})


if __name__ == "__main__":
    assert target("/* wbcreateredirect:0||Q1953682|Q11168 */", "Q1953682") == "Q11168"
    assert target("/* wbmergeitems-to:0||Q123 */ dup", "Q9") == "Q123" and target("restored", "Q1") is None
    assert quota({"x": 3, "y": 1}, 5) == {"x": 4, "y": 1} and era("2021-05-01T00:00:00Z") == "2020-22"
    assert batch_name("A", "A01.jsonl") and not batch_name("A", "ADJ01.jsonl") and batch_name("ADJ", "ADJ01.jsonl")
    step, flags = (sys.argv[1:] or ["-"])[0], sys.argv[2:]
    steps = {"sample": sample, "snapshots": snapshots, "caches": caches, "liftwing": liftwing, "guards": run_guards, "sheet": sheet, "labels": merge_labels,
             "llm": lambda: llm(smoke="--smoke" in flags, dry="--dry" in flags)}
    if step not in steps:
        sys.exit("steps: " + " ".join(steps))
    steps[step]()
