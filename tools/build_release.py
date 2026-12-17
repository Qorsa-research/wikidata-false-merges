"""Build this repository's data files from the study's working folder.

Run from the top of this repository:

    python -I -X utf8 tools/build_release.py <study dir> [<user map json>]

<study dir> is the folder of the study that holds scripts/, scale/ and out/scale/.
<user map json> defaults to private/user_map.json, which git ignores. The script:

  1. Copies the frozen plans, the code, the label files and the detector outputs from <study dir>,
     byte for byte, into this repository. Two sets of files are NOT copied, because this
     repository keeps its own version of them:
       - scale/fable_compare.py
       - scale/human_check/SCORES.md and every .py file in scale/human_check/
     The rest of scale/human_check/ (sheets, filled sheets, guides, keys) is copied if <study dir>
     has that folder, and skipped if it does not.
  2. Writes out/scale/pairs.json with each editor's user name replaced by a code (u0001, u0002,
     ...), numbered in order of first appearance. The name-to-code map is saved in <user map
     json>. A later run reads that file first and reuses it, so a name keeps its code.
  3. Writes out/scale/snapshots.json.gz (the snapshots are 54 MB unpacked).
  4. Writes data/pairs.jsonl, one record per pair, with the label of every labelling pass and every
     detector score.
  5. Exits with status 1 if any replaced user name still occurs as a JSON string in a file that was
     written or copied, or as a cell of a CSV file.

Grok's replies (out/scale/llm_grok.jsonl in <study dir>) are held back from this repository. The
script reads them where they are, takes the two Grok scores of each pair from them for
data/pairs.jsonl, and does not copy the file. It exits with status 1 if this repository holds a
copy.
"""
import csv
import gzip
import json
import os
import shutil
import sys

RELEASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Paths under the study folder that are copied into this repository. A folder is copied whole.
COPIED_PATHS = [
    "scripts/run.py", "scripts/guards.py", "scripts/score.py", "scripts/step0_gate.py",
    "scale/PLAN.md", "scale/PLAN.sha256", "scale/PLAN_GROK.md", "scale/PLAN_GROK.sha256",
    "scale/RESULTS.md",
    "scale/run_scale.py", "scale/score_scale.py", "scale/run_grok.py",
    "scale/extract_history.py", "scale/llm_client.py",
    "scale/labels/RATER.md", "scale/labels/annotator_A.csv", "scale/labels/annotator_B.csv",
    "scale/labels/adjudicated.csv", "scale/labels/annotator_F.csv", "scale/labels/adj_set.json",
    "scale/labels/opus/batches", "scale/labels/opus/out",
    "scale/labels/fable/batches", "scale/labels/fable/out",
    "scale/scores", "scale/human_check",
    "out/scale/guards.json", "out/scale/blind_key.json", "out/scale/caches.json",
    "out/scale/llm.jsonl", "out/scale/liftwing.jsonl",
    "out/scale/sample_stats.json", "out/scale/snapshot_stats.json", "out/scale/score.json",
    "out/scale/score_fable.json", "out/scale/score_grok.json",
]

# Grok's replies. Read from the study folder for the scores, never copied into this repository.
HELD_BACK_PATH = "out/scale/llm_grok.jsonl"

# Not every study folder has a human_check folder, so it is skipped when missing.
HUMAN_CHECK_DIR = "scale/human_check"

# Files in scale/human_check/ that this repository keeps its own version of.
KEPT_IN_HUMAN_CHECK = ("*.py", "SCORES.md")


def copy_study_files(study_dir):
    """Copy every path of COPIED_PATHS from the study folder into this repository."""
    for relative_path in COPIED_PATHS:
        source = os.path.join(study_dir, relative_path)
        target = os.path.join(RELEASE_DIR, relative_path)
        if relative_path == HUMAN_CHECK_DIR and not os.path.exists(source):
            continue
        if os.path.isdir(source):
            if relative_path == HUMAN_CHECK_DIR:
                ignored = shutil.ignore_patterns("__pycache__", *KEPT_IN_HUMAN_CHECK)
            else:
                ignored = shutil.ignore_patterns("__pycache__")
            shutil.copytree(source, target, dirs_exist_ok=True, ignore=ignored)
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)


