# Reader's guide to the code

The code that built and scored MisMerge is short and dense, and most of it is frozen (see the last
section). This guide tells you where each step of the pipeline lives and what the short names mean. For the
data itself, read `README.md`. For the method, read the paper.

Run every script as `python -I -X utf8 <path>` (Python 3.14, standard library only). The frozen scripts find
their own folders from their file path, so the current folder does not matter for them. The `build*.py` and
`score20.py` scripts in `scale/human_check/` use paths like `out/scale/...`, so run those from the top.

The study's internal id is ERI-G05; the docstrings use it. Its folder in the private working repository is
`research/ere-gaps/eri`. Several scripts still say "run from research/ere-gaps/eri". In this repository
that means: run from the top. `scripts/` holds the code of the study's first run (a pilot of 150 reverted
and 200 non-reverted merges). The full run in `scale/` imports it.

## 1. The pipeline in order

`out/scale/` is abbreviated `O/`, `scale/labels/` is `L/`. "Network" means a web request. "Model" means a call
to an LLM. Only rows 11, 14 and (in the study) 6, 8 and 16 use a model.

| # | Stage | Script and function | Reads | Writes | Needs |
|---|---|---|---|---|---|
| 1 | Read Wikidata's edit history, keep merge-related rows | `scale/extract_history.py`, `run` (:67) | monthly dump file at dumps.wikimedia.org | `O/history/<month>.tsv`, `<month>.ok` | network |
| 2 | Draw the sample: reverted merges (`case`) and non-reverted merges (`control`) | `scale/run_scale.py sample`, `sample` (:57) | `O/history/*.tsv`; Wikidata API | `O/pairs.json`, `O/sample_stats.json` | network |
| 3 | Rebuild both items as before the merge | `run_scale.py snapshots`, `snapshots` (:195) | `O/pairs.json`; Wikidata API | `O/snapshots.json`, `O/snapshot_stats.json`; adds fields to `O/pairs.json` | network |
| 4 | Cache property labels, constraints, class parents, item labels | `run_scale.py caches` = `scripts/run.py`, `caches` (:237) | `O/snapshots.json`; Wikidata API | `O/caches.json` | network |
| 5 | Make the blind sheets for the LLM rater | `run_scale.py sheet` = `run.py`, `sheet` (:360) | `O/pairs.json`, `snapshots.json`, `caches.json` | `L/opus/batches/A*.jsonl`, `B*.jsonl`, `O/blind_key.json` | offline |
| 6 | Rater passes A and B (Claude Opus 5.5, guide `L/RATER.md`) | no script here | the batches | `L/opus/out/A*.jsonl`, `B*.jsonl` | model |
| 7 | Read both passes, list the disagreements | `run_scale.py labels` = `run.py`, `merge_labels` (:413) | `L/opus/out/` | `L/annotator_A.csv`, `annotator_B.csv`, `adj_set.json`, `L/opus/batches/ADJ*.jsonl` | offline |
| 8 | Adjudication pass on the disagreements | no script here | the `ADJ` batches | `L/opus/out/ADJ*.jsonl` | model |
| 9 | Read the adjudication | `merge_labels` again | as row 7 | `L/adjudicated.csv` | offline |
| 10 | Revert-risk score of the merge edit (detector b) | `run_scale.py liftwing` = `run.py`, `liftwing` (:309) | `O/pairs.json` | `O/liftwing.jsonl` | network (Wikimedia Lift Wing) |
| 11 | DeepSeek matcher (detectors c1, cf) | `run_scale.py llm`, `llm` (:249), `llm_client.call` | `O/snapshots.json`, `caches.json` | `O/llm.jsonl` | model, network, key |
| 12 | All detector scores in one file | `run_scale.py guards`, `scale_guards` (:297) | `O/snapshots.json`, `caches.json`, `pairs.json`, `liftwing.jsonl`, `llm.jsonl` | `O/guards.json` | offline |
| 13 | Score the detectors, apply the plan's decision table | `scale/score_scale.py`, `main` (:109) | `O/pairs.json`, `guards.json`, `blind_key.json`; `L/annotator_A.csv`, `annotator_B.csv`, `adjudicated.csv`; `L/opus/out/*.jsonl` | `O/score.json` | offline |
| 14 | Grok matcher (detectors g1, gf) | `scale/run_grok.py smoke` or `run`, `go` (:26) | `O/snapshots.json`, `caches.json` | `O/llm_grok.jsonl` (held back, not in this repository) | model, network, key |
| 15 | Score the Grok detectors | `run_grok.py score`, `do_score` (:63) | row 13 inputs, `L/annotator_F.csv`, `O/llm.jsonl`, `llm_grok.jsonl` | `O/score_grok.json` | offline, but needs the held-back `llm_grok.jsonl` |
| 16 | Second-model relabel (Claude Fable 5.2), then rescore | the relabel: no script here. `scale/fable_compare.py` reads its output | `L/fable/out/F*.jsonl` and row 13 inputs | `L/annotator_F.csv`, `O/score_fable.json` | model (relabel only) |
| 17 | Human check: draw 200 pairs, score the annotator's labels | `scale/human_check/build*.py`, `score20.py`, `score_all.py` | see section 3 | sheets, keys, `SCORES.md` | offline |
| 18 | Build the release files | `tools/build_release.py` | the study's working folder | `data/pairs.jsonl`, `out/scale/pairs.json`, `snapshots.json.gz`, copies | offline |
| 19 | Recompute the paper's Tables 2 and 4 from the records | `tools/paper_tables.py` | `data/pairs.jsonl`; `scale/scores/score.json`, `score_grok.json` (to compare) | nothing; prints the tables | offline |

