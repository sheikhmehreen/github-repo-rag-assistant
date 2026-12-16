"""Check that every answer in an evaluation report follows the template."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REFUSAL = "Not found in the repo."
PARTS = ("**Answer:**", "**Steps:**", "**Files used:**")


def main(path: str) -> int:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))["results"]
    answered = [r for r in rows if not r["error"] and r["answer"] != REFUSAL]
    bad = 0
    for row in answered:
        missing = [part for part in PARTS if part not in row["answer"]]
        if missing:
            bad += 1
            print(f"{row['id']}: missing {', '.join(missing)}")
        if not row["answerable"]:
            print(f"{row['id']}: unanswerable but answered, read it by hand")
    print(f"{len(answered) - bad}/{len(answered)} answers follow the template")
    print(f"errors: {sum(bool(r['error']) for r in rows)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
