"""Opt-in, per-ingestion stage timings for local benchmarks."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ENV_VAR = "BENCH_TIMINGS_FILE"


class StageRecorder:
    """Accumulate elapsed time and counts, writing only when explicitly enabled."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.stages: dict[str, float] = {}
        self.counts: dict[str, int] = {}

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.stages[name] = (
                self.stages.get(name, 0.0) + time.perf_counter() - started
            )

    def count(self, name: str, value: int) -> None:
        self.counts[name] = value

    def flush(self) -> None:
        target = os.environ.get(ENV_VAR)
        if not target:
            return
        record = {
            "label": self.label,
            "stages": {
                name: round(seconds, 4) for name, seconds in self.stages.items()
            },
            "counts": self.counts,
            "total_s": round(sum(self.stages.values()), 4),
        }
        path = Path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
        except OSError:
            # Benchmark output must never change the ingestion result.
            return
