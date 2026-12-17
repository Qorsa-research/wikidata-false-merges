"""Score one filled human-check sheet against the benchmark's labels.

Reads:   the filled sheet (default scale/human_check/R20_labelled.csv), its answer key, and, to
         weight the result to the benchmark's mix, out/scale/pairs.json, out/scale/blind_key.json,
         scale/labels/annotator_A.csv and scale/labels/adjudicated.csv.
Writes:  nothing; the report is printed.

Run it from the top of this repository. The default key, out/scale/human20_key.json, is written
by build20.py and is not stored here; the copies are in scale/human_check/keys/. For example:

    python -I -X utf8 scale/human_check/score20.py \
        scale/human_check/R20_labelled.csv scale/human_check/keys/human20_key.json

The report gives raw agreement (on the four labels, and on same / false / cannot tell), agreement
per stratum, and an estimate weighted by stratum to the whole benchmark. The weighting is needed
because each sample takes more of the hard labels than the benchmark holds, so raw agreement is
not the benchmark-wide rate. No confidence intervals are given: with 1 to 6 pairs in a stratum
they would say nothing.

Terms: "silver" is the benchmark's label for a pair (the pass-A label, replaced by the adjudicated
label where passes A and B disagreed). "case" is a reverted merge, "control" a non-reverted one.
"""
import csv
import json
import os
import sys
from collections import Counter, defaultdict

LABELS = {"same", "different", "partial conflation", "cannot tell"}

# The coarse verdict: "different" and "partial conflation" both count as a false merge.
GOLD = {
    "same": "same",
    "different": "false",
    "partial conflation": "false",
    "cannot tell": "cannot tell",
}

DEFAULT_SHEET = os.path.join("scale", "human_check", "R20_labelled.csv")
DEFAULT_KEY = os.path.join("out", "scale", "human20_key.json")


def stratum(kind, silver):
    """Name the stratum of a pair from its kind and its benchmark label."""
    if kind == "case":
        return "undone / " + silver
    if silver == "same":
        return "stood / same"
    return "stood / false"


def score(human_labels, key, population_size):
    """Compare the human labels with the benchmark labels.

    human_labels: row id -> the annotator's label.
    key: row id -> {"kind": ..., "silver": ...}.
    population_size: stratum name -> number of pairs of that stratum in the benchmark.
    """
    # Per stratum: [pairs in the sample, exact matches, matches on the coarse verdict]
    per_stratum = defaultdict(lambda: [0, 0, 0])
    disagreements = []
    for row_id, entry in sorted(key.items()):
        human = human_labels[row_id]
        silver = entry["silver"]
        counts = per_stratum[stratum(entry["kind"], silver)]
        counts[0] += 1
        counts[1] += human == silver
        counts[2] += GOLD[human] == GOLD[silver]
        if human != silver:
            disagreements.append((row_id, entry["kind"], silver, human))

    n = len(key)
    benchmark_total = sum(population_size[name] for name in per_stratum)
    weighted_exact = 0
    weighted_coarse = 0
    for name, (in_sample, exact, coarse) in per_stratum.items():
        weighted_exact += population_size[name] * exact / in_sample
        weighted_coarse += population_size[name] * coarse / in_sample
    return {
        "n": n,
        "exact": sum(counts[1] for counts in per_stratum.values()) / n,
        "coarse": sum(counts[2] for counts in per_stratum.values()) / n,
        "w_exact": weighted_exact / benchmark_total,
        "w_coarse": weighted_coarse / benchmark_total,
        "per": {name: tuple(counts) for name, counts in per_stratum.items()},
        "disagreements": disagreements,
    }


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


def population():
    """Number of benchmark pairs in each stratum, counted from the benchmark's own files."""
    kind_of_pair = {pair["pair"]: pair["kind"] for pair in read_json("pairs.json")}
    silver = read_silver_labels()
    counts = Counter()
    for sheet_id, pair in read_json("blind_key.json").items():
        counts[(kind_of_pair[pair], silver[sheet_id])] += 1
    return count_strata(counts)


def count_strata(counts):
    """Turn (kind, label) counts into stratum counts, leaving out what the samples never draw."""
    sizes = Counter()
    for (kind, silver), n in counts.items():
        if silver == "cannot tell" or (kind == "case" and silver not in LABELS):
            continue
        sizes[stratum(kind, silver)] += n
    return sizes


def demo():
    """A small worked example that checks the scoring arithmetic before the real run."""
    key = {
        "a": {"kind": "case", "silver": "different"},
        "b": {"kind": "case", "silver": "partial conflation"},
        "c": {"kind": "control", "silver": "same"},
        "d": {"kind": "control", "silver": "same"},
    }
    human_labels = {"a": "different", "b": "different", "c": "same", "d": "cannot tell"}
    sizes = {"undone / different": 1, "undone / partial conflation": 1, "stood / same": 8}
    result = score(human_labels, key, sizes)
    assert result["exact"] == 0.5 and result["coarse"] == 0.75, result
    assert abs(result["w_exact"] - 0.5) < 1e-9 and abs(result["w_coarse"] - 0.6) < 1e-9, result
    assert [d[0] for d in result["disagreements"]] == ["b", "d"]


def percent(fraction):
    return "%.1f%%" % (100 * fraction)


def main():
    demo()
    sheet_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SHEET
    with open(sheet_path, encoding="utf-8-sig") as f:
        sheet = {row["id"]: row for row in csv.DictReader(f)}
    key_path = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_KEY
    with open(key_path, encoding="utf-8") as f:
        key = json.load(f)
    assert set(sheet) == set(key), "ids differ from the key: %s" % sorted(set(sheet) ^ set(key))
    unknown = {}
    for row_id, row in sheet.items():
        if row["label"].strip().lower() not in LABELS:
            unknown[row_id] = row["label"]
    assert not unknown, "labels not in the guide: %s" % unknown

    sizes = population()
    human_labels = {i: row["label"].strip().lower() for i, row in sheet.items()}
    result = score(human_labels, key, sizes)

    flagged = sorted(i for i, row in sheet.items() if row["exposure"].strip().lower() == "yes")
    print("pairs:", result["n"], "| exposure flagged:", flagged)
    print("raw agreement      exact %s   same/false/cannot-tell %s"
          % (percent(result["exact"]), percent(result["coarse"])))
    print("weighted to benchmark  exact %s   same/false/cannot-tell %s"
          % (percent(result["w_exact"]), percent(result["w_coarse"])))
    print("\nstratum (benchmark size): n, exact, coarse")
    for name, (n, exact, coarse) in sorted(result["per"].items()):
        print("  %-30s (%4d): %d, %d, %d" % (name, sizes[name], n, exact, coarse))
    print("\ndisagreements (id, kind, silver -> human):")
    for row_id, kind, silver, human in result["disagreements"]:
        note = sheet[row_id]["notes"][:110]
        print("  %s  %-7s  %s -> %s | %s" % (row_id, kind, silver, human, note))


if __name__ == "__main__":
    main()
