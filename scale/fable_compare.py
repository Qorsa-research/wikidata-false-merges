"""Compare the second-model relabel with the Opus labels, and rescore with it.

Claude Fable 5.2 labelled every pair blind, after the three Opus passes. This step is not part of
the frozen plan (scale/PLAN.md). It does two things:

  1. It measures how far the Fable labels agree with the Opus labels (the "silver" labels, which are
     the adjudicated label where passes A and B disagree, else the label they share).
  2. It scores the detectors again, with the Fable label as the reference label, and prints the
     decision the three bars give on those labels.

Reads:  out/scale/pairs.json, guards.json, blind_key.json
        scale/labels/annotator_A.csv, annotator_B.csv, adjudicated.csv
        scale/labels/fable/out/F*.jsonl (one JSON object per pair)
Writes: scale/labels/annotator_F.csv, out/scale/score_fable.json
Prints: the agreement figures, the rescored report, and the decision.

Run from the top of this repository:  python -I -X utf8 scale/fable_compare.py
"""
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# score_scale.py sits next to this file and supplies the paths, the scoring and the decision rule.
sys.path[:0] = [HERE]
import score_scale

scoring = score_scale.score

# The four labels a rater may give. Anything else in a Fable reply is an error.
LABEL_NAMES = ("same", "different", "partial conflation", "cannot tell")

# `case` is a reverted merge, `control` a merge that was not reverted.
KINDS = ("case", "control")


def load_json(name):
    """Read a JSON file from out/scale/."""
    with open(os.path.join(score_scale.OUT, name), encoding="utf-8") as handle:
        return json.load(handle)


def read_fable_replies(blind_key):
    """Read scale/labels/fable/out/F*.jsonl.

    Returns the label of each sheet, the reply records in file order, and the set of sheets
    where the rater set the exposure flag (a fetched page showed a Wikidata identifier or
    link, see scale/labels/RATER.md). Stops with a message on a malformed line, an unknown
    sheet or label, or a sheet answered twice.
    """
    fable = {}
    replies = []
    exposed = set()
    pattern = os.path.join(score_scale.LABELS, "fable", "out", "F*.jsonl")
    for path in sorted(glob.glob(pattern)):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                reply = json.loads(line)
                label = str(reply.get("label", "")).strip().lower()
                if reply.get("sheet_id") not in blind_key or label not in LABEL_NAMES:
                    sys.exit(f"{os.path.basename(path)}: bad line {line[:120]!r}")
                if reply["sheet_id"] in fable:
                    sys.exit(f"{os.path.basename(path)}: duplicate {reply['sheet_id']}")
                fable[reply["sheet_id"]] = label
                replies.append(reply)
                if str(reply.get("exposure")).lower() == "true":
                    exposed.add(reply["sheet_id"])
    return fable, replies, exposed


def write_fable_sheet(replies, fable):
    """Write scale/labels/annotator_F.csv, one row per sheet, sorted by sheet id."""
    path = os.path.join(score_scale.LABELS, "annotator_F.csv")
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sheet_id", "label", "error_type", "notes"])
        for reply in sorted(replies, key=lambda reply: reply["sheet_id"]):
            writer.writerow([
                reply["sheet_id"],
                fable[reply["sheet_id"]],
                reply.get("error_type", ""),
                reply.get("notes", ""),
            ])


