# ERI-G05 scale-up: 1,000 undone and 1,000 stood Wikidata merges on Opus silver

**Status:** approved by the owner on 4 Dec 2026 ("Approve and run"). **Frozen on 7 Dec 2026** after sampling, snapshots, caches and the smoke test (`PLAN.sha256`), before any label or scored guard call. Later changes go in `progress.md` as deviations.

**Owner rulings this plan rests on** (4 Dec, in chat):
- "we're sticking on AI labels for now, and if the results show promise we'll gold it".
- "Yes, use them": three bars define "shows promise" (decision note `Decision: ERI-G05 — narrowed (2026-12-04, silver first)`).
- "run it": go-ahead for the scale-up.
- "Approve and run": this plan, its downloads, its model spend, and bar 3 read on quarters.

Pilot: `../PLAN.md`, `../RESULTS.md`. Everything the pilot fixed stays as it was unless this plan says otherwise.

## 0. What this run decides
The claim is the narrowed one: a resource of real undone Wikidata merges with pre-merge snapshots and an error type (`research/synthesis/novelty/ERI-G05-pilot.md`). This run does not test a method claim. It answers one question: **do the silver results clear the three bars, so that human labels are worth paying for?**

## 1. Source of older history
The API lists only the last 30 days (checked 4 Dec: `list=allrevisions` has no tag filter). Older history comes from the `mediawiki_history` dump.
- **Files:** version `2026-11`, wiki `wikidatawiki`, the 12 monthly files `2025-12` to `2026-11`, from `dumps.wikimedia.org/other/mediawiki_history/2026-11/wikidatawiki/`. 10.0 GB compressed in total (0.6–1.0 GB each), CC0.
- **Handling:** each file is streamed through a filter and not stored. Only the matching rows are kept, in git-ignored `out/`. This machine has 22 GB free, so the full 2019–2025 history (about 110 GB) is out of reach here.
- **Schema checked 4 Dec** (wikitech "MediaWiki history dumps"): `revision_tags`, `event_comment`, `revision_parent_id`, `revision_is_identity_reverted`, `page_is_redirect`, `event_user_is_bot_by` are present.
- **Rows kept**, all revision-create events in namespace 0:
  - restores: `revision_tags` contains `mw-removed-redirect`;
  - merge edits: `event_comment` contains `wbmergeitems-to` or `wbcreateredirect`.

## 2. Sample
**Cases: 1,000 undone merges, simple random sample** (seed 20261207).
- Eligible: restores that were not themselves reverted and that undid a merge edit.
- Cap: 5 per merging user and 5 per restorer **per calendar month**. The pilot capped over its whole window, which was one month, so this is the same rule.
- Excluded by rule, as in the pilot: pairs that are merged again at sampling time.
- If fewer than 1,000 are eligible, take all.

**Controls: 1,000 merges that stood,** split by merge-date bin the way the cases split.
- Inside the 12 months: a seeded draw from the dump's merge edits whose item is still a redirect at sampling time. This replaces the pilot's five 500-edit slices with the whole frame. The bot share matches the cases.
- Older: random current redirects traced to the revision that created them, matched on merge-year bin, as in the pilot.

**Snapshots:** the pilot's method, including the D3 rule for items a bot emptied before the redirect. Three additions, all mechanical: the target's pre-merge revision is the parent of its `wbmergeitems-from` edit when the dump holds that edit (the pilot did this for window controls only); content batches follow API continuation; and a pair where either record is empty (no labels, descriptions, aliases, statements or sitelinks) counts as a missing snapshot, which is how the pilot treated its 4 hand-emptied items. Pairs without a snapshot are dropped and counted.

**User names** are used for the caps and kept only in git-ignored `out/`, as in the pilot.

## 3. Labels: Opus 5.5 silver
- Two blind passes, A and B, over every pair, in batches of 35 (about 58 batches a pass). Pass B uses another order and swaps the two records. A third pass adjudicates disagreements.
- Labels and error types are the pilot's: same / different / partial conflation / cannot tell; class / homonym.
- **Stricter protocol than the pilot, to close the blinding leak:** no Wikipedia, no Wikidata, no web search. Authority links only, at most 2 fetches per pair, and an `exposure` flag when a fetched page shows a Wikidata ID. The guide is the Fable audit's `../fable_audit/RATER.md` with the paths changed.
- Raters run as background Opus subagents, up to 10 at a time.

## 4. Guards
| Arm | Definition | Change from the pilot |
|---|---|---|
| (a) P2302 | Single-value and single-best-value violations on the union of both items | none |
| (a′) P1889 / P31 | A "different from" link between the two, or incompatible P31 classes | none |
| (b) revert risk | Lift Wing `revertrisk-wikidata` on the source's first merge-related revision | none |
| (c) DeepSeek-V4-Flash, v1 | The pilot's prompt and score, on all pairs, plus 100 repeats | v2 dropped; 100 repeats instead of 50 |
| (c-fine) DeepSeek-V4-Flash, fine score | The same v1 call as (c), made with token log-probabilities. With p the probability of the verdict's first token: score = 100·p for "different", 100·(1 − p) for "same", 50 for "cannot tell". A reply whose verdict token can't be read keeps its (c) score. Settled by the smoke test (10 calls, 4 Dec): the endpoint returns log-probabilities, but its list of alternative tokens came back shifted by one position in 3 of 10 replies, so only the chosen token's own log-probability is used | new, for bar 2 |

