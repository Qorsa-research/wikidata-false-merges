"""Score every human-check sheet and print the text of SCORES.md.

Reads:   the filled sheets (R20_labelled.csv, R80_labelled.csv, R20b_labelled.csv,
         R80b_labelled.csv, R20b_relabelled.csv), their answer keys in keys/, and
         keys/population.json (benchmark size of each stratum, as score20.population() counts it
         from out/scale/). It needs nothing outside this folder.
Writes:  nothing itself; the text of SCORES.md goes to standard output.

Run it from the top of this repository. On Windows, Python ends each printed line with CRLF,
while the committed SCORES.md ends its lines with LF; `tr -d '\r'` removes the extra character,
so this command reproduces the committed file byte for byte:

    python -I -X utf8 scale/human_check/score_all.py | tr -d '\r' > scale/human_check/SCORES.md

"Verdict" folds the labels to same / false / cannot tell ("different" and "partial conflation"
are both false). "Partial = same" folds "partial conflation" into "same" instead, on both sides.
"silver" is the benchmark's label for a pair. No confidence intervals are given, for the reason
given in score20.py.
"""
import csv
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I leaves the script's own folder off the import path
import score20

# One entry per sheet: (rows, filled sheet, answer key, note for the table).
SHEETS = [
    ("R01-R20", "R20_labelled.csv", "human20_key.json",
     "labelled by the annotator, who used an AI chat as a search engine on these pairs"),
    ("R021-R100", "R80_labelled.csv", "human80_key.json", "blind"),
    ("R101-R120", "R20b_labelled.csv", "human20b_key.json", "blind, first pass"),
    ("R121-R200", "R80b_labelled.csv", "human80b_key.json",
     "blind; labelled after INSTRUCTIONS_R20b.md sections 7.1-7.6 were written"),
    ("R101-R120 relabel", "R20b_relabelled.csv", "human20b_key.json",
     "NOT blind: relabelled after seeing the benchmark's labels and reasons for 10 rows; "
     "not pooled"),
]

# Groups of sheets, given as positions in SHEETS. The relabelled sheet (4) is in no group because
# it is not blind. Sheet 0 is left out of the first group because the annotator used an AI chat
# as a search engine on its pairs (see its note above).
POOLS = [
    ("R021-R200, blind human labels", (1, 2, 3)),
    ("All 200", (0, 1, 2, 3)),
]

# A fold maps each label to the label it counts as when agreement is measured.
EXACT_FOLD = {label: label for label in score20.LABELS}
VERDICT_FOLD = score20.GOLD
PARTIAL_AS_SAME_FOLD = {**score20.GOLD, "partial conflation": "same"}


def read_json(*path_parts):
    with open(os.path.join(HERE, *path_parts), encoding="utf-8") as f:
        return json.load(f)


def load_sheet(sheet_file, key_file):
    """Return one (kind, silver, human label) triple per row of the sheet, in row-id order."""
    key = read_json("keys", key_file)
    with open(os.path.join(HERE, sheet_file), encoding="utf-8-sig") as f:
        sheet = {row["id"]: row["label"].strip().lower() for row in csv.DictReader(f)}
    assert set(sheet) == set(key) and set(sheet.values()) <= score20.LABELS, sheet_file
    return [(entry["kind"], entry["silver"], sheet[row_id])
            for row_id, entry in sorted(key.items())]


def kappa(label_pairs):
    """Cohen's kappa for a list of (first label, second label) pairs."""
    n = len(label_pairs)
    first_counts = Counter(first for first, _ in label_pairs)
    second_counts = Counter(second for _, second in label_pairs)
    observed = sum(first == second for first, second in label_pairs) / n
    expected = sum(first_counts[label] * second_counts[label] for label in first_counts) / n / n
    return (observed - expected) / (1 - expected)


def stats(rows, fold, population_size):
    """Agreement of the human labels with the silver labels after folding both with `fold`.

    rows: (kind, silver, human) triples. The strata always come from the unfolded silver label.
    Returns (agreeing rows, agreement weighted by stratum, kappa, stratum -> list of hit flags).
    """
    per_stratum = defaultdict(list)
    for kind, silver, human in rows:
        per_stratum[score20.stratum(kind, silver)].append(fold[silver] == fold[human])
    hits = sum(sum(flags) for flags in per_stratum.values())

    weighted = 0
    for name, flags in per_stratum.items():
        weighted += population_size[name] * sum(flags) / len(flags)
    weighted /= sum(population_size[name] for name in per_stratum)

    folded_pairs = [(fold[silver], fold[human]) for _, silver, human in rows]
    return hits, weighted, kappa(folded_pairs), per_stratum