def agreement_report(sheet_ids, fable, labels_a, labels_b, adjudicated, silver, exposed,
                     kind_of_pair, blind_key):
    """Agreement of the Fable labels with each Opus label set, as a dict of figures."""
    gold_class = scoring.GOLD
    total = len(sheet_ids)
    report = {"pairs": total, "exposure_share": round(len(exposed) / total, 3)}

    others = (("silver", silver), ("opus_A", labels_a), ("opus_B", labels_b))
    for name, other in others:
        report[f"kappa_F_vs_{name}"] = scoring.kappa(
            [gold_class[fable[s]] for s in sheet_ids],
            [gold_class[other[s]] for s in sheet_ids],
        )
        same_label = sum(fable[s] == other[s] for s in sheet_ids)
        report[f"agree4_F_vs_{name}"] = round(same_label / total, 3)

    report["kappa_opus_A_vs_B"] = scoring.kappa(
        [gold_class[labels_a[s]] for s in sheet_ids],
        [gold_class[labels_b[s]] for s in sheet_ids],
    )
    a_equals_b = sum(labels_a[s] == labels_b[s] for s in sheet_ids)
    report["agree4_opus_A_vs_B"] = round(a_equals_b / total, 3)

    # The adjudicated pairs are the ones where passes A and B disagreed.
    adjudicated_ids = [s for s in sheet_ids if s in adjudicated]
    report["on_adjudicated"] = {
        "n": len(adjudicated_ids),
        "F_equals_adjudicated": sum(fable[s] == adjudicated[s] for s in adjudicated_ids),
        "F_equals_A": sum(fable[s] == labels_a[s] for s in adjudicated_ids),
        "F_equals_B": sum(fable[s] == labels_b[s] for s in adjudicated_ids),
    }
    agreed_ids = [s for s in sheet_ids if s not in adjudicated]
    report["on_opus_agreed"] = {
        "n": len(agreed_ids),
        "F_equals_silver": sum(fable[s] == silver[s] for s in agreed_ids),
    }

    confusion = {}
    for kind in KINDS:
        confusion[kind] = {}
        for silver_label in LABEL_NAMES:
            confusion[kind][silver_label] = {}
            for fable_label in LABEL_NAMES:
                confusion[kind][silver_label][fable_label] = sum(
                    kind_of_pair[blind_key[s]] == kind
                    and silver[s] == silver_label
                    and fable[s] == fable_label
                    for s in sheet_ids
                )
    report["confusion_silver_rows_fable_cols"] = confusion
    return report


def rescore_on_fable_labels(pairs, detector_scores, blind_key, sheet_ids, fable, report):
    """Score the detectors with the Fable label as the reference label.

    Returns the name of the decision row and the score report.
    """
    gold_class = scoring.GOLD
    label_of_pair = {blind_key[s]: fable[s] for s in sheet_ids}
    # Only pairs that have both snapshots can be scored.
    rows = []
    for pair in pairs:
        if not pair.get("snap_ok"):
            continue
        label = label_of_pair[pair["pair"]]
        rows.append({
            **pair,
            **detector_scores[pair["pair"]],
            "label": label,
            "gold": gold_class[label],
        })

    decision, rescored = score_scale.decide(
        rows, report["kappa_F_vs_silver"], len(pairs), report["exposure_share"]
    )
    rescored["decision"] = decision
    rescored["labels"] = {
        kind: {
            label: sum(row["kind"] == kind and row["label"] == label for row in rows)
            for label in LABEL_NAMES
        }
        for kind in KINDS
    }
    return decision, rescored


def print_report(report, rescored, decision):
    """Print the agreement figures, then the rescored report, then the decision."""
    print(json.dumps({k: v for k, v in report.items() if k != "rescored_on_fable_labels"},
                     indent=1))
    print(json.dumps({k: v for k, v in rescored.items() if k not in ("arms", "curves")},
                     indent=1))
    for arm, values in rescored["arms"].items():
        print(arm, values)
    for arm, curve in rescored["curves"].items():
        print(arm, {rate: (point["recall"], point["flag_rate"]) for rate, point in curve.items()})
    print("DECISION ON FABLE LABELS:", decision)


def main():
    pairs = load_json("pairs.json")
    detector_scores = load_json("guards.json")
    blind_key = load_json("blind_key.json")  # sheet id -> pair id
    labels_a = score_scale.read_raw("annotator_A.csv")
    labels_b = score_scale.read_raw("annotator_B.csv")
    adjudicated = score_scale.read_raw("adjudicated.csv")
    silver = {s: adjudicated.get(s, labels_a[s]) for s in blind_key if s in labels_a}

    fable, replies, exposed = read_fable_replies(blind_key)
    missing = sorted(set(blind_key) - set(fable))
    if missing:
        sys.exit(f"{len(missing)} pairs have no Fable label, e.g. {missing[:5]}")
    write_fable_sheet(replies, fable)

    sheet_ids = sorted(blind_key)
    kind_of_pair = {pair["pair"]: pair["kind"] for pair in pairs}
    report = agreement_report(sheet_ids, fable, labels_a, labels_b, adjudicated, silver, exposed,
                              kind_of_pair, blind_key)
    decision, rescored = rescore_on_fable_labels(
        pairs, detector_scores, blind_key, sheet_ids, fable, report
    )
    report["rescored_on_fable_labels"] = rescored

    with open(os.path.join(score_scale.OUT, "score_fable.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1)
    print_report(report, rescored, decision)


if __name__ == "__main__":
    main()