def pseudonymise(study_dir, map_path):
    """Write out/scale/pairs.json with user names replaced by codes.

    Returns the pairs as written and the name-to-code map.
    """
    with open(os.path.join(study_dir, "out", "scale", "pairs.json"), encoding="utf-8") as handle:
        pairs = json.load(handle)

    user_codes = {}
    if os.path.exists(map_path):
        with open(map_path, encoding="utf-8") as handle:
            user_codes = json.load(handle)

    for pair in pairs:
        name = pair["merge_user"]
        if name is not None:
            # The next free number is the size of the map plus one.
            pair["merge_user"] = user_codes.setdefault(name, "u%04d" % (len(user_codes) + 1))

    os.makedirs(os.path.dirname(map_path), exist_ok=True)
    with open(map_path, "w", encoding="utf-8") as handle:
        json.dump(user_codes, handle, indent=1, ensure_ascii=False)

    pairs_path = os.path.join(RELEASE_DIR, "out", "scale", "pairs.json")
    with open(pairs_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(pairs, handle, indent=1, ensure_ascii=False)
    return pairs, user_codes


def pack_snapshots(study_dir):
    """Write out/scale/snapshots.json.gz from the study's snapshots.json.

    The gzip header holds a file name and a time. Both are fixed (mtime 0), so a rebuild gives
    the same bytes.
    """
    source_path = os.path.join(study_dir, "out", "scale", "snapshots.json")
    target_path = os.path.join(RELEASE_DIR, "out", "scale", "snapshots.json.gz")
    with open(source_path, "rb") as source, open(target_path, "wb") as target:
        with gzip.GzipFile(filename="snapshots.json", fileobj=target, mode="wb", mtime=0) as packed:
            shutil.copyfileobj(source, packed)


def read_labels(file_name):
    """Read a label sheet from scale/labels/. Returns {sheet id: row} for the labelled rows."""
    path = os.path.join(RELEASE_DIR, "scale", "labels", file_name)
    with open(path, encoding="utf-8-sig") as handle:
        return {
            row["sheet_id"]: row
            for row in csv.DictReader(handle)
            if row.get("label", "").strip()
        }


def label_and_error(sheet, sheet_id):
    """The (label, error type) a pass gave to one sheet, or (None, None) if it gave none."""
    if sheet_id not in sheet:
        return None, None
    row = sheet[sheet_id]
    return row["label"].strip().lower(), row["error_type"].strip() or None


def read_grok_scores(study_dir):
    """Grok's two scores per pair, from the study folder's Grok replies, as {pair id: {g1, gf}}.

    Only replies of variant v1 count. g1 is the coarse score. gf is the fine score where the
    reply has one, else the coarse score (the same rule as scale/run_grok.py).
    """
    import guards

    scores = {}
    path = os.path.join(study_dir, HELD_BACK_PATH)
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if record and record["reply"] and record["variant"] == "v1":
                coarse = guards.llm_score(record["reply"])[0]
                fine = record["fine"] if record.get("fine") is not None else coarse
                scores[record["pair"]] = {"g1": coarse, "gf": fine}
    return scores


def build_record(pair, sheet_id, detector_scores, grok_scores, passes):
    """One line of data/pairs.jsonl.

    The reference label is the adjudicated label where passes A and B disagree, else the label
    both gave (the rule of scale/score_scale.py).
    """
    label_a, error_a = label_and_error(passes["A"], sheet_id)
    label_b, error_b = label_and_error(passes["B"], sheet_id)
    label_adj, error_adj = label_and_error(passes["adjudicated"], sheet_id)
    label_f, error_f = label_and_error(passes["F"], sheet_id)

    if label_adj is not None:
        reference_label, reference_error = label_adj, error_adj
    else:
        reference_label, reference_error = label_a, error_a
    assert reference_label is not None and (label_adj is not None or label_a == label_b), \
        pair["pair"]

    no_grok = {"g1": None, "gf": None}
    return {
        **{key: value for key, value in pair.items() if key != "snap_ok"},
        "sheet_id": sheet_id,
        "label": reference_label,
        "error_type": reference_error,
        "pass_a": {"label": label_a, "error_type": error_a},
        "pass_b": {"label": label_b, "error_type": error_b},
        "adjudicated": (
            {"label": label_adj, "error_type": error_adj} if label_adj is not None else None
        ),
        "relabel_f": {"label": label_f, "error_type": error_f} if label_f is not None else None,
        "detectors": {**detector_scores[pair["pair"]], **grok_scores.get(pair["pair"], no_grok)},
    }


def write_pairs_jsonl(pairs, study_dir):
    """Write data/pairs.jsonl, one record per pair that has both snapshots. Returns the count."""
    # guards.py is the module the study's own code imports, so the same scoring function is used.
    sys.path[:0] = [os.path.join(RELEASE_DIR, "scripts")]

    scale_dir = os.path.join(RELEASE_DIR, "out", "scale")
    with open(os.path.join(scale_dir, "guards.json"), encoding="utf-8") as handle:
        detector_scores = json.load(handle)
    with open(os.path.join(scale_dir, "blind_key.json"), encoding="utf-8") as handle:
        blind_key = json.load(handle)  # sheet id -> pair id
    sheet_of_pair = {pair_id: sheet_id for sheet_id, pair_id in blind_key.items()}

    passes = {
        "A": read_labels("annotator_A.csv"),
        "B": read_labels("annotator_B.csv"),
        "adjudicated": read_labels("adjudicated.csv"),
        "F": read_labels("annotator_F.csv"),
    }
    grok_scores = read_grok_scores(study_dir)

    count = 0
    os.makedirs(os.path.join(RELEASE_DIR, "data"), exist_ok=True)
    with open(os.path.join(RELEASE_DIR, "data", "pairs.jsonl"), "w", encoding="utf-8",
              newline="\n") as handle:
        for pair in pairs:
            if not pair.get("snap_ok"):
                continue
            record = build_record(pair, sheet_of_pair[pair["pair"]], detector_scores,
                                  grok_scores, passes)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count


def json_strings(value):
    """Yield every string in a parsed JSON value: string values and dictionary keys."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from json_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from json_strings(item)


def names_in_file(path, file_name, names):
    """The user names that occur as a whole string in one .json, .jsonl or .csv file."""
    if file_name.endswith(".json"):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        if file_name == "caches.json":
            # Its "labels" map holds Wikidata item labels, which may equal a user name.
            document = {key: value for key, value in document.items() if key != "labels"}
        return names & set(json_strings(document))

    if file_name.endswith(".jsonl"):
        found = set()
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    found |= names & set(json_strings(json.loads(line)))
                except ValueError:
                    pass  # a line that is not JSON holds no whole-string name
        return found

    if file_name.endswith(".csv"):
        with open(path, encoding="utf-8-sig") as handle:
            cells = {cell.strip() for row in csv.reader(handle) for cell in row}
        return names & cells

    return set()


def leak_check(user_codes):
    """Find user names that survive in a data file of this repository.

    A name counts only as a whole JSON string value or key, or as a whole CSV cell.
    Returns a list of (file, up to five names, number of names).
    """
    names = set(user_codes)
    hits = []
    for folder, _, file_names in os.walk(RELEASE_DIR):
        if os.sep + ".git" in folder or os.sep + "private" in folder:
            continue
        for file_name in file_names:
            path = os.path.join(folder, file_name)
            found = names_in_file(path, file_name, names)
            if found:
                hits.append((os.path.relpath(path, RELEASE_DIR), sorted(found)[:5], len(found)))
    return hits


def main():
    study_dir = sys.argv[1]
    if len(sys.argv) > 2:
        map_path = sys.argv[2]
    else:
        map_path = os.path.join(RELEASE_DIR, "private", "user_map.json")

    copy_study_files(study_dir)
    pairs, user_codes = pseudonymise(study_dir, map_path)
    pack_snapshots(study_dir)
    print({"pairs": len(pairs), "users": len(user_codes),
           "records_in_pairs_jsonl": write_pairs_jsonl(pairs, study_dir)})

    hits = leak_check(user_codes)
    for hit in hits:
        print("NAME LEFT:", hit)
    held_back_copy = os.path.exists(os.path.join(RELEASE_DIR, HELD_BACK_PATH))
    if held_back_copy:
        print("HELD-BACK FILE IN THIS REPOSITORY:", HELD_BACK_PATH)
    sys.exit(1 if hits or held_back_copy else 0)


if __name__ == "__main__":
    main()