Row 4, 5, 7, 9, 10 call functions of `scripts/run.py` through `run_scale.py`. The order of steps is the one
in the docstring of `scale/run_scale.py`. The plan, the rater guide and the code were hashed and committed
after step 4 and before any label or detector call (`scale/PLAN.md:79`).

Each frozen script has a check that needs no network: `scripts/guards.py` (no argument), `scripts/score.py --demo`,
`scale/score_scale.py --demo`, `scale/llm_client.py` (no argument), `scale/run_scale.py check`. Each prints
`... self-check OK`.

## 2. Map of the frozen files

### `scale/extract_history.py` (110 lines): step 1
| Where | What |
|---|---|
| `extract_history.py:13-15` | `VERSION` of the dump (2026-11), its URL, the User-Agent sent |
| `extract_history.py:17` | `PAT`: the words that mark a merge-related line (`mw-removed-redirect`, `wbmergeitems`, `wbcreateredirect`, `mw-new-redirect`, `prepare for redirect`) |
| `extract_history.py:21` | `matching_lines`: from decompressed blocks, yields each whole line that matches `PAT` |
| `extract_history.py:41` | `blocks`: reads the web reply in 1 MiB chunks and decompresses the bz2 stream piece by piece |
| `extract_history.py:67` | `run`: one month. Skips it if `<month>.ok` exists. Up to 5 tries. Writes `.tsv.part`, renames it to `.tsv`, then writes `.ok` |
| `extract_history.py:104` | Command line: months to fetch, or `--probe <MB> <month>` to test on the first MB and write nothing |

### `scale/run_scale.py` (320 lines): steps 2, 3, 11, 12
| Where | What |
|---|---|
| `run_scale.py:13-24` | Folders. `PILOT_OUT` (:17) keeps the pilot's `out/`. Then `run.OUT` is moved to `out/scale/` (:18), so every `run.` function reads and writes there. Also sets seed, the sizes (:22: 1000 cases, 1000 controls, 100 repeats, 2600 calls at most), `WINDOW` (:23, 2025-12-01), `MODEL` |
| `run_scale.py:26-27` | Column numbers of the dump's 78 fields; `Row`, one revision-create event |
| `run_scale.py:30`, `:34` | `iso` turns a dump time into `2025-12-01T00:14:16Z`. `parse` turns a dump line into a `Row` (or `None`) |
| `run_scale.py:43` | `dump_rows`: reads `O/history/*.tsv`, refuses a month without its `.ok` file |
| `run_scale.py:57` | `sample`. One pass over the dump (:60-69), the revision each revert undid (:80-89), reverted merges with the monthly cap of 5 (:91-107), random order and removal of re-merged pairs, first 1000 kept (:108-119), controls inside the window (:121-139), controls from before it (:140-156), pairs and statistics saved (:157-169) |
| `run_scale.py:71` | `from_parent`, inside `sample`: the target's revision just before a merge, from the dump |
| `run_scale.py:172`, `:176` | `empty`: item with no labels, claims, links, descriptions or aliases. `content`: item JSON for revision ids, follows API continuation |
| `run_scale.py:195` | `snapshots`. Walks back over the source's merge-related edits, at most 8 rounds (:200-215). Sets `src_pre_rev`, `merge_rev`, `tgt_pre_rev` (:216-225). Fetches the items (:226-231). Sets `snap_ok` (:232-241) |
| `run_scale.py:249` | `llm`: prompt v1 for every pair plus v1 again on 100 random pairs (:259), 3 threads (:283), stops at the call cap (:288). Flags: `--dry` counts calls, `--pilot` uses the pilot's files |
| `run_scale.py:292` | `fine_scores`: the token-likelihood score per reply, or the verbalised one if the verdict token could not be read |
| `run_scale.py:297` | `scale_guards`: calls `run.run_guards`, then adds `cf` and `cf_repeat` to `guards.json` |
| `run_scale.py:308-320` | Command line. The self-check (:309-314) runs before every step. `steps` (:316) maps a name to a function |

