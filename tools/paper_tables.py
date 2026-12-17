"""Recompute Tables 2 and 4 of the paper from the records alone.

Run from the top of this repository:

    python -I -X utf8 tools/paper_tables.py

Reads data/pairs.jsonl, one record per pair. No call to Wikidata or to a model is made.
The statistics (the 5% threshold rule, recall, the Wilson interval) are the functions of
scripts/score.py, the module that the study's own scorers import.

Prints the two tables. Then it compares every figure with the study's stored score files,
scale/scores/score.json and scale/scores/score_grok.json, and exits with status 1 if one
differs. Writes no file.
"""
import json
import os
import sys

RELEASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(RELEASE_DIR, "scripts")]
import score  # scripts/score.py

LABELS = ("same", "different", "partial conflation", "cannot tell")

# The study's word for each group of pairs, and the paper's.
KINDS = (("case", "Reverted merges"), ("control", "Non-reverted merges"))

# The rows of Table 4: a detector's key in a record's "detectors", and the paper's name for it.
# The paper leaves the last one out of the table because it has no usable threshold.
DETECTORS = (
    ("a", "Property constraints"),
    ("a2", "Different-from / type mismatch"),
    ("b", "Revert-risk model"),
    ("c1", "DeepSeek, verbalised confidence"),
    ("g1", "Grok, verbalised confidence"),
    ("cf", "DeepSeek, token likelihood"),
    ("gf", "Grok, token likelihood"),
)

# Which stored score file holds each detector's figures.
GROK_DETECTORS = ("g1", "gf")


def read_records():
    """Read data/pairs.jsonl and return one row per pair in the form scripts/score.py expects.

    A row has the pair id, its kind (case or control), its reference label, the label folded to
    same / false / ct ("gold"), and one entry per detector score.
    """
    rows = []
    with open(os.path.join(RELEASE_DIR, "data", "pairs.jsonl"), encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            rows.append({
                "pair": record["pair"],
                "kind": record["kind"],
                "label": record["label"],
                "gold": score.GOLD[record["label"]],
                **record["detectors"],
            })
    return rows


def count_labels(rows):
    """Table 2: the number of pairs with each reference label, as {kind: {label: count}}."""
    return {
        kind: {label: sum(row["kind"] == kind and row["label"] == label for row in rows)
               for label in LABELS}
        for kind, _ in KINDS
    }


def score_detectors(rows):
    """Table 4: recall and false-positive rate of each detector, as {detector key: figures}.

    scripts/score.py sets each threshold so that at most 5% of the correct merges (non-reverted
    merges labelled same) are flagged. Recall is the share of false merges (reverted merges
    labelled different or partial conflation) that are flagged.
    """
    figures = {}
    for key, _ in DETECTORS:
        figures[key] = score.arm(rows, key)
        del figures[key]["flagged_case_ids"]
    return figures


def percent(share):
    return "%.1f" % (100 * share)


def print_table_2(counts):
    print("Table 2. Reference labels of the pairs")
    print("%-22s %6s %10s %19s %12s %6s" % (("Pairs",) + LABELS + ("Total",)))
    total = {label: 0 for label in LABELS}
    for kind, name in KINDS:
        row = [counts[kind][label] for label in LABELS]
        print("%-22s %6d %10d %19d %12d %6d" % (name, *row, sum(row)))
        for label in LABELS:
            total[label] += counts[kind][label]
    row = [total[label] for label in LABELS]
    print("%-22s %6d %10d %19d %12d %6d" % ("All pairs", *row, sum(row)))


def print_table_4(figures, rows):
    print("Table 4. Detectors: share of false merges (recall) and of correct merges flagged, in %")
    print("%-34s %-18s %s" % ("Detector", "Recall (95%)", "False-positive rate"))
    for key, name in DETECTORS:
        detector = figures[key]
        if detector["threshold"] == float("inf"):
            continue
        low, high = detector["recall_ci"]
        recall = "%s (%s-%s)" % (percent(detector["recall"]), percent(low), percent(high))
        print("%-34s %-18s %s" % (name, recall, percent(detector["flag_rate"])))
    false_merges, correct_merges = figures["a"]["n_false"], figures["a"]["n_same"]
    print("False merges: %d. Correct merges: %d." % (false_merges, correct_merges))

    # A detector with no threshold that keeps to the 5% limit is named below the table.
    for key, name in DETECTORS:
        if figures[key]["threshold"] != float("inf"):
            continue
        scores = [row[key] for row in rows
                  if row["kind"] == "control" and row["gold"] == "same" and row[key] is not None]
        top = max(scores)
        share = sum(value == top for value in scores) / len(scores)
        print("%s: not in the table. Its top score, %g, goes to %s%% of the correct merges, "
              "so no threshold stays within the 5%% limit." % (name, top, percent(share)))


def differences_from_stored(counts, figures):
    """Compare the figures with the stored score files. Returns a list of what differs."""
    def stored(file_name):
        path = os.path.join(RELEASE_DIR, "scale", "scores", file_name)
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    main_scores, grok_scores = stored("score.json"), stored("score_grok.json")
    differing = []
    if counts != main_scores["labels"]:
        differing.append("Table 2 against the labels entry of score.json")
    for key, name in DETECTORS:
        if key in GROK_DETECTORS:
            expected = grok_scores["silver"]["arms"][key]
        else:
            expected = main_scores["arms"][key]
        # The stored file went through JSON, which turns a pair of numbers into a list.
        if json.loads(json.dumps(figures[key])) != expected:
            differing.append("Table 4, %s (%s)" % (name, key))
    return differing


def main():
    rows = read_records()
    counts, figures = count_labels(rows), score_detectors(rows)
    print_table_2(counts)
    print()
    print_table_4(figures, rows)
    print()
    differing = differences_from_stored(counts, figures)
    if differing:
        for item in differing:
            print("DIFFERS from the stored score files:", item)
        sys.exit(1)
    print("Every figure equals the stored score files (scale/scores/score.json, score_grok.json).")


if __name__ == "__main__":
    main()
