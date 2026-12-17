"""Stream monthly mediawiki_history dump files for wikidatawiki and keep only merge-related rows (scale/PLAN.md section 1).

Nothing but the matching raw TSV lines is stored: out/scale/history/<month>.tsv, with <month>.ok written when a file
is complete. Read-only, generic User-Agent, one connection per process (dumps.wikimedia.org allows two per client).

    python -I -X utf8 scale/extract_history.py 2025-12 2026-01 ...      # full files, resumable per month
    python -I -X utf8 scale/extract_history.py --probe 8 2025-12        # first 8 MB only, prints stats, writes nothing
"""
import bz2, os, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out", "scale", "history")
VERSION = "2026-11"
URL = "https://dumps.wikimedia.org/other/mediawiki_history/%s/wikidatawiki/%s.wikidatawiki.%%s.tsv.bz2" % (VERSION, VERSION)
UA = {"User-Agent": "ere-gaps-research/0.1 (research script)"}
# restores, merge edits on either item, redirect creation, and bots emptying an item before the redirect (pilot D3)
PAT = re.compile(rb"mw-removed-redirect|wbmergeitems|wbcreateredirect|mw-new-redirect|prepare for redirect")
CHUNK = 1 << 20


def matching_lines(blocks):
    """Yield each complete line that matches PAT, from an iterable of decompressed byte blocks."""
    tail = b""
    for block in blocks:
        data = tail + block
        cut = data.rfind(b"\n")
        if cut < 0:
            tail = data
            continue
        tail, data, done = data[cut + 1:], data[:cut + 1], 0
        for m in PAT.finditer(data):
            if m.start() < done:
                continue
            a = data.rfind(b"\n", 0, m.start()) + 1
            done = data.find(b"\n", m.end()) + 1
            yield data[a:done]
    if tail and PAT.search(tail):
        yield tail + b"\n"


def blocks(resp, limit=None, stats=None):
    """Decompress a (possibly multi-stream) bz2 HTTP body incrementally."""
    dec, got = bz2.BZ2Decompressor(), 0
    while True:
        raw = resp.read(CHUNK)
        if not raw:
            return
        got += len(raw)
        while raw:
            try:
                out = dec.decompress(raw)
            except EOFError:
                out = b""
            raw = b""
            if dec.eof:
                raw, dec = dec.unused_data, bz2.BZ2Decompressor()
            if out:
                if stats is not None:
                    stats["plain"] += len(out)
                yield out
        if stats is not None:
            stats["packed"] = got
        if limit and got >= limit:
            return


def run(month, probe=None):
    os.makedirs(OUT, exist_ok=True)
    ok, part = os.path.join(OUT, month + ".ok"), os.path.join(OUT, month + ".tsv.part")
    if not probe and os.path.exists(ok):
        print(month, "already done", flush=True)
        return
    for attempt in range(1, 6):
        stats, n, t0 = {"plain": 0, "packed": 0}, 0, time.time()
        try:
            resp = urllib.request.urlopen(urllib.request.Request(URL % month, headers=UA), timeout=120)
            size = int(resp.headers.get("Content-Length") or 0)
            sink = open(os.devnull if probe else part, "wb")
            first = []
            with sink:
                for line in matching_lines(blocks(resp, probe and probe << 20, stats)):
                    sink.write(line)
                    n += 1
                    if probe and len(first) < 3:
                        first.append(line)
            secs = time.time() - t0
            print(month, {"rows": n, "packed_mb": stats["packed"] >> 20, "plain_mb": stats["plain"] >> 20, "of_mb": size >> 20,
                          "secs": round(secs), "packed_mb_per_s": round((stats["packed"] >> 20) / max(secs, 1), 1)}, flush=True)
            if probe:
                for line in first:
                    print(len(line.split(b"\t")), "fields:", line[:400].decode("utf-8", "replace"))
                return
            if size and stats["packed"] != size:
                raise OSError("short read: %d of %d bytes" % (stats["packed"], size))
            os.replace(part, os.path.join(OUT, month + ".tsv"))
            open(ok, "w").write("%d rows\n" % n)
            return
        except (OSError, EOFError, ValueError) as e:
            print(month, "attempt", attempt, "failed:", str(e)[:200], flush=True)
            time.sleep(60 * attempt)
    sys.exit("%s: gave up after 5 attempts" % month)


if __name__ == "__main__":
    args = sys.argv[1:]
    probe = None
    if args[:1] == ["--probe"]:
        probe, args = int(args[1]), args[2:]
    for m in args:
        run(m, probe)