### `scripts/run.py` (450 lines): the pilot runner. `run_scale.py` reuses the rows marked *reused*
| Where | What |
|---|---|
| `run.py:18-25` | Pilot sizes and seed, `PACE` (7 s between Wikidata calls), the API and Lift Wing URLs, `MERGEY` (the words of a merge-related edit summary) |
| `run.py:28`, `:32`, `:36`, `:41` | *reused.* `load`, `save`, `jsonl` read and write files in `run.OUT`; `chunks` cuts a list into batches of 50 |
| `run.py:46` | *reused.* `api`: one Wikidata call. Replies are cached under `out/scale/cache/` by a hash of the URL. Waits `PACE` seconds, backs off on HTTP 429 and 503 |
| `run.py:70`, `:77`, `:81` | *reused.* `target`: the merge target named in an edit summary. `isbot`: the user name contains "bot". `ts`: parse a time |
| `run.py:85`, `:93`, `:97` | *reused.* `redirects`: which titles are redirects now. `era`: merge date to period (`2026-early`, `2023-25`, `2020-22`, `<=2019`). `quota`: split a number over groups in proportion |
| `run.py:107`, `:179`, `:270` | Pilot only: `sample`, `snapshots`, `llm`. `llm` imports `grok`, a module that is not in this repository |
| `run.py:175` | *reused.* `merge_related`: an edit summary with `MERGEY`, or the tag `gadget-merge` |
| `run.py:229`, `:237`, `:263` | `entities`: batch Wikidata lookup. *reused:* `caches`, `texts` (labels, set of external-id properties, the cache) |
| `run.py:309` | *reused.* `liftwing`: one revert-risk call per pair; reruns only try pairs that have no score |
| `run.py:337` | *reused.* `run_guards`: runs detectors a and a2, joins b and c1, c2, c1_repeat, writes `guards.json` |
| `run.py:356-357` | `BATCH` (35 pairs per rater batch) and `VALID` (the four labels) |
| `run.py:360`, `:397`, `:401`, `:413` | *reused.* `sheet`, `batch_name`, `read_opus`, `merge_labels` (steps 5, 7, 9). `batch_name` keeps `A` apart from `ADJ` |
| `run.py:440-450` | Command line. Asserts (:441-444), then the step table (:446) |

### `scripts/guards.py` (214 lines): pure functions, no file access
| Where | What |
|---|---|
| `guards.py:9-10` | The two constraint types of detector a (single value, single best value); text for a missing label |
| `guards.py:13`, `:17`, `:24`, `:43` | `claims`, `stmts` (drops deprecated statements; with `best`, keeps preferred rank), `val` (a main snak as a hashable value), `values` |
| `guards.py:47`, `:53` | `_time_key`, `compatible`: two dates agree if equal at the coarser precision |
| `guards.py:63` | `guard_a`: detector a. Returns `(1, property)` if the two items hold conflicting values on a property that allows one value |
| `guards.py:77`, `:85` | `ancestors`; `guard_a2`: detector a2. Returns `(1, "P1889")` for a "different from" link, `(1, "P31")` for classes that cannot overlap |
| `guards.py:99`, `:107`, `:126` | `_lab`, `show`, `render`: the text of one item with no QIDs, as the LLM and the rater read it |
| `guards.py:153-160` | `SYSTEM` and `PROMPTS`: prompt `v1`; prompt `v2` has the records swapped and asks if they should be combined |
| `guards.py:163` | `llm_score`: the reply to a 0-100 score. `confidence` if "different", `100 - confidence` if "same", 50 otherwise. Returns `(score, parsed)` |
| `guards.py:179`, `:213` | `_demo` (the self-check) and the command line |

