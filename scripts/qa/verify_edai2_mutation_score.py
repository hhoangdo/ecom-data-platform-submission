"""Fail closed when mutmut statuses cannot prove the required score."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from fnmatch import fnmatchcase
from pathlib import Path


STATUSES = {"killed", "survived", "timeout", "suspicious", "untested"}


def _statuses(text: str) -> list[str]:
    values = [
        "untested" if value == "no tests" else value
        for value in (line.strip().rsplit(": ", 1)[-1].lower() for line in text.splitlines() if line.strip())
    ]
    unknown = [value for value in values if value not in STATUSES]
    if unknown:
        raise ValueError(f"unknown/unclassified statuses: {', '.join(unknown)}")
    return values


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-file", type=Path)
    parser.add_argument("--scope", type=Path)
    parser.add_argument("--min-exclusive", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.results_file is None:
        completed = subprocess.run(["mutmut", "results", "--all", "true"], check=False, capture_output=True, text=True)
        if completed.returncode:
            print(completed.stderr, file=sys.stderr, end="")
            return completed.returncode
        raw = completed.stdout
    else:
        raw = args.results_file.read_text(encoding="utf-8")
    selected_ids, omitted_ids = [], []
    scope = None
    try:
        if args.scope:
            scope = json.loads(args.scope.read_text(encoding="utf-8"))
            patterns = scope["mutation_patterns"]
            if not patterns or not all(isinstance(pattern, str) and pattern for pattern in patterns):
                raise ValueError("mutation scope has no predeclared targets")
            selected = []
            seen = set()
            for line in filter(str.strip, raw.splitlines()):
                mutant, separator, _ = line.strip().rpartition(": ")
                if not separator or not mutant or mutant in seen:
                    raise ValueError(f"malformed or duplicate native mutant: {line}")
                seen.add(mutant)
                if any(fnmatchcase(mutant, pattern) for pattern in patterns):
                    selected.append(line)
                    selected_ids.append(mutant)
                else:
                    omitted_ids.append(mutant)
            raw = "\n".join(selected)
        statuses = _statuses(raw)
    except (OSError, KeyError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    counts = Counter(statuses)
    denominator = sum(counts[status] for status in STATUSES)
    if denominator == 0:
        print("mutation result has no classified mutants", file=sys.stderr)
        return 1
    score = counts["killed"] / denominator
    payload = {"counts": {status: counts[status] for status in sorted(STATUSES)}, "denominator": denominator, "score": score, "min_exclusive": args.min_exclusive, "passed": score > args.min_exclusive}
    if scope is not None:
        payload.update({"scope_hashes": scope["hashes"], "selected_ids": selected_ids, "unselected_ids": omitted_ids,
                        "targets_without_native_mutants": [pattern for pattern in patterns
                        if not any(fnmatchcase(mutant, pattern) for mutant in selected_ids)]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not payload["passed"]:
        print(f"mutation score {score:.6f} is not strictly greater than {args.min_exclusive}", file=sys.stderr)
        return 1
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
