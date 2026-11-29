# Deployment runbook

## Architecture

- Frontend: Next.js on Vercel.
- Backend: Docker image built by GitHub Actions and published to GHCR.
- The production environment deploy hook is called by `scripts/trigger_deploy.py`.
- `DEPLOY_PROVIDER` selects `northflank`, `render`, or `none`.

## Settings

| Setting | Location | Secret |
|---|---|---|
| `DEPLOY_HOOK_URL` | GitHub environment `production` | yes |
| `DEPLOY_PROVIDER`, `BACKEND_PUBLIC_URL` | GitHub environment `production` | no |
| `GITHUB_TOKEN`, `HOSTED_LLM_API_KEY` | Host runtime | yes |
| `CORS_ORIGINS`, `APP_ENV`, `LOG_LEVEL` | Host runtime | no |
| `NEXT_PUBLIC_API_BASE_URL` | Vercel project | no |

Never put a secret in a variable exposed to Next.js.

## Index persistence

All state lives under `/data`: ChromaDB under `/data/chroma`, SQLite at `/data/sqlite/repos.db`, and temporary files under `/data/tmp`.

Run one backend instance with the persistent `/data` volume. The current SQLite index and in-memory rate limiter are single-instance; do not scale horizontally. On startup, unfinished API ingestion jobs are returned to the queue. Uvicorn does not trust forwarded client-address headers, so requests arriving through the host proxy share its rate-limit bucket.

| Host setup | Restart/redeploy |
|---|---|
| Persistent volume at `/data` | State survives |
| Ephemeral disk | State is wiped |
| Local Docker Compose named volume | State survives `down`; `down -v` deletes it |

## Rollback

Redeploy an older `sha-<7 chars>` image tag, or revert the commit and let CD rebuild.

## Provider setup

### Northflank

Use an external registry deployment with `ghcr.io/sheikhmehreen/github-repo-rag-backend:latest`, expose port 8000, attach `/data`, and enable an HTTP `/health` check. Create a release flow that accepts `image_tag` and copy its webhook URL.

### Render

Create a Docker image web service from the GHCR URL, set `/health` as the health check, disable automatic redeploys, and copy the deploy hook URL. Free instances sleep and have ephemeral storage.