### `scale/llm_client.py` (99 lines): the model client, used in steps 11 and 14
| Where | What |
|---|---|
| `llm_client.py:10-11` | `ROOT` (four folders above `scale/`; the code calls it the checkout root) and `SEED` 20261207 |
| `llm_client.py:15` | `creds`: `KG_LLM_ENDPOINT` and `KG_LLM_API_KEY` from the environment, else from a key file `research/smallprint-gate/api.env`. Stops with a message if either is missing. Never prints the key |
| `llm_client.py:41` | `call`: one chat request at temperature 0 with the seed, optional token log-probabilities. Retries up to 20 times on HTTP 429, 500, 502, 503, 504 and on network errors. Returns reply, log-probabilities, meta |
| `llm_client.py:70` | `verdict_token`: finds the first token of the verdict word in the reply and its probability |
| `llm_client.py:84` | `fine_score`: 100 x p for "different", 100 x (1 - p) for "same", 50 for "cannot tell", `None` if unreadable |

### `scripts/step0_gate.py` (71 lines)
| Where | What |
|---|---|
| `step0_gate.py:13` | `CAP` = 5: the most reverts kept per merging user and per reverting user (`run_scale.py` counts them per month, :98) |
| `step0_gate.py:14-20` | `OTHER`, `FALSE`, `MERGE`: word patterns for a revert's edit summary and a merge's summary |
| `step0_gate.py:27` | `code`: classes an edit summary as `other`, `false`, `none` or `reason` (the `code` field of `pairs.jsonl`) |
| `step0_gate.py:36` | `main`: the pilot's gate on saved restore lists that are not in this repository. `run_scale.py` uses only `CAP`, `MERGE`, `code` |

### `scripts/score.py` (148 lines): pilot scorer; `score_scale.py` imports its tools
| Where | What |
|---|---|
| `score.py:10-12` | `GOLD` folds a label to `same`, `false` or `ct`; `ARMS`; `RATE` 0.05 (the false-positive budget); `POST`, `PRE` (contamination check dates) |
| `score.py:15`, `:23` | `wilson` (95% interval), `kappa` (Cohen's kappa) |
| `score.py:32` | `threshold`: the lowest score at which at most `rate` of the correct merges are flagged; infinity if none |
| `score.py:41` | `arm`: recall and flag rate of one detector. a and a2 flag at 0.5, the others at `threshold` |
| `score.py:52`, `:88` | `decide`, `main`: the pilot's table and command line (needs the pilot's `out/`) |

### `scale/score_scale.py` (174 lines): step 13
| Where | What |
|---|---|
| `score_scale.py:14`, `:17-20` | `import score`; detectors scored; the six flag budgets, 1% to 20%; the four quarters by revert month |
| `score_scale.py:23`, `:27` | `quarter`; `curve`: recall at each flag budget |
| `score_scale.py:40` | `decide`: shares, strict share (label `different` only), per-quarter spread, the three bars (:69-71), then the decision name (:73-84) |
| `score_scale.py:87`, `:94` | `read_raw`: labels of one CSV; `exposure`: share of pairs where a rater set the exposure flag |
| `score_scale.py:109` | `main`: builds one row per pair (pair, detector scores, label, gold), calls `decide`, writes `O/score.json` (:130) |

### `scale/run_grok.py` (114 lines): steps 14 and 15
| Where | What |
|---|---|
| `run_grok.py:10-14` | Imports `run_scale` and `score_scale`; `MODEL`, `CAP` 2600, output name |
| `run_grok.py:17` | `jobs`: same prompt, pairs, repeats and seed as `run_scale.llm` |
| `run_grok.py:26` | `go`: calls the model, skips replies already saved (:29). `smoke` makes 3 calls (:30) |
| `run_grok.py:56` | `verdict`: the verdict word of a reply |
| `run_grok.py:63` | `do_score`: sets g1 and gf (:70-71, in memory only), compares verdicts with DeepSeek's (:80-83), scores against the reference labels and the Fable labels (:84-98), writes `O/score_grok.json` (:102) |
| `run_grok.py:113` | Command line: `smoke`, `run` or `score` |

