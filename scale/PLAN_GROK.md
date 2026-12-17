# ERI-G05 scale-up, addendum: a second LLM guard (grok-4-1-fast-non-reasoning)

Written 8 Dec 2026, after the scale-up verdict (PROMISE) and the Fable relabel. Owner approved the model and about
2,100 calls today ("Grok fast now, stronger later"). The main plan (`PLAN.md`) is unchanged.

## Why
Bar 2 ("no LLM guard reaches 80% recall at 5% flags or fewer") rests on one model, DeepSeek-V4-Flash. This run
repeats guard (c) with a second model on the same pairs. Grok fast is the same speed tier as DeepSeek, so it tests
whether the result is specific to DeepSeek. It does not test a reasoning-tier model; that is a later run.

## What runs
- Model: `grok-4-1-fast-non-reasoning` on the team endpoint, temperature 0, same seed, same system text and v1
  prompt as the DeepSeek guard (`scripts/guards.py`), token logprobs requested.
- Pairs: every pair with a snapshot (1,962) plus the same 100 repeat pairs (same random seed). Cap: 2,600 calls.
- Smoke test first: 3 calls. If the reply has no readable verdict-token logprob, the fine arm is not built and only
  the coarse arm is scored; this is logged as a deviation, not fixed with a new prompt.
- Arms: `g1` = coarse score from the reply (as c1), `gf` = fine score from the verdict token's logprob (as cf),
  falling back to the coarse score where the token cannot be read.

## Scoring (same rules as `score_scale.py`)
Recall on false merges (different or partial) at the 5% flag threshold set on stood "same" controls, with the
Wilson 95% CI, plus the curve at 1, 2, 5, 10, 15, 20% flags. Scored on the Opus silver labels (decides) and on the
Fable labels (reported).

## Decision (silver labels decide)
| Result | Meaning |
|---|---|
| `g1` or `gf` reaches recall >= 0.80 at flag rate <= 0.05 | NO HEADROOM: bar 2 fails; the scale-up verdict changes |
| neither does, and unparsed replies <= 5% | Bar 2 holds for two models; verdict stays PROMISE |
| unparsed replies > 5%, or the cap is hit | INVALID for this arm; say so, change nothing |

Also reported, no bar: agreement between the two models' verdicts, repeat stability, and recall of the union
"either model flags" at its own flag rate.

## Weaknesses to state
Same tier as DeepSeek; one prompt; silver labels only (no human check, owner ruling of 8 Dec 2026).
