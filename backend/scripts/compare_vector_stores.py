"""Compare ChromaDB and FAISS on the same chunks (FR-31). Run from backend/."""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

from app.database.models import INDEX_VERSION
from app.retrieval.embedding_service import EmbeddingService
from app.retrieval.vector_store import ChromaVectorStore, collection_name_for
from scripts.eval_lib import file_matches, load_eval_set
from scripts.faiss_store import FaissVectorStore

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "backend" / "tests" / "eval" / "questions.json"


def overlap(first: list[str], second: list[str]) -> float:
    """Share of the first result list that also appears in the second."""
    return len(set(first) & set(second)) / len(first) if first else 0.0


def ready_repos(sqlite_path: Path) -> dict[str, str]:
    """Map owner/name to the newest ready repo id at the current index version."""
    connection = sqlite3.connect(sqlite_path)
    try:
        rows = connection.execute(
            "SELECT owner, name, repo_id FROM repos "
            "WHERE status = 'ready' AND index_version = ? ORDER BY updated_at",
            (INDEX_VERSION,),
        ).fetchall()
    finally:
        connection.close()
    return {f"{owner}/{name}".lower(): repo_id for owner, name, repo_id in rows}


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def measure(store, collection, vectors, top_k, repeats):
    """Return the hits per question and the median search time in ms."""
    results, samples = [], []
    for vector in vectors:
        for _ in range(repeats):
            started = time.perf_counter()
            hits = store.search(collection, vector, top_k)
            samples.append((time.perf_counter() - started) * 1000)
        results.append(hits)
    return results, statistics.median(samples)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chroma-dir", type=Path, required=True)
    parser.add_argument("--sqlite", type=Path, required=True)
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "docs" / "vector-store-comparison.md"
    )
    args = parser.parse_args()
    if not args.sqlite.is_file() or not args.chroma_dir.is_dir():
        parser.error("data not found; copy it from the container first")

    import chromadb

    source = chromadb.PersistentClient(path=str(args.chroma_dir))
    eval_set = load_eval_set(QUESTIONS)
    repos = ready_repos(args.sqlite)
    embedder = EmbeddingService()
    embedder.warm_up()
    lines = [
        "# Vector store comparison (FR-31)",
        "",
        f"Same chunks and vectors, top {args.top_k}, vector search only.",
        "",
        "| Repo | Chunks | Store | Build s | Disk MB | Median search ms | Expected file found |",
        "|---|---:|---|---:|---:|---:|---:|",
    ]
    overlaps = []
    for slug in eval_set.repos:
        repo_id = repos.get(slug.lower())
        if repo_id is None:
            parser.error(f"{slug} is not ingested at index version {INDEX_VERSION}")
        name = collection_name_for(repo_id)
        data = source.get_collection(name).get(
            include=["documents", "metadatas", "embeddings"]
        )
        embeddings = [[float(x) for x in row] for row in data["embeddings"]]
        chunks = (data["ids"], data["documents"], embeddings, data["metadatas"])
        questions = [
            q for q in eval_set.questions if q.repo == slug and q.answerable
        ]
        vectors = [embedder.embed_query(q.question) for q in questions]
        work = Path(tempfile.mkdtemp(prefix="store-compare-"))
        found = {}
        try:
            for label in ("ChromaDB", "FAISS"):
                folder = work / label
                folder.mkdir()
                started = time.perf_counter()
                store = (
                    ChromaVectorStore(folder)
                    if label == "ChromaDB"
                    else FaissVectorStore()
                )
                store.add_chunks(name, *chunks)
                build = time.perf_counter() - started
                size = (
                    store.save(name, folder)
                    if label == "FAISS"
                    else folder_size(folder)
                )
                results, median_ms = measure(
                    store, name, vectors, args.top_k, args.repeats
                )
                found[label] = [[h.chunk_id for h in hits] for hits in results]
                hit_count = sum(
                    file_matches(
                        [h.metadata["file_path"] for h in hits], q.expected_files
                    )
                    for q, hits in zip(questions, results)
                )
                lines.append(
                    f"| {slug} | {len(data['ids'])} | {label} | {build:.2f} "
                    f"| {size / 1_000_000:.2f} | {median_ms:.2f} "
                    f"| {hit_count}/{len(questions)} |"
                )
        finally:
            shutil.rmtree(work, ignore_errors=True)
        overlaps += [
            overlap(exact, approx)
            for exact, approx in zip(found["FAISS"], found["ChromaDB"])
        ]
    lines += [
        "",
        f"ChromaDB returned {statistics.mean(overlaps):.0%} of the exact FAISS top {args.top_k}.",
        "",
        "Limits: one machine, three repos. Chroma time includes the app's collection check.",
        "",
        "Decision: (write one line: keep ChromaDB or change, and the number behind it)",
    ]
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