Grok's replies (`O/llm_grok.jsonl`) are held back from this repository. Do not run `score` here: it finds no
reply and writes an `INVALID` result over `O/score_grok.json`. The result of the study's run is kept as
`scale/scores/score_grok.json`, and the two Grok scores of each pair are in `data/pairs.jsonl`.

## 3. Files outside the freeze (purpose, inputs, outputs)

- **`scale/fable_compare.py`** (step 16). Compares the Fable relabel with the reference labels and rescores the
  detectors on the Fable labels. Reads `out/scale/pairs.json`, `guards.json`, `blind_key.json`;
  `scale/labels/annotator_A.csv`, `annotator_B.csv`, `adjudicated.csv`; `scale/labels/fable/out/F*.jsonl`.
  Writes `scale/labels/annotator_F.csv` and `out/scale/score_fable.json`. Prints the agreement figures and a
  decision line. Needs no network.
- **`scale/human_check/build20.py`, `build80.py`, `build20b.py`** draw the pairs the annotator labelled
  (R01-R20, R021-R100, R101-R120 and R121-R200) with a fixed seed. They read `out/scale/pairs.json`,
  `blind_key.json`, the label files and `scale/labels/opus/batches/A*.jsonl`. Each writes a blank sheet
  (`R20.csv` and so on) and an answer key in `out/scale/`; the committed copies of the keys are in
  `scale/human_check/keys/`. Do not run them here: they would overwrite the sheets.
- **`scale/human_check/score20.py`** scores one filled sheet against its key and prints agreement with the
  reference labels, raw and weighted to the benchmark's mix. Takes a sheet and a key as arguments, for example
  `scale/human_check/R20_labelled.csv scale/human_check/keys/human20_key.json`.
- **`scale/human_check/score_all.py`** scores all the filled sheets (`*_labelled.csv`, `R20b_relabelled.csv`)
  with `keys/` and prints the text of `scale/human_check/SCORES.md`. Its docstring gives the command that
  reproduces that file byte for byte.
- **`tools/build_release.py`** (step 18). Builds this repository's data from the study's working folder:
  copies code, labels and detector outputs, replaces each editor's name by a code in `out/scale/pairs.json`,
  packs `snapshots.json.gz`, writes `data/pairs.jsonl`, and exits with status 1 if a name is still present
  in a data file. Arguments: the study folder and, optionally, the name-to-code map. It does not copy `scale/fable_compare.py`,
  `scale/human_check/SCORES.md` or the `.py` files of `scale/human_check/`, because this repository keeps its
  own version of them. It reads Grok's replies in the study folder for the two Grok scores and does not copy
  them. It cannot run without the private study folder.
- **`tools/paper_tables.py`** (step 19). Prints the paper's Tables 2 and 4 from `data/pairs.jsonl` alone, with
  the statistics of `scripts/score.py`, and exits with status 1 if a figure differs from the stored score
  files. Writes no file. Needs no network.

## 4. The study's words and the paper's terms

