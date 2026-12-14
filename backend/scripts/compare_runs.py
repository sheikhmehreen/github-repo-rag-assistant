"""Compare evaluation reports. Run from backend/."""

import json
import statistics
import sys
from pathlib import Path


def summarize_run(report: dict) -> dict:
    results = report["results"]
    return {
        "passed": f"{sum(r['passed'] for r in results)}/{len(results)}",
        "median_s": round(statistics.median(r["latency_s"] for r in results), 1),
        "errors": sum(bool(r["error"]) for r in results),
        "failed": [r["id"] for r in results if not r["passed"]],
    }


def main() -> None:
    for name in sys.argv[1:]:
        report = json.loads(Path(name).read_text(encoding="utf-8"))
        print(Path(name).name, summarize_run(report))


if __name__ == "__main__":
    main()