def summary_line(name, rows, note, population_size):
    """One row of the summary table: verdict, exact and partial-as-same agreement."""
    n = len(rows)
    exact, weighted_exact, kappa_exact, _ = stats(rows, EXACT_FOLD, population_size)
    verdict, weighted_verdict, kappa_verdict, _ = stats(rows, VERDICT_FOLD, population_size)
    partial, weighted_partial, kappa_partial, _ = stats(rows, PARTIAL_AS_SAME_FOLD, population_size)
    return (
        "| %s | %d | %d (%.1f%%) | %.1f%% | %.2f | %d (%.1f%%) | %.1f%% | %.2f "
        "| %d (%.1f%%) | %.1f%% | %.2f | %s |" % (
            name, n,
            verdict, 100 * verdict / n, 100 * weighted_verdict, kappa_verdict,
            exact, 100 * exact / n, 100 * weighted_exact, kappa_exact,
            partial, 100 * partial / n, 100 * weighted_partial, kappa_partial,
            note))


def check_against_score20(sheet_file, key_file, rows, population_size):
    """Stop if the verdict agreement differs from what score20.py computes for the same sheet."""
    key = read_json("keys", key_file)
    human_labels = dict(zip(sorted(key), (human for _, _, human in rows)))
    result = score20.score(human_labels, key, population_size)
    verdict, weighted_verdict, _, _ = stats(rows, VERDICT_FOLD, population_size)
    assert abs(result["coarse"] - verdict / len(rows)) < 1e-9, sheet_file
    assert abs(result["w_coarse"] - weighted_verdict) < 1e-9, sheet_file


def print_header():
    print("# ERI-G05 human check: agreement with the benchmark labels\n")
    print("Generated by `score_all.py`; do not edit by hand. One human annotator against the "
          "benchmark's silver")
    print("labels. Weighted = weighted by stratum to the benchmark's mix "
          "(`keys/population.json`), because the")
    print("samples oversample the hard labels. Kappa is Cohen's kappa on the sample, "
          "unweighted.\n")


def print_summary_table(data, population_size):
    print("| Rows | n | Verdict agree | weighted | kappa | Exact label agree | weighted | kappa "
          "| Partial = same agree | weighted | kappa | Note |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (name, _, _, note), rows in zip(SHEETS, data):
        print(summary_line(name, rows, note, population_size))
    for name, positions in POOLS:
        pooled = [row for position in positions for row in data[position]]
        print(summary_line("**%s**" % name, pooled, "", population_size))


def print_section(name, rows, population_size):
    """The per-stratum table and the benchmark -> human label counts for one sheet or pool."""
    print("\n## %s\n\n| Stratum (benchmark size) | n | Verdict agree | Exact agree |\n"
          "|---|---|---|---|" % name)
    exact_hits = stats(rows, EXACT_FOLD, population_size)[3]
    verdict_hits = stats(rows, VERDICT_FOLD, population_size)[3]
    for stratum in sorted(verdict_hits):
        print("| %s (%d) | %d | %d | %d |" % (
            stratum, population_size[stratum], len(verdict_hits[stratum]),
            sum(verdict_hits[stratum]), sum(exact_hits[stratum])))
    print("\n| Benchmark -> human | n |\n|---|---|")
    label_counts = Counter((silver, human) for _, silver, human in rows)
    for (silver, human), count in sorted(label_counts.items()):
        print("| %s -> %s | %d |" % (silver, human, count))


def main():
    population_size = read_json("keys", "population.json")
    data = [load_sheet(sheet_file, key_file) for _, sheet_file, key_file, _ in SHEETS]
    for (_, sheet_file, key_file, _), rows in zip(SHEETS, data):
        check_against_score20(sheet_file, key_file, rows, population_size)

    print_header()
    print_summary_table(data, population_size)
    sections = [(sheet[0], (position,)) for position, sheet in enumerate(SHEETS)] + POOLS
    for name, positions in sections:
        rows = [row for position in positions for row in data[position]]
        print_section(name, rows, population_size)


if __name__ == "__main__":
    main()