| In the code | In the paper | Where it shows |
|---|---|---|
| `case` (`kind`) | reverted merge | pair ids `c0000`...; `run_scale.py:105` |
| `control` (`kind`) | non-reverted merge | pair ids `k0000`...; `run_scale.py:133` |
| `restore`, `undo` (`undo_rev`, `undo_ts`) | revert (the edit tagged `mw-removed-redirect`) | `run_scale.py:62`, `:106` |
| `undone` / `stood` | reverted / non-reverted, in the human-check strata (`keys/population.json`) | `undone / different` |
| `src`, `tgt` | source item, target item | every pair |
| `start_rev` | the edit the search for the merge starts from (for a `case`, the edit the revert undid) | `run_scale.py:105`, `:199` |
| `merge_rev`, `src_pre_rev`, `tgt_pre_rev` | first merge-related edit; the two pre-merge snapshots | `run_scale.py:216-225` |
| `snap_ok` | the pair has both snapshots | `run_scale.py:238` |
| `guard`, `arm` | detector | `guards.py`, `score.py:41` |
| `a` | detector (a), property constraints | `guards.py:63` |
| `a2` | detector (a'), "different from" link or incompatible classes | `guards.py:85` |
| `b` | detector (b), revert-risk score | `run.py:309` |
| `c1` | detector (c), DeepSeek, verbalised confidence | `run.py:347`, `guards.py:163` |
| `cf` | detector (c), DeepSeek, token-likelihood score | `llm_client.py:84` |
| `g1`, `gf` | the same two scores for Grok | `run_grok.py:70-71` |
| `c2`, `v2` | second prompt wording; used in the pilot, dropped at scale | `run_scale.py:298` |
| `silver` | reference label: the adjudicated label where the passes differ, else the label both gave | `score_scale.py:117-121` |
| `label` | the reference label in one of four words: same, different, partial conflation, cannot tell | |
| `gold` | the label folded to `same`, `false` (different or partial conflation) or `ct` (cannot tell) | `score.py:10` |
| `annotator_A.csv`, `annotator_B.csv` | LLM rater, pass A and pass B (not the human annotator) | `run.py:417` |
| `annotator_F.csv` | the Fable relabel (second-model relabel) | `fable_compare.py` |
| `ADJ`, `adjudicated.csv` | adjudication run on the passes' disagreements | `run.py:413-435` |
| `exposure` | the outcome-exposure flag a rater sets | `score_scale.py:94` |
| `sheet_id` (`S001`...) | the id the rater saw; `blind_key.json` maps it to the pair id | `run.py:378`, `:393` |
| `R01`...`R200` | row ids of the human check | `scale/human_check/` |
| `stratum` `window`, `window-bot`, `older` | how a non-reverted merge was drawn: inside the window; a bot's redirect edit inside it; a random current redirect from before it | `run_scale.py:133`, `:138`, `:150` |
| `code` | class of the revert's edit summary | `step0_gate.py:27` |
| strict share | share of reverted merges labelled `different` alone | `score_scale.py:44` |
| bars 1, 2, 3 | the plan's three conditions (strict share, no LLM detector at 80% recall for 5% flags, quarter spread) | `score_scale.py:69-71` |
| `PROMISE`, `NO HEADROOM`, `SILVER ONLY`, `KILL-GOLD`, `INVALID` | the decision names of the plan's table | `score_scale.py:73-84` |

## 5. Short names you will trip on

- **Passes and prompts.** `A`, `B`: rater passes (B sees the items swapped, in another order; `run.py:385-392`).
  `F`: Fable. `v1`: the first prompt. `v1r`: `v1` asked again on 100 random pairs, to measure repeatability.
  `c1_repeat`, `cf_repeat`: the scores from those repeats. `fine`: token-likelihood score. Coarse: verbalised.
- **Dictionaries of the pipeline.** `elig`: reverts that pass the filters. `cases`, `ctrls`: the chosen pairs.
  `tos`, `froms`: merge-edit rows by month and by (item, target). `botred`: bot redirect edits. `rev`: every
  dump row by revision id. `cur`, `first`, `pre`: where each pair's walk-back stands (`snapshots`).
- **Items.** `ext`: ids of external-identifier properties. `cons`: constraint types per property. `up`: class to
  its direct parents (P279). `lw`: Lift Wing scores. `P31` instance of, `P279` subclass of, `P1889` different
  from, `P2302` property constraint.
- **Scoring.** `fl`: flags a row. `rk`, `fk`: flagged cases and flagged controls. `ctrls` in the scorers are
  the non-reverted merges labelled `same`; `cases` the reverted merges labelled false (the paper's main setting).
- **Files.** `-I` (isolated mode) drops the script's folder from the path, so scripts add it with `sys.path`.
  `HERE` is the script's folder, `ROOT` the folder above it. `UA` is the User-Agent. `.ok` marks a finished month.
- **Not in this repository.** `out/scale/history/`, `out/scale/cache/` and the unpacked `out/scale/snapshots.json`
  (unpack `snapshots.json.gz`). `scripts/run.py` also needs `grok` for its pilot `llm` step.

## 6. Why the frozen files keep their form

The analysis plans were frozen together with the SHA-256 hashes of the code that carries them out
(`scale/PLAN.sha256`, `scale/PLAN_GROK.sha256`). The hashes let a reader check that the files here are the
files that were hashed. So the 12 hashed files stay as they were: `scale/PLAN.md`, `PLAN_GROK.md`,
`labels/RATER.md`, `extract_history.py`, `llm_client.py`, `run_scale.py`, `score_scale.py`, `run_grok.py`,
`scripts/run.py`, `guards.py`, `score.py` and `step0_gate.py`. The two `.sha256` files stay with them.
Restyling a file would change its hash even where the behaviour is the same. `sha256sum -c` (see `README.md`)
shows that they are unchanged. The code outside this list has no hash and is written in a plainer form.
