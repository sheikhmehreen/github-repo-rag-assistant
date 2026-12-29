# GitHub Repo RAG Assistant

Paste a public GitHub repository URL, let the app index it, then ask questions about its code and documentation. Answers cite files and lines, and the app is designed to say "not found" when the repository does not contain the answer.

[![CI](https://github.com/sheikhmehreen/github-repo-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/sheikhmehreen/github-repo-rag-assistant/actions/workflows/ci.yml)

Version 0.2.1 runs locally. Demo: **not deployed**.

## How it works

1. Validates the repository URL and reads its metadata.
2. Downloads a commit-pinned archive and extracts it within safety limits.
3. Filters and chunks text files, embeds them with MiniLM and stores them in ChromaDB.
4. Retrieves relevant chunks and asks the configured LLM to answer from them.
5. Returns the answer with citations, or a not-found response.

Stack: Python 3.12, FastAPI, sentence-transformers, ChromaDB, SQLite, Next.js, TypeScript, Tailwind CSS, Docker.

## Architecture

```mermaid
flowchart LR
  U[Browser] --> FE[Next.js frontend]
  FE --> API[FastAPI backend]
  API --> ING[Background ingestion]
  ING --> GH[GitHub API and archive]
  ING --> EMB[MiniLM embeddings]
  EMB --> CH[(ChromaDB)]
  API --> RET[Retrieval]
  RET --> CH
  RET --> LLM[Ollama or hosted LLM]
  API --> DB[(SQLite)]
```

## Run locally

```powershell
Copy-Item .env.example .env
# In .env, set BACKEND_PORT=18000 to match the frontend default
docker compose up --build
```

Frontend: http://localhost:3000. Backend health: http://localhost:18000/health.

The default LLM is Ollama on the host (`llama3.2`), so keep Ollama running. To use a hosted model, set `LLM_PROVIDER=hosted`, `HOSTED_LLM_API_KEY` and `HOSTED_LLM_MODEL` in `.env`. Never commit `.env`.

## Limits

| Limit | Default |
|---|---|
| Repository size (GitHub's reported size) | 51,200 KB |
| Archive / extracted size | 52,428,800 / 209,715,200 bytes |
| Files | 2,000 |
| Size per file in the archive | 1,048,576 bytes |
| Chunks per repository | 20,000 |
| Ingestion timeout | 300 s |

Only public repositories are supported.

## Results

- Evaluation set: 24/25 (96%), hosted model.
- Holdout set: 7/10 (70%), below the 80% target.
- Details: [v0.1 vs v0.2](docs/v0.1-vs-v0.2.md), [ingestion benchmark](docs/ingestion-benchmark.md), [vector store comparison](docs/vector-store-comparison.md).

## Known limitations

- There is no public demo deployment yet.
- One file over 1 MiB rejects the whole repository, even an image or logo.
- Larger repositories may exceed the 300 s default ingestion timeout.
- Retrieval can miss the chunk that holds the answer.
- Hosted-provider rate limits can still return HTTP 429 when the requested `Retry-After` wait exceeds the 20 s retry-wait limit.

## Tests

With the virtual environment at the repository root activated:

```powershell
cd backend
python -m pytest -q
ruff check . ..\scripts
```

Frontend, from `frontend/`: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

## License

MIT
