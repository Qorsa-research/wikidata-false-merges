# ERI-G05 scale-up: results (7 Dec 2026)

Plan: `PLAN.md` (frozen 7 Dec 2026, commit `3f366b7`). Deviations: `progress.md`. Raw outputs: `out/scale/` (git-ignored); the full score is `out/scale/score.json`.

**Decision: PROMISE.** All three bars hold on silver (Opus 5.5) labels. Under the plan, the next step is the frozen 100-pair human check (`../human_audit/PLAN.md`), and that is the owner's call.

## The set

- 1,000 undone merges (cases) and 1,000 merges that stood (controls), sampled from 12 months of Wikidata history.
- 1,962 pairs had usable snapshots (974 cases, 988 controls); 38 were missing (1.9%, limit 10%).
- Every pair was labelled twice by blind Opus 5.5 raters. They agreed on 1,799 of 1,962; kappa 0.877 (limit 0.6). The 163 disagreements were adjudicated by a third blind pass.
- Exposure (a rater saw a Wikidata link while checking a source): 0.7% of labels (limit 10%).

## Labels

| | same | different | partial conflation | cannot tell |
|---|---|---|---|---|
| Undone merges (974) | 377 | 456 | 125 | 16 |
| Merges that stood (988) | 928 | 34 | 16 | 10 |

Of the 958 undone merges with a decided label, 60.6% were real false merges (different or partial; 95% CI 57.5-63.7) and 47.6% were strictly different (CI 44.5-50.8). The pilot had 63.3% and 36.7%.

50 of the 988 merges that stood (5.1%) were labelled different or partial. They are either wrong merges nobody undid or label errors; this run cannot tell which.

## The three bars

| Bar | Result | Holds |
|---|---|---|
| 1. Lower end of the 95% CI of the strict share is at least 30% | 44.5% | yes |
| 2. No LLM arm reaches 80% recall at 5% flags or fewer | best is 65.2% (fine score) | yes |
| 3. Strict share differs by at most 15 points between quarters | 4.7 points (44.6% to 49.3%) | yes |

## Guards (581 false merges, 928 correct merges that stood)

