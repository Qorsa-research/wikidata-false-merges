"""Score the paper's detectors against the human check's labels, next to the LLM-assigned labels.

Run from the top of this repository:

    python -I -X utf8 tools/human_columns.py

Reads data/pairs.jsonl and, from scale/human_check/, the four filled sheets, their answer keys
and keys/population.json. No call to Wikidata or to a model is made. Writes no file.

The 200 pairs of the human check were drawn at random within five groups of decided pairs
(paper, Sect. 3.5), so each figure below weights a sampled pair by the size of its group in
MisMerge divided by the number of pairs sampled from it. Intervals are percentile intervals of
a bootstrap that resamples the sampled pairs within each group (10,000 draws, fixed seed).

Every threshold is the one of the paper's Table 4: the functions of scripts/score.py set it on
the non-reverted merges whose reference label is "same". No threshold is set on the 200 pairs.

Terms. "Annotator": the person who labelled the 200 pairs. "LLM label": the reference label of
a record (its `label` field). A reverted merge is a "case", a non-reverted one a "control".
"""
import csv
import json
import os
import random
import sys

RELEASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(RELEASE_DIR, "scripts")]
import score  # scripts/score.py

HUMAN_CHECK_DIR = os.path.join(RELEASE_DIR, "scale", "human_check")

# The four sheets of the human check: (filled sheet, answer key). The first one holds the 20
# pairs on which the annotator used an AI chat as a search engine.
SHEETS = (
    ("R20_labelled.csv", "human20_key.json"),
    ("R80_labelled.csv", "human80_key.json"),
    ("R20b_labelled.csv", "human20b_key.json"),
    ("R80b_labelled.csv", "human80b_key.json"),
)
AI_ASSISTED_SHEET = "R20_labelled.csv"

DETECTORS = (
    ("a", "Property constraints"),
    ("a2", "Different-from / type mismatch"),
    ("b", "Revert-risk model"),
    ("c1", "DeepSeek, verbalised confidence"),
    ("g1", "Grok, verbalised confidence"),
    ("cf", "DeepSeek, token likelihood"),
)

REVERTED_GROUPS = ("undone / different", "undone / partial conflation", "undone / same")
NON_REVERTED_GROUPS = ("stood / same", "stood / false")

BOOTSTRAP_DRAWS = 10000
BOOTSTRAP_SEED = 20261217


def is_false(label):
    return label in ("different", "partial conflation")


def is_different(label):
    return label == "different"


def is_partial(label):
    return label == "partial conflation"


def is_same(label):
    return label == "same"


def is_decided(label):
    return label != "cannot tell"


def group_of(record):
    """The sampling group of a pair, or None for a pair that the samples never draw."""
    label = record["label"]
    if label == "cannot tell":
        return None
    if record["kind"] == "case":
        return "undone / " + label
    return "stood / same" if label == "same" else "stood / false"


