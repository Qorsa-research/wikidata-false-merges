"""Draw 80 more pairs (R021-R100) for the human check, none of them in the first 20.

Reads:   out/scale/human20_key.json (the pairs already used; build20.py writes it, and a copy is
         in scale/human_check/keys/), out/scale/pairs.json, out/scale/blind_key.json,
         scale/labels/annotator_A.csv, scale/labels/adjudicated.csv and the sheets the Opus
         raters saw for pass A, scale/labels/opus/batches/A*.jsonl.
Writes:  scale/human_check/R80.csv, the blank sheet for the annotator, and
         out/scale/human80_key.json, the answer key: for each row, its sheet id, pair id, kind
         and silver label. The copy of the key kept with the sheets is
         scale/human_check/keys/human80_key.json.

Run it from the top of this repository, after build20.py:

    python -I -X utf8 scale/human_check/build80.py

It replaces R80.csv, so run it in a scratch copy. The key is written in text mode, so on Windows
its lines end in CRLF, while the copy in keys/ ends them in LF.

The strata are those of build20.py at four times the size, drawn at random with a fixed seed:
24 reverted merges with silver "different" (the benchmark's label), 20 "partial conflation",
16 "same", and among the non-reverted merges 16 "same" and 4 false.
"""
import csv
import json
import os
import random

SEED = 20261211
FIRST_ROW_NUMBER = 21
SHEET_COLUMNS = ["id", "record_1", "record_2", "links_1", "links_2",
                 "label", "error_type", "notes", "exposure"]

# (kind of merge, silver labels that qualify, pairs to draw). "case" is a reverted merge and
# "control" a non-reverted one.
STRATA = [
    ("case", ("different",), 24),
    ("case", ("partial conflation",), 20),
    ("case", ("same",), 16),
    ("control", ("same",), 16),
    ("control", ("different", "partial conflation"), 4),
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


def draw_pairs(records, kind_of_sheet, silver, already_used):
    """Draw the pairs of every stratum, then shuffle. Returns (sheet id, kind) tuples."""
    rng = random.Random(SEED)
    chosen = []
    for kind, labels, count in STRATA:
        pool = sorted(sheet_id for sheet_id in records
                      if sheet_id not in already_used
                      and kind_of_sheet[sheet_id] == kind
                      and silver[sheet_id] in labels)
        chosen += [(sheet_id, kind) for sheet_id in rng.sample(pool, count)]
    assert len(chosen) == 80 and not already_used & {sheet_id for sheet_id, _ in chosen}
    rng.shuffle(chosen)
    return chosen


def write_sheet(path, chosen, records):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(SHEET_COLUMNS)
        for number, (sheet_id, _) in enumerate(chosen, FIRST_ROW_NUMBER):
            record = records[sheet_id]
            writer.writerow(["R%03d" % number, record["record_1"], record["record_2"],
                             record.get("links_1", ""), record.get("links_2", ""),
                             "", "", "", ""])


def write_key(path, chosen, pair_of_sheet, silver):
    key = {}
    for number, (sheet_id, kind) in enumerate(chosen, FIRST_ROW_NUMBER):
        key["R%03d" % number] = {"sheet_id": sheet_id, "pair": pair_of_sheet[sheet_id],
                                 "kind": kind, "silver": silver[sheet_id]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(key, f, indent=1)


def main():
    pair_of_sheet = read_json("blind_key.json")
    kind_of_pair = {pair["pair"]: pair["kind"] for pair in read_json("pairs.json")}
    kind_of_sheet = {sheet_id: kind_of_pair[pair] for sheet_id, pair in pair_of_sheet.items()}
    already_used = {entry["sheet_id"] for entry in read_json("human20_key.json").values()}
    silver = read_silver_labels()
    records = read_pass_a_records()

    chosen = draw_pairs(records, kind_of_sheet, silver, already_used)
    write_sheet(os.path.join("scale", "human_check", "R80.csv"), chosen, records)
    write_key(os.path.join("out", "scale", "human80_key.json"), chosen, pair_of_sheet, silver)
    print("wrote 80 rows")


if __name__ == "__main__":
    main()
