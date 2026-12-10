# GitHub Repo RAG Assistant

A work-in-progress Retrieval-Augmented Generation (RAG) application for asking questions about public GitHub repositories. The planned experience is to return answers grounded in repository files, with citations.

## Current project layout

```text
github-repo-rag-assistant/
├── backend/
│   ├── app/                    # Python FastAPI application
│   │   ├── api/                # HTTP routes and error responses
│   │   ├── core/               # Settings, exceptions, and logging
│   │   ├── database/           # Reserved for database code
│   │   ├── generation/         # Reserved for LLM response code
│   │   ├── ingestion/          # Repository input and ingestion code
│   │   ├── retrieval/          # Reserved for search and context retrieval
│   │   └── main.py             # FastAPI application setup
│   └── tests/                  # Tests grouped to match backend/app
│       ├── api/
│       ├── core/
│       └── ingestion/
├── docs/                       # Project documentation
├── frontend/                   # Next.js, TypeScript, and Tailwind web app
├── .github/workflows/          # Continuous integration
├── .env.example                # Safe template for local configuration
├── docker-compose.yml          # Container orchestration configuration
├── Dockerfile                  # Container build configuration
└── README.md
```

## Where to put files

- Put Python application code in `backend/app/`, inside the folder for its responsibility. For example, GitHub URL validation belongs in `backend/app/ingestion/`.
- Put backend tests in `backend/tests/`, mirroring the application folders. For example, ingestion tests belong in `backend/tests/ingestion/`.
- Put browser UI code in `frontend/` and project guides in `docs/`.
- Keep real credentials and local settings in the root `.env` file. It is ignored by Git. Update `.env.example` with variable names and safe example values only.
- Cache folders, virtual environments, and generated data are local artifacts; do not place application source code in them.

## Planned stack

- Backend: Python 3.12 and FastAPI
- Retrieval: Sentence Transformers and ChromaDB
- Storage: SQLite
- LLM: Ollama, with a provider-agnostic design
- Frontend: Next.js, TypeScript, and Tailwind CSS
- Tooling: Docker and GitHub Actions

## Status

Stage 2 implements GitHub repository URL validation, metadata lookup, commit-pinned bounded archive download, safe extraction, and filtering and reading of repository text files. Epic 3 adds language-aware chunking and a local Chroma index. Epic 4 adds normalized embeddings, a concurrency-safe vector-store interface, SQLite repository deduplication, and a failure-safe ingestion pipeline. The FastAPI backend exposes repository ingestion and question-answering endpoints; the Next.js frontend is in `frontend/`.

## Frontend (Epic 8)

The frontend lets you submit a public GitHub repository, follow its indexing status, retry failed indexing, and ask questions about repositories that are ready. Answers render safe Markdown and show citations linked to the indexed commit and source lines. The browser stores only the current repository ID in local storage.

Start the backend from `backend/`:

```powershell
uvicorn app.main:app --reload --port 8000
```

In a second terminal, start the frontend:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Docker Compose exposes the backend at `http://localhost:18000`; direct local backend processes commonly use `http://localhost:8000`. Set `NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local` when the backend is hosted elsewhere. The backend must allow the frontend's origin in `CORS_ORIGINS` (the default is `http://localhost:3000`).

Before deploying, set `NEXT_PUBLIC_API_BASE_URL` to the publicly reachable HTTPS backend URL in the frontend hosting provider and add the deployed frontend origin to the backend's `CORS_ORIGINS`. Never put backend secrets in `NEXT_PUBLIC_*` variables. For Vercel, import the repository, set the project root to `frontend`, and configure the API URL in Project Settings → Environment Variables. Deployments use the `npm run build` script.

Frontend checks, run from `frontend/`:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```

### Epic 3 (chunking and vector indexing)

Install the CPU build of PyTorch first, then the dependencies in the root `requirements.txt`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
```

Use Python 3.12 for this environment, as required by the planned backend stack.

The embedding model downloads from Hugging Face on first use. Chunk settings and the Chroma persistence path can be adjusted with `CHUNK_SIZE`, `CHUNK_OVERLAP`, `EMBEDDING_MODEL_NAME`, `RETRIEVAL_TOP_K`, `CHROMA_PERSIST_DIR`, and `MAX_CHUNKS_PER_REPO` in `.env`. To index a local folder and inspect results, run from the repository root:

```powershell
python -m scripts.smoke_index . "where are the application settings loaded"
```

### Epic 4 (repository ingestion pipeline)

The pipeline validates a public repository URL, checks metadata and size limits, claims a deduplicated SQLite job, then downloads and safely extracts the commit archive. It filters and reads files, chunks and embeds them in batches, writes a per-repository cosine index, and records success or failure. Temporary files are cleaned up on every run. Paths and limits are configurable with `EMBEDDING_BATCH_SIZE`, `SQLITE_PATH`, `INGESTION_TIMEOUT_SECONDS`, `INGESTION_MAX_REPO_SIZE_KB`, `INGESTION_MAX_CHUNKS`, and `INGESTION_TEMP_DIR`.

Run the real-repository retrieval milestone from the repository root (it contacts GitHub and downloads the configured public repositories):

```powershell
python -m scripts.milestone1 | Tee-Object -FilePath milestone1-output.txt
```

Review the top five results for each question and record counts, timing, and one good and one weak result per repository in `docs/milestone1-notes.md`.

## Repository ingestion (Stage 2)

The MVP accepts repository-root URLs in these forms:

