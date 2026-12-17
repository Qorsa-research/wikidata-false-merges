"""Draw more pairs for the human check, none of them in an earlier sheet.

Reads:   the keys of the earlier sheets in out/scale/ (human20_key.json, human80_key.json and, for
         80b, human20b_key.json; the build scripts write them and copies are in
         scale/human_check/keys/), out/scale/pairs.json, out/scale/blind_key.json,
         scale/labels/annotator_A.csv, scale/labels/adjudicated.csv and the sheets the Opus
         raters saw for pass A, scale/labels/opus/batches/A*.jsonl.
Writes:  the blank sheet for the annotator and its answer key (for each row, its sheet id, pair
         id, kind and silver label, the silver label being the benchmark's):

           20b (default)  R101-R120, 20 pairs; excludes the first 100.
                          Sheet scale/human_check/R20b.csv, key out/scale/human20b_key.json
           80b            R121-R200, 80 pairs; excludes the first 120.
                          Sheet scale/human_check/R80b.csv, key out/scale/human80b_key.json

Run it from the top of this repository, after build20.py and build80.py (80b also needs 20b):

    python -I -X utf8 scale/human_check/build20b.py [20b|80b]

It replaces the sheet it writes, so run it in a scratch copy. The key is written in text mode, so
on Windows its lines end in CRLF, while the copy in keys/ ends them in LF. The annotator's guide
for these sheets is INSTRUCTIONS_R20b.md. Score a filled sheet with:

    python -I -X utf8 scale/human_check/score20.py scale/human_check/R80b_labelled.csv \
        scale/human_check/keys/human80b_key.json

The strata are those of build20.py (80b: four times the size): 6 reverted merges with silver
"different", 5 "partial conflation", 4 "same", and among the non-reverted merges 4 "same" and
1 false, drawn at random with a fixed seed.

For 80b, a pair is also left out if it shares an item with a pair in an earlier sheet (R083 and
the first draw of 80b shared one), and the script checks that no item appears twice within the
sheet. The 20b sheet shares no item with the first 100 rows and is kept as drawn.
"""
import csv
import json
import os
import random
import sys

# Per sheet: the number of its first row, the multiplier applied to the strata below, the random
# seed, and the keys of the sheets drawn before it.
SHEETS = {
    "20b": {
        "first_row": 101,
        "multiplier": 1,
        "seed": 202612112,
        "earlier_keys": ("human20_key.json", "human80_key.json"),
    },
    "80b": {
        "first_row": 121,
        "multiplier": 4,
        "seed": 202612113,
        "earlier_keys": ("human20_key.json", "human80_key.json", "human20b_key.json"),
    },
}

SHEET_COLUMNS = ["id", "record_1", "record_2", "links_1", "links_2",
                 "label", "error_type", "notes", "exposure"]

# (kind of merge, silver labels that qualify, pairs to draw before the sheet's multiplier).
# "case" is a reverted merge and "control" a non-reverted one.
STRATA = [
    ("case", ("different",), 6),
    ("case", ("partial conflation",), 5),
    ("case", ("same",), 4),
    ("control", ("same",), 4),
    ("control", ("different", "partial conflation"), 1),
]


def read_json(name):
    with open(os.path.join("out", "scale", name), encoding="utf-8") as f:
        return json.load(f)


def read_silver_labels():
    """Sheet id -> benchmark label: the pass-A label, replaced by the adjudicated one if any."""
    silver = {}
    for name in ("annotator_A.csv", "adjudicated.csv"):
        path = os.path.join("scale", "labels", name)
        with open(path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                silver[row["sheet_id"]] = row["label"]
    return silver


def read_pass_a_records():
    """Sheet id -> the record the raters saw (both item texts and their links)."""
    batch_dir = os.path.join("scale", "labels", "opus", "batches")
    records = {}
    for name in sorted(os.listdir(batch_dir)):
        if not name.startswith("A"):
            continue
        with open(os.path.join(batch_dir, name), encoding="utf-8") as f:
            for line in f:
                record = json.loads(line)
                records[record["sheet_id"]] = record
    return records


def draw_pairs(sheet_name, records, kind_of_sheet, silver, items_of_sheet, used_sheets,
               used_items):
    """Draw the pairs of every stratum, then shuffle. Returns (sheet id, kind) tuples."""
    settings = SHEETS[sheet_name]
    rng = random.Random(settings["seed"])
    chosen = []
    for kind, labels, count in STRATA:
        pool = sorted(sheet_id for sheet_id in records
                      if sheet_id not in used_sheets
                      and kind_of_sheet[sheet_id] == kind
                      and silver[sheet_id] in labels
                      and not items_of_sheet[sheet_id] & used_items)
        drawn = rng.sample(pool, count * settings["multiplier"])
        chosen += [(sheet_id, kind) for sheet_id in drawn]
    drawn_ids = {sheet_id for sheet_id, _ in chosen}
    assert len(chosen) == 20 * settings["multiplier"] and not used_sheets & drawn_ids
    if sheet_name != "20b":
        items_in_sheet = set().union(*(items_of_sheet[sheet_id] for sheet_id, _ in chosen))
        assert len(items_in_sheet) == 2 * len(chosen)  # no item twice within the sheet
    rng.shuffle(chosen)
    return chosen


def write_sheet(path, chosen, records, first_row):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(SHEET_COLUMNS)
        for number, (sheet_id, _) in enumerate(chosen, first_row):
            record = records[sheet_id]
            writer.writerow(["R%03d" % number, record["record_1"], record["record_2"],
                             record.get("links_1", ""), record.get("links_2", ""),
                             "", "", "", ""])


def write_key(path, chosen, first_row, pair_of_sheet, silver):
    key = {}
    for number, (sheet_id, kind) in enumerate(chosen, first_row):
        key["R%03d" % number] = {"sheet_id": sheet_id, "pair": pair_of_sheet[sheet_id],
                                 "kind": kind, "silver": silver[sheet_id]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(key, f, indent=1)


def main():
    sheet_name = sys.argv[1] if len(sys.argv) > 1 else "20b"
    settings = SHEETS[sheet_name]
    first_row = settings["first_row"]

    pairs = read_json("pairs.json")
    kind_of_pair = {pair["pair"]: pair["kind"] for pair in pairs}
    items_of_pair = {pair["pair"]: {pair["src"], pair["tgt"]} for pair in pairs}
    pair_of_sheet = read_json("blind_key.json")
    kind_of_sheet = {sheet_id: kind_of_pair[pair] for sheet_id, pair in pair_of_sheet.items()}
    items_of_sheet = {sheet_id: items_of_pair[pair] for sheet_id, pair in pair_of_sheet.items()}

    used_sheets = {entry["sheet_id"]
                   for key_name in settings["earlier_keys"]
                   for entry in read_json(key_name).values()}
    assert len(used_sheets) == first_row - 1, len(used_sheets)
    if sheet_name == "20b":
        used_items = set()
    else:
        used_items = set().union(*(items_of_sheet[sheet_id] for sheet_id in used_sheets))

    silver = read_silver_labels()
    records = read_pass_a_records()
    chosen = draw_pairs(sheet_name, records, kind_of_sheet, silver, items_of_sheet,
                        used_sheets, used_items)

    sheet_path = os.path.join("scale", "human_check", "R%s.csv" % sheet_name)
    write_sheet(sheet_path, chosen, records, first_row)
    key_path = os.path.join("out", "scale", "human%s_key.json" % sheet_name)
    write_key(key_path, chosen, first_row, pair_of_sheet, silver)
    print("wrote %d rows to R%s.csv" % (len(chosen), sheet_name))


if __name__ == "__main__":
    main()