| Guard | Recall | Share of correct merges flagged |
|---|---|---|
| (a) property constraints | 37.3% | 15.4% |
| (a') different-from / instance-of rules | 26.5% | 3.4% |
| (b) Wikimedia revert-risk, at 5% flags | 10.8% | 5.0% |
| (c) DeepSeek verdict | 22.9% | 2.6% |
| (c-fine) DeepSeek fine score, at 5% flags | 65.2% (CI 61.3-69.0) | 5.0% |
| (c-fine) at 10% flags | 78.7% | 9.9% |
| (c-fine) at 15% flags | 85.0% | 15.0% |

No rule arm hit the bar either. The DeepSeek verdict agreed with itself on 83% of the 100 repeated pairs; the fine score moved by 1.2 points on average between repeats. Three of 2,062 DeepSeek replies could not be parsed. The contamination check is clean: verdict recall is 19.4% on merges after the model's cutoff (31 pairs) and 21.6% before (162 pairs).

## What this does and does not show

- The labels are silver. No human has checked any of the 1,962 pairs, so every number above rests on Opus 5.5 agreeing with itself.
- Bar 2 holds by about 15 points at 5% flags, but the fine score reaches 79% recall at 10% flags. The headroom is real at a strict flag budget and thin at a loose one.
- The fine score reads the verdict token's own log-probability (a change the smoke test forced, logged in `progress.md`).

## Addendum, 8 Dec 2026: third blind pass with Fable 5.2

Added after the verdict at the owner's request; not part of the frozen plan. 57 blind Fable 5.2 raters relabelled all 1,962 pairs with the same guide and the same batches as Opus pass A. Script: `fable_compare.py`; labels: `labels/annotator_F.csv`; full output: `out/scale/score_fable.json`. The frozen scoring above is unchanged.

**Agreement with the Opus silver labels**

| Comparison | Same label (4 classes) | Kappa (same / false / cannot tell) |
|---|---|---|
| Fable vs final silver | 92.0% | 0.868 |
| Fable vs Opus pass A | 91.5% | 0.862 |
| Fable vs Opus pass B | 91.3% | 0.852 |
| Opus pass A vs pass B (for reference) | 91.7% | 0.877 |

Fable agrees with Opus about as well as Opus agrees with itself. On the 1,799 pairs where both Opus passes agreed, Fable gave the same label on 1,718 (95.5%). On the 163 adjudicated pairs it matched the adjudicated label on 88 (54%).

**Where they differ.** Undone merges, silver label in rows, Fable label in columns:

| Silver \ Fable | same | different | partial | cannot tell |
|---|---|---|---|---|
| same (377) | 354 | 10 | 8 | 5 |
| different (456) | 19 | 425 | 7 | 5 |
| partial conflation (125) | 23 | 31 | 70 | 1 |
| cannot tell (16) | 8 | 3 | 0 | 5 |

"Same" and "different" are stable (94% and 93% kept). "Partial conflation" is not: Fable kept 70 of 125 (56%) and moved the rest to "different" or "same". Among the 988 merges that stood, Fable labelled 36 different or partial (3.6%), against 50 (5.1%) in the silver.

**The three bars on Fable labels: all hold (PROMISE).**

| Bar | Opus silver | Fable |
|---|---|---|
| 1. Lower end of the 95% CI of the strict share at least 30% | 44.5% (share 47.6%) | 45.8% (share 49.0%) |
| 2. No LLM arm at 80% recall with 5% flags or fewer | best 65.2% | best 67.3% |
| 3. Strict share moves at most 15 points between quarters | 4.7 points | 1.3 points |

False-merge share including partials: 57.8% (CI 54.7-60.9) on Fable labels, 60.6% on silver. The DeepSeek fine score reaches 80.0% recall at 10.0% flags on Fable labels (78.7% on silver), so the headroom at a 10% budget is gone on these labels.

**What this adds and what it does not.** A second model family member, blind to the first, reproduces the result, so the verdict does not hinge on one labelling run. It is still not a human check: Fable and Opus are related models and may share the same mistakes. The "partial conflation" class is the unstable one and the human check should oversample it.


## Addendum 2, 8 Dec 2026: a second LLM guard (grok-4-1-fast-non-reasoning)

Plan: `PLAN_GROK.md` (frozen in `PLAN_GROK.sha256`). Code: `run_grok.py`. The owner deferred the human check on 8 Dec and approved this run. Same prompt, pairs, repeats and seed as the DeepSeek guard.

**Decision: bar 2 holds for two models.** Grok does not reach 80% recall at 5% flags or fewer, on either label set. The scale-up verdict stays PROMISE.

**Run.** 2,062 calls (cap 2,600). 2,059 replies, all parsed, all with a readable verdict-token probability. The endpoint's content filter blocked 3 pairs (c0007, c0570, c0725); they were not retried and count as not flagged. Repeat agreement on 100 pairs: 0.99. Grok and DeepSeek gave the same verdict on 87.2% of 1,959 pairs.

**Recall on false merges at each flag budget (Opus silver: 581 false merges, 928 correct merges).**

| Arm | 1% | 2% | 5% | 10% | 15% | 20% |
|---|---|---|---|---|---|---|
| DeepSeek fine (cf) | 44.8% | 52.3% | 65.2% | 78.7% | 85.0% | 88.3% |
| Grok coarse (g1) | 23.8% @ 0.8% | same | same | same | 79.0% @ 13.7% | 81.2% @ 16.3% |
| Grok fine (gf) | none | none | none | none | none | 81.1% @ 16.5% |

Where a cell gives "x @ y", y is the flag rate actually reached, because the score has too few distinct values to hit the budget. On Fable labels (554 false, 934 correct): g1 24.5% at 0.4% flags, 80.3% at 14.2%; gf 83.0% at 16.9%; DeepSeek cf 67.3% at 4.9%.

**Why Grok's fine score gives nothing below 16.5% flags.** Its verdict-token probability is saturated: of 1,959 first-pass replies, 777 have a fine score of exactly 100 and 1,168 a score of 1 or less; only 14 fall in between. More than 5% of correct merges sit at the top value, so no threshold separates them. In practice Grok is a yes/no classifier: it calls about 16% of correct merges "different" and catches about 81% of false merges. Its stated confidence adds one usable point (confidence 100: 23.8% recall at 0.8% flags).

**Combining the two models does not help.** Flagging a pair when either fine score is over its own 5% threshold gives 65.2% recall at 5.0% flags on silver, the same as DeepSeek alone, because Grok's fine arm flags nothing at that budget.

**What this adds and what it does not.** The failure to reach 80% at 5% is not a DeepSeek quirk: a second model of the same tier lands at about the same verdict-level operating point (roughly 80% recall for 14-16% flags) and is worse at low flag budgets. It does not show that a reasoning-tier model fails; that run is still open. All labels remain silver: no human has checked any pair.
