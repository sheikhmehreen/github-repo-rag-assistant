"""Check that every answer in an evaluation report follows the templates."""

from __future__ import annotations

import json
import sys
from pathlib import Path

NOT_FOUND = "Not found in the repo."
NARROW_HINT = "Try a narrower question that names a file, function or feature."
PARTS = ("**Answer:**", "**Steps:**", "**Files used:**")


def main(path: str) -> int:
    results = json.loads(Path(path).read_text(encoding="utf-8"))["results"]
    rows = [row for row in results if not row["error"]]
    refusals = [row for row in rows if row["answer"].startswith(NOT_FOUND)]
    answered = [row for row in rows if not row["answer"].startswith(NOT_FOUND)]
    problems = 0
    for row in refusals:
        if NARROW_HINT not in row["answer"]:
            problems += 1
            print(f"{row['id']}: not-found reply has no narrower-question hint")
    good = 0
    for row in answered:
        missing = [part for part in PARTS if part not in row["answer"]]
        if missing:
            problems += 1
            print(f"{row['id']}: missing {', '.join(missing)}")
        else:
            good += 1
        if not row["answerable"]:
            print(f"{row['id']}: unanswerable but answered, read it by hand")
    listed = sum("**Closest files:**" in row["answer"] for row in refusals)
    print(f"{good}/{len(answered)} answers follow the template")
    print(f"{len(refusals)} not-found replies, {listed} list closest files")
    print(f"errors: {len(results) - len(rows)}, format problems: {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
