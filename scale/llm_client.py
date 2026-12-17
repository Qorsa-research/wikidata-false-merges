"""Chat client for the scale-up guards (scale/PLAN.md section 4). Same endpoint and key as the pilot's client.

Credentials: KG_LLM_ENDPOINT and KG_LLM_API_KEY from the environment, else from the team's git-ignored key file
research/smallprint-gate/api.env in this checkout or in the main checkout of the same repository. Never printed,
never copied.
"""
import json, math, os, subprocess, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))  # checkout root
SEED = 20261207
_creds = []


def creds():
    if _creds:
        return _creds[0]
    url, key = os.environ.get("KG_LLM_ENDPOINT"), os.environ.get("KG_LLM_API_KEY")
    roots = [ROOT]
    try:  # a worktree has no key file of its own: fall back to the main checkout
        common = subprocess.run(["git", "-C", ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
        if common:
            roots.append(os.path.dirname(common))
    except OSError:
        pass
    for r in roots:
        env = os.path.join(r, "research", "smallprint-gate", "api.env")
        if not (url and key) and os.path.exists(env):
            for line in open(env, encoding="utf-8"):
                k, _, v = line.strip().partition("=")
                if k == "KG_LLM_ENDPOINT":
                    url = url or v.strip().strip('"')
                if k == "KG_LLM_API_KEY":
                    key = key or v.strip().strip('"')
    if not (url and key):
        sys.exit("the LLM guard needs KG_LLM_ENDPOINT and KG_LLM_API_KEY")
    _creds.append((url, key))
    return url, key


def call(model, system, user, temperature=0, logprobs=False, max_tokens=100):
    """Returns (reply text, token logprobs or None, meta). Transport retries only."""
    url, key = creds()
    body = {"model": model, "temperature": temperature, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if temperature == 0:
        body["seed"] = SEED
    if logprobs:
        body.update({"logprobs": True, "top_logprobs": 5})
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "api-key": key})
    t = time.time()
    for attempt in range(20):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                d = json.loads(r.read())
            u, ch = d.get("usage") or {}, d["choices"][0]
            lp = (ch.get("logprobs") or {}).get("content")
            return ch["message"]["content"] or "", lp, {"secs": round(time.time() - t, 1), "prompt_tokens": u.get("prompt_tokens"),
                                                         "out_tokens": u.get("completion_tokens"), "retries": attempt}
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(int(e.headers.get("retry-after") or 0) or 30)
                continue
            return "", None, {"error": "HTTP %d" % e.code, "body": e.read()[:300].decode("utf-8", "replace")}
        except (TimeoutError, OSError):
            time.sleep(30)
    return "", None, {"error": "transport retries exhausted"}


def verdict_token(lp):
    """(verdict, probability) from the token logprobs of a v1 reply: the first token of the verdict value and that
    token's own log-probability. The smoke test showed the endpoint sometimes returns top_logprobs shifted by one
    position, while the chosen token's own logprob stayed consistent, so the alternatives are not used."""
    seen = ""
    for tok in lp or []:
        t = tok.get("token", "")
        v = t.strip().strip('"').lower()[:3]
        if '"verdict"' in seen.replace(" ", "") and v in ("sam", "dif", "can") and isinstance(tok.get("logprob"), (int, float)):
            return {"sam": "same", "dif": "different", "can": "cannot tell"}[v], math.exp(tok["logprob"])
        seen += t
    return None, None


def fine_score(lp):
    """0-100, higher = more likely a false merge: 100*p if the verdict is 'different', 100*(1-p) if 'same', 50 if
    'cannot tell'; p is the probability of the verdict's first token. None if the token can't be read."""
    v, p = verdict_token(lp)
    if v is None:
        return None
    return 50.0 if v == "cannot tell" else round(100 * (p if v == "different" else 1 - p), 4)


if __name__ == "__main__":
    head = [{"token": '{"'}, {"token": "ver"}, {"token": "dict"}, {"token": '":'}, {"token": ' "', "logprob": -0.0}]
    assert fine_score(head + [{"token": "same", "logprob": math.log(0.8)}]) == 20.0
    assert fine_score(head + [{"token": "different", "logprob": math.log(0.9)}]) == 90.0
    assert fine_score(head + [{"token": "cannot", "logprob": -0.1}]) == 50.0
    assert fine_score([{"token": "same", "logprob": -0.1}]) is None and fine_score(None) is None
    print("llm_client self-check OK")
