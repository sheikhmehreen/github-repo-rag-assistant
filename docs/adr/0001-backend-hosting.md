# ADR 0001: Backend hosting

- Status: accepted
- Date: 2026-11-29

## Context

The backend is a FastAPI container. It ingests public GitHub repositories in background tasks, embeds chunks with `sentence-transformers/all-MiniLM-L6-v2` on CPU, and stores ChromaDB and SQLite state under `/data`. It needs a Docker-capable host with roughly 1 GB RAM, persistent `/data` storage, no mandatory idle shutdown, and no mandatory card.

Measured on 2026-11-29:

- Idle memory: approximately 379 MB.
- Memory while starting under a 512 MB limit: approximately 25 MB immediately after recreation.
- OOMKilled under a 512 MB limit: no.
- Flask ingestion peak was not measured with live public ingestion in this workspace.

## Options considered

Northflank Sandbox, Render free, Koyeb free, Oracle Cloud Always Free, Google Cloud Run, Railway, Fly.io, and Hugging Face Docker Spaces were considered. Free-tier terms change and must be rechecked before deployment.

## Decision

- Primary: Northflank Sandbox, subject to dashboard confirmation that a 1 GB service and `/data` volume fit within the displayed Sandbox credit.
- Fallback: Render free web service if the 512 MB memory test passes. It sleeps after 15 minutes and has ephemeral storage.
- Rejected: Hugging Face Docker Spaces, Google Cloud Run, Railway, and Fly.io for the reasons documented by their current pricing terms.

## Consequences

- The image is published to GHCR, keeping the provider replaceable.
- Switching providers requires changing `DEPLOY_PROVIDER` and `DEPLOY_HOOK_URL`.
- Index persistence depends on the host volume.

## Review triggers

- The provider changes its free tier.
- Peak memory exceeds the selected plan.
- Horizontal scaling becomes necessary.