- `https://github.com/<owner>/<repo>`
- `https://github.com/<owner>/<repo>/`
- `https://github.com/<owner>/<repo>.git`

Branch and tree URLs, non-HTTPS URLs, other hosts, query strings, and fragments are rejected. Repository downloads are pinned to the commit SHA returned by GitHub.

Default ingestion limits are 51,200 KB per repository, 52,428,800 archive bytes, 209,715,200 extracted bytes, 2,000 regular files, 1,048,576 bytes per file, and a 100:1 compression ratio. API requests time out after 15 seconds and archive downloads have a 60-second overall deadline. These values are configurable through the matching `Settings` fields and environment variables.

The filter prunes `.git`, `node_modules`, virtual environments, build output, and other generated directories. It excludes lockfiles, minified or generated files, unsupported extensions, and sensitive files such as `.env`, private keys, certificates, credential JSON, and `secrets.*`. `.env.example` and `.env.sample` are allowed. Binary, non-UTF-8, empty, unreadable, and oversized files are skipped rather than added to the indexed file list.

The default pytest run excludes network tests. To opt in to the live test against the small public `octocat/Hello-World` repository, run this from `backend/`:

```powershell
python -m pytest -m integration tests/ingestion/test_live_integration.py
```

This test requires internet access and uses GitHub's unauthenticated API. Keep it excluded from CI and the default test run.
# GitHub Repo RAG Assistant

Paste a public GitHub repository URL, let the app index it, then ask questions about the code and documentation. Answers include file and line citations, and the app returns a not-found response instead of inventing an answer.

[![CI](https://github.com/sheikhmehreen/github-repo-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/sheikhmehreen/github-repo-rag-assistant/actions/workflows/ci.yml)

- Live demo: Add the Vercel production URL here
- API docs: Add the backend `/docs` URL here
- 90-second walkthrough: Add the demo GIF or video URL here

> Deployment is pending host credentials and a public Vercel URL.

## What it does

1. Validates a public GitHub repository URL.
2. Reads repository metadata and downloads the archive with extraction limits.
3. Filters and chunks source files, creates MiniLM embeddings, and stores a per-repository ChromaDB collection.
4. Retrieves relevant chunks and asks the configured LLM to answer only from that context.
5. Returns citations or a not-found answer when the repository does not contain the answer.

## Architecture

```mermaid
flowchart LR
  U[User browser] --> FE[Next.js frontend on Vercel]
  FE -->|HTTPS JSON| API[FastAPI container]
  subgraph Host[Docker host]
    API --> JOB[Background ingestion]
    JOB --> GH[(GitHub API and archive)]
    JOB --> EMB[MiniLM embeddings on CPU]
    EMB --> CH[(ChromaDB)]
    API --> RET[LangChain retrieval]
    RET --> CH
    API --> DB[(SQLite records)]
  end
  RET --> LLM[Hosted or local LLM]
  GHA[GitHub Actions CI and CD] -->|push image| GHCR[GHCR]
  GHCR -->|deploy hook| Host
```

## Tech stack

| Area | Choice |
|---|---|
| Language and API | Python 3.12, FastAPI, Pydantic |
| RAG | LangChain, sentence-transformers MiniLM-L6-v2 |
| Vector store | ChromaDB |
| Records | SQLite |
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Delivery | Docker, GitHub Actions, GHCR, Vercel |

## Run locally

```powershell
Copy-Item .env.example .env
docker compose up --build
curl.exe http://localhost:8000/health
```

When using Docker Compose with Ollama running on the Windows host, Compose connects the backend to Ollama at `http://host.docker.internal:11434`. Keep Ollama running on the host; `localhost` inside the backend container refers to that container, not Windows.

Frontend:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Backend without Docker:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r ..\requirements.txt -r ..\requirements-dev.txt fastapi uvicorn pydantic-settings
uvicorn app.main:app --reload
```

## Configuration

| Variable | Purpose | Secret |
|---|---|---|
| `GITHUB_TOKEN` | Raises the GitHub API rate limit | yes |
| `HOSTED_LLM_API_KEY` | Hosted LLM key | yes |
| `CORS_ORIGINS` | Allowed frontend origins | no |
| `DATA_DIR`, `CHROMA_PERSIST_DIR`, `SQLITE_PATH`, `INGESTION_TEMP_DIR` | Container state paths | no |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend backend URL | no |

## Limits

- Maximum repository size: 51,200 KB
- Maximum archive: 52,428,800 bytes
- Maximum extracted bytes: 209,715,200
- Maximum files: 2,000
- Maximum file size: 1,048,576 bytes
- Ingestion deadline: 300 seconds
- Maximum question length: 1,000 characters
- Public repositories only

## Security and quality

- Archive extraction rejects unsafe paths and enforces size limits.
- The container runs as UID 10001 and excludes `.env` and local data.
- CORS is explicit and API rate limits are enabled.
- Pull requests run Ruff, pytest, frontend lint/build, Docker smoke testing, and dependency scanning.
- Dependabot monitors pip, Docker, npm, and GitHub Actions dependencies.

## Testing

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check . ..\scripts
```

The live test harness is in `scripts/live_test.py`; the report template is at [docs/LIVE_TEST.md](docs/LIVE_TEST.md).

## CI/CD

Pull requests are checked before merge. A merge to `main` builds and publishes `latest` and `sha-<7 chars>` images to GHCR, calls the configured host deploy hook, and performs a live health check. Vercel deploys the frontend. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/adr/0001-backend-hosting.md](docs/adr/0001-backend-hosting.md).

## License

MIT