- **Metric:** recall on silver false merges (cases labelled different or partial conflation) against the flag rate on stood "same" controls, with Wilson 95% CIs. Reported as full curves, and at the pilot's ≤ 5% rule.
- **Early read on the pilot pairs:** arm (c-fine) also runs on the pilot's 346 pairs with snapshots, against the pilot's labels. This is the devil's advocate's cheap test. It is reported and decides nothing.
- Thresholds for (b), (c) and (c-fine) are tuned on the controls they are scored on, so those numbers are optimistic.

## 5. Decision table (first row that applies; `scale/score_scale.py` applies it)
| Row | Condition | Triggers |
|---|---|---|
| INVALID | κ between passes A and B < 0.6, or more than 10% of pairs without snapshots, or `exposure` flagged on more than 10% of pairs | Stop. Report to the owner |
| KILL-GOLD | Share of cases labelled different or partial conflation below 30%, or its 95% CI upper bound below 38% | Close ERI-G05 (undone ≠ false). Decision note `kill` |
| NO HEADROOM (bar 2 fails) | (c) v1 or (c-fine) reaches ≥ 80% recall at ≤ 5% flags | The set is easy for a cheap LLM. No human labels. At most a Wikidata Workshop note. Decision note, reason ceiling |
| SILVER ONLY (bar 1 or 3 fails) | Bar 1 or bar 3 below fails | Write the dataset up on silver for the Wikidata Workshop. No human labels. The decision note names the failed bar |
| PROMISE | All three bars hold | Run the frozen 100-pair human check (`../human_audit/PLAN.md`, 7–9 h), then the owner decides on full human labels and the venue |
| Flag (any row) | (c) v1 recall differs by more than 15 points between merges made before 2025-01-01 and on or after 2026-11-01 | Report contamination |

**The three bars, as scored:**
1. **Strict share.** The lower end of the Wilson 95% CI of the share of cases labelled "different" is ≥ 30%. Pilot: 36.7%, CI 29.4–44.8.
2. **Still hard.** Neither LLM arm reaches 80% recall at ≤ 5% flags.
3. **Stable over time.** The strict share, by **quarter** of the undo date (4 bins of about 250 cases), has max − min ≤ 15 points.

**Change to bar 3, approved by the owner with "Approve and run".** The owner approved "between months". With about 83 cases a month, sampling noise alone gives a spread of about 17 points across 12 months, so the bar would fail by chance more often than not [inference: binomial, p = 0.37, expected range of 12 draws about 3.3 standard errors]. Read on quarters, noise gives about 6 points, so a 15-point spread is a real change.

## 6. Run order and budget
1. **Before the freeze, read-only, no labels and no guard calls:** write the extractor and the scale runner; restore the pilot's raw outputs; stream the 12 dump files; sample; fetch snapshots and caches.
2. **Smoke:** 10 DeepSeek calls, not scored, to settle the (c-fine) score. If a smoke test changes the design, come back to the owner.
3. **Freeze:** hash this plan, the guide and the code into `scale/PLAN.sha256` and commit, before any label or guard call.
4. **Guards and labels,** in parallel. Then scoring and the four-part report.

| Item | Amount | Time |
|---|---|---|
| Dump files, streamed | 12 files, 10.0 GB transferred, under 1 GB kept | 2–3 h |
| Pilot raw outputs | `research-raw-2026-12-04.zip`, 17 MB, the team's GitHub release | minutes |
| Wikidata API, read-only | up to 3,000 calls at 1 per 7 s, generic User-Agent with no contact | up to 6 h |
| Lift Wing | about 2,000 calls | 1–4 h |
| DeepSeek-V4-Flash | about 2,450 calls: 2,000 v1, 100 repeats, 346 on the pilot pairs. The fine score needs no extra calls. Cap 2,600 | under 1 h |
| Opus 5.5 subagents | about 116 label batches and about 6 adjudication batches | 4–5 h |
| Wall-clock | | about 2 days |

Credentials are read at run time from the team's git-ignored key file or the environment, and written nowhere.

**Fallback.** If the dump stream has not finished 8 hours after it starts, cut to the months already filtered. If that leaves under 400 eligible cases, stop and write up the pilot instead.

## 7. Weaknesses to state
- Silver labels from one model family. Every recall number is agreement with Opus.
- Twelve months, not the multi-year window the devil's advocate asked for.
- Without Wikipedia, raters may say "cannot tell" more often than in the pilot.
- One non-reasoning LLM as the guard. A frontier model is not tested, because the ERE brief allows only DeepSeek-V4-Flash.
- Most undos come within a day of the merge, so the set covers quickly caught errors.
