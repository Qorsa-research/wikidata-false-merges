# ERI-G05 human labels: instructions for annotators

Each row of your sheet shows two records from a knowledge graph. They were combined into one record at some point. Decide whether they describe **the same real-world entity**.

## Your files
- **Sheet:** `scale/human_check/R20.csv` (20 rows) or `R80.csv` (80 rows, ids R021-R100). It opens in Excel; turn on text wrap to read the records.
- **Save your filled copy** as `scale/human_check/R20_labelled.csv` or `R80_labelled.csv`, with the same columns. Fill in `label`, `error_type`, `notes` and `exposure`.

## What you see
- `record_1` and `record_2`: the two records just before they were combined, with internal identifiers removed. Wikipedia page names listed in a record are part of the record: read them, don't open them.
- `links_1` and `links_2`: links to outside authority records (library catalogues, registries, databases).

## Rules
- **Work alone.** Don't discuss rows with the other annotator until you have both finished.
- **No AI chat and no search engine.** Don't paste a row into a chatbot or ask one to look things up; it can reveal what happened to the records later.
- **No Wikidata and no Wikipedia.** Don't open wikidata.org or Wikipedia, and don't search the web for these records. Those pages show what happened to the records later, and that would bias your answer.
- **Outside links:**
  - Use only the links in `links_1` and `links_2`, at most 2 per row.
  - If a page you open shows a Wikidata ID (Q followed by digits) or a Wikidata link, don't use what it implies about the two records, and write `yes` in `exposure`.
- **Open no other file** in this folder or the repository. Other files hold earlier labels and would bias you.
- **Time:** about 3–4 minutes per row. If you can't decide within about 8 minutes, answer `cannot tell`.

## `label` (exactly one of)
For worked examples and how to choose between `different` and `partial conflation`, read `LABELS.md` in this folder first.
- `same`: both records describe one entity, even if details differ or one record is sparse.
- `different`: they describe two distinct entities.
- `partial conflation`: one record already mixes two entities, or the two overlap only in part (for example a building and the organisation housed in it, described across both records).
- `cannot tell`: the evidence doesn't settle it. Sparse but consistent records are `same` when nothing points to two entities.

## `error_type` (only for `different` or `partial conflation`)
- `class`: the records describe different kinds of thing (person vs family name, building vs organisation, work vs character, taxon vs common name).
- `homonym`: same kind of thing, different individuals (two people with one name, two villages with one name).

## `notes`
One line naming the decisive evidence. It is required for `different`, `partial conflation` and `cannot tell`.

