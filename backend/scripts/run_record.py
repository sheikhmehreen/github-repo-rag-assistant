"""Save the setup behind an evaluation run (FR-24). Run from backend/."""

import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings

OUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "baseline"


def commit_sha() -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return done.stdout.strip()


def collect() -> dict:
    s = get_settings()
    ollama = s.llm_provider == "ollama"
    return {
        "recorded_at": datetime.now(UTC).isoformat(),
        "commit_sha": commit_sha(),
        "model": s.ollama_model if ollama else s.hosted_llm_model,
        "provider": s.llm_provider,
        "chunk_size_chars": s.chunk_size,
        "chunk_overlap_chars": s.chunk_overlap,
        "top_k": s.retrieval_top_k,
        "hybrid_search": s.hybrid_search,
        "rerank_enabled": s.rerank_enabled,
        "rerank_model": s.rerank_model_name,
        "rerank_candidates": s.rerank_candidates,
        "max_prompt_chars": s.max_prompt_chars,
        "max_answer_length": s.llm_max_output_tokens,
        "threshold": s.retrieval_min_similarity,
        "llm_timeout_s": s.llm_timeout_seconds,
        "llm_max_retries": s.llm_max_retries,
        "ingestion_timeout_s": s.ingestion_timeout_seconds,
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "os": platform.platform(),
    }


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "latest"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"run-record-{name}.json"
    path.write_text(json.dumps(collect(), indent=2) + "\n", encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()
