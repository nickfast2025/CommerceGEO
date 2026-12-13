"""Summarize the two released E-GEO FAQ ranking files without exporting their rows."""

import argparse
import ast
import csv
import hashlib
import io
import json
from pathlib import Path
from typing import NamedTuple


JUDGES = ("DeepSeek", "GPT-5")
CANDIDATES = set(range(1, 11))


class Record(NamedTuple):
    target: int
    rewrite: str
    before: int
    after: int


def position(text, target):
    try:
        data = ast.literal_eval(text)
    except (SyntaxError, ValueError, RecursionError):
        return None
    order = data.get("ranking") if isinstance(data, dict) else None
    if not isinstance(order, list) or len(order) != len(CANDIDATES):
        return None
    if not all(type(n) is int for n in order) or set(order) != CANDIDATES:
        return None
    return order.index(target) + 1


def read_judge(path):
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    required = {"query_id", "rand_idx", "optimized_product", "initial_ranking", "optimized_ranking"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Input lacks required E-GEO ranking columns")
    seen, records = set(), {}
    for row in reader:
        qid = (row["query_id"] or "").strip()
        if not qid or qid in seen:
            raise ValueError("Expected one nonempty query_id per row per judge")
        seen.add(qid)
        rewrite = row["optimized_product"]
        if not rewrite or not rewrite.strip():
            continue
        try:
            target = int(row["rand_idx"]) + 1
        except (TypeError, ValueError):
            continue
        if target not in CANDIDATES:
            continue
        before = position(row["initial_ranking"], target)
        after = position(row["optimized_ranking"], target)
        if before is not None and after is not None:
            records[qid] = Record(target, rewrite, before, after)
    return records, {"rows": len(seen), "valid_rows": len(records),
                     "sha256": hashlib.sha256(raw).hexdigest()}


def analyze(directory):
    directory = Path(directory)
    records, inputs = {}, {}
    for name in JUDGES:
        records[name], inputs[name] = read_judge(directory / name / "test_results.csv")
    left, right = (records[name] for name in JUDGES)
    shared = left.keys() & right.keys()
    paired = {q for q in shared if left[q].target == right[q].target
              and left[q].rewrite == right[q].rewrite}
    if not paired:
        raise ValueError("No valid paired queries with identical targets and rewrites")
    top_k = {}
    for k in (1, 3, 5):
        per_judge, entries, exits = {}, [], []
        for name, rows in records.items():
            before = {q for q in paired if rows[q].before <= k}
            after = {q for q in paired if rows[q].after <= k}
            entered, exited = after - before, before - after
            per_judge[name] = {
                "before": len(before), "after": len(after),
                "entered": len(entered), "exited": len(exited),
                "net_pp": (len(after) - len(before)) * 100 / len(paired),
            }
            entries.append(entered)
            exits.append(exited)
        top_k[str(k)] = {
            "judges": per_judge,
            "opposite_transitions": len((entries[0] & exits[1]) | (entries[1] & exits[0])),
            "both_entered": len(entries[0] & entries[1]),
            "both_exited": len(exits[0] & exits[1]),
        }
    return {"source": "E-GEO / INITIAL_PROMPT_RESULTS / FAQ", "inputs": inputs,
            "common_queries": len(paired), "target_or_rewrite_mismatches": len(shared - paired),
            "top_k": top_k}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="FAQ directory with both judge subdirectories")
    parser.add_argument("--out", type=Path, help="write aggregate JSON to this .json file")
    args = parser.parse_args()
    if args.out and args.out.suffix.lower() != ".json":
        parser.error("--out must name a .json file")
    try:
        text = json.dumps(analyze(args.directory), indent=2) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8", newline="\n")
        else:
            print(text, end="")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