def read_records():
    """data/pairs.jsonl as {pair id: record}."""
    records = {}
    with open(os.path.join(RELEASE_DIR, "data", "pairs.jsonl"), encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = json.loads(line)
                records[record["pair"]] = record
    return records


def read_sample(records, group_size):
    """One row per pair of the human check, with its weight.

    A row holds the record, the annotator's label, the sheet the pair was on, its sampling
    group and its weight (pairs of the group in MisMerge / pairs of the group in the sample).
    """
    rows = []
    for sheet_file, key_file in SHEETS:
        with open(os.path.join(HUMAN_CHECK_DIR, "keys", key_file), encoding="utf-8") as handle:
            key = json.load(handle)
        with open(os.path.join(HUMAN_CHECK_DIR, sheet_file), encoding="utf-8-sig") as handle:
            sheet = {row["id"]: row["label"].strip().lower() for row in csv.DictReader(handle)}
        assert set(sheet) == set(key), sheet_file
        for row_id, entry in sorted(key.items()):
            record = records[entry["pair"]]
            assert record["label"] == entry["silver"], row_id
            rows.append({"record": record, "human": sheet[row_id], "sheet": sheet_file,
                         "group": group_of(record)})
    set_weights(rows, group_size)
    return rows


def set_weights(rows, group_size):
    sampled = {}
    for row in rows:
        sampled[row["group"]] = sampled.get(row["group"], 0) + 1
    for row in rows:
        row["weight"] = group_size[row["group"]] / sampled[row["group"]]


def weighted_share(rows, in_numerator, in_denominator):
    """Weighted share of the rows passing in_denominator that also pass in_numerator."""
    denominator = sum(row["weight"] for row in rows if in_denominator(row))
    numerator = sum(row["weight"] for row in rows if in_denominator(row) and in_numerator(row))
    return numerator / denominator if denominator else float("nan")


def bootstrap_interval(rows, statistic):
    """95% percentile interval of statistic(rows), resampling the rows within each group."""
    by_group = {}
    for row in rows:
        by_group.setdefault(row["group"], []).append(row)
    generator = random.Random(BOOTSTRAP_SEED)
    values = []
    for _ in range(BOOTSTRAP_DRAWS):
        resampled = []
        for group_rows in by_group.values():
            resampled.extend(generator.choices(group_rows, k=len(group_rows)))
        value = statistic(resampled)
        if value == value:  # drop a draw in which the share is undefined
            values.append(value)
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def percent(share):
    return "%.1f" % (100 * share)


def with_interval(rows, in_numerator, in_denominator):
    share = weighted_share(rows, in_numerator, in_denominator)
    low, high = bootstrap_interval(
        rows, lambda resampled: weighted_share(resampled, in_numerator, in_denominator))
    return "%s (%s-%s)" % (percent(share), percent(low), percent(high))


def flags_text(rows, flagged, correct_rows):
    """Weighted share of correct_rows that are flagged, with the count, as text."""
    ids = {id(row) for row in correct_rows}
    share = weighted_share(rows, flagged, lambda row: id(row) in ids)
    return "%s (%d of %d)" % (percent(share), sum(map(flagged, correct_rows)), len(correct_rows))


def wilson_text(hits, total):
    low, high = score.wilson(hits, total)
    return "%s (%s-%s)" % (percent(hits / total), percent(low), percent(high))


def table_4_flaggers(records):
    """{detector key: function(record) -> flagged or not}, with the thresholds of Table 4."""
    correct = [r for r in records.values() if r["kind"] == "control" and r["label"] == "same"]
    flaggers = {}
    for key, _ in DETECTORS:
        if key in ("a", "a2"):
            threshold = 0.5
        else:
            threshold = score.threshold([r["detectors"][key] for r in correct])
        flaggers[key] = (lambda record, key=key, threshold=threshold:
                         record["detectors"][key] is not None
                         and record["detectors"][key] >= threshold)
    return flaggers


def is_case(row):
    return row["record"]["kind"] == "case"


def is_control(row):
    return row["record"]["kind"] == "control"


def print_shares(rows, records):
    print("1. Shares of merges by label, in %. Annotator: weighted estimate from the sample "
          "(bootstrap interval).")
    print("   LLM: all decided pairs of MisMerge (Wilson interval).")
    print("   %-22s %-26s %-20s %-20s" % ("Merges", "Labelled", "Annotator", "LLM"))
    for kind, kind_test, name in (("case", is_case, "Reverted"),
                                  ("control", is_control, "Non-reverted")):
        decided = [r for r in records.values() if r["kind"] == kind and is_decided(r["label"])]
        for label_name, label_test in (("different", is_different),
                                       ("partial conflation", is_partial),
                                       ("either (false merge)", is_false)):
            annotator = with_interval(
                rows, lambda row: label_test(row["human"]),
                lambda row: kind_test(row) and is_decided(row["human"]))
            hits = sum(label_test(r["label"]) for r in decided)
            print("   %-22s %-26s %-20s %-20s" % (name, label_name, annotator,
                                                  wilson_text(hits, len(decided))))
    print()


def print_detectors(rows, records, flaggers, title):
    """Recall of each detector under the annotator's labels and under the LLM labels."""
    false_by_human = lambda row: is_case(row) and is_false(row["human"])
    false_by_llm = lambda row: is_case(row) and is_false(row["record"]["label"])
    same_by_human = [row for row in rows if is_control(row) and is_same(row["human"])]
    same_by_llm = [row for row in rows if is_control(row) and is_same(row["record"]["label"])]
    all_false = [r for r in records.values() if r["kind"] == "case" and is_false(r["label"])]
    all_same = [r for r in records.values() if r["kind"] == "control" and is_same(r["label"])]

    print(title)
    print("   Recall in %% (95%% interval). Sampled false merges: %d by the annotator, %d by "
          "the LLM labels." % (sum(map(false_by_human, rows)), sum(map(false_by_llm, rows))))
    print("   %-32s %-18s %-18s %-18s %-16s %-16s %s" % (
        "Detector", "Annotator", "LLM, same pairs", "LLM, all pairs",
        "Flags, ann.", "Flags, LLM", "Flags, all"))
    for key, name in DETECTORS:
        flagged = lambda row, key=key: flaggers[key](row["record"])
        all_hits = sum(flaggers[key](r) for r in all_false)
        all_flags = sum(flaggers[key](r) for r in all_same)
        print("   %-32s %-18s %-18s %-18s %-16s %-16s %s" % (
            name,
            with_interval(rows, flagged, false_by_human),
            with_interval(rows, flagged, false_by_llm),
            wilson_text(all_hits, len(all_false)),
            flags_text(rows, flagged, same_by_human),
            flags_text(rows, flagged, same_by_llm),
            percent(all_flags / len(all_same))))
    print("   Flags: share of the correct merges that are flagged, in %. 'ann.' and 'LLM' are "
          "weighted shares of the")
    print("   sampled non-reverted merges that the annotator, or the LLM, labels same, with "
          "the count; 'all' is the")
    print("   false-positive rate of Table 4.")
    print()


def print_by_label(rows, records, flaggers):
    flagged = lambda row: flaggers["cf"](row["record"])
    print("3. DeepSeek, token likelihood: recall by label, in %.")
    print("   %-22s %-20s %-20s %-20s" % ("Reverted merges labelled", "Annotator",
                                         "LLM, same pairs", "LLM, all pairs"))
    for label_name, label_test in (("different", is_different),
                                   ("partial conflation", is_partial)):
        of_label = [r for r in records.values() if r["kind"] == "case" and label_test(r["label"])]
        hits = sum(flaggers["cf"](r) for r in of_label)
        print("   %-22s %-20s %-20s %-20s" % (
            label_name,
            with_interval(rows, flagged, lambda row: is_case(row) and label_test(row["human"])),
            with_interval(rows, flagged,
                          lambda row: is_case(row) and label_test(row["record"]["label"])),
            wilson_text(hits, len(of_label))))
    print("   Of the sampled reverted merges that the annotator labels partial conflation, the "
          "LLM labels:")
    counts = {}
    for row in rows:
        if is_case(row) and is_partial(row["human"]):
            counts[row["record"]["label"]] = counts.get(row["record"]["label"], 0) + 1
    print("   " + ", ".join("%s %d" % item for item in sorted(counts.items())))
    print()


def print_labelling_models(rows, title):
    """The two labelling models scored as if their label were a detector's flag."""
    false_by_human = lambda row: is_case(row) and is_false(row["human"])
    same_by_human = [row for row in rows if is_control(row) and is_same(row["human"])]
    reverted_same = [row for row in rows if is_case(row) and is_same(row["human"])]
    print(title)
    for name, label_of in (("Claude Opus 5.5 (reference label)", lambda r: r["label"]),
                           ("Claude Fable 5.2 (relabel)", lambda r: r["relabel_f"]["label"])):
        flagged = lambda row, label_of=label_of: is_false(label_of(row["record"]))
        correct = lambda row: is_control(row) and is_same(row["human"])
        print("   %-34s recall %s; share of the correct merges flagged %s (%d of %d sampled); "
              "labels false %d of %d sampled reverted merges that the annotator labels same" % (
                  name, with_interval(rows, flagged, false_by_human),
                  with_interval(rows, flagged, correct),
                  sum(map(flagged, same_by_human)), len(same_by_human),
                  sum(map(flagged, reverted_same)), len(reverted_same)))
    print()


def main():
    records = read_records()
    with open(os.path.join(HUMAN_CHECK_DIR, "keys", "population.json"), encoding="utf-8") as f:
        group_size = json.load(f)
    rows = read_sample(records, group_size)
    blind_rows = [dict(row) for row in rows if row["sheet"] != AI_ASSISTED_SHEET]
    set_weights(blind_rows, group_size)
    flaggers = table_4_flaggers(records)

    print("Human check: %d pairs. Without the %d AI-assisted pairs: %d.\n" % (
        len(rows), len(rows) - len(blind_rows), len(blind_rows)))
    print_shares(rows, records)
    print_detectors(rows, records, flaggers,
                    "2. Detectors under both sets of labels, all 200 pairs of the human check.")
    print_detectors(blind_rows, records, flaggers,
                    "2b. The same without the 20 AI-assisted pairs (R01-R20).")
    print_by_label(rows, records, flaggers)
    print_labelling_models(rows, "4. The labelling models scored against the annotator's "
                                 "labels, all 200 pairs.")
    print_labelling_models(blind_rows, "4b. The same without the 20 AI-assisted pairs.")


if __name__ == "__main__":
    main()
