# Live test report

- Date: 2026-11-29
- Backend host and plan: Not yet deployed; Northflank Sandbox is the accepted candidate pending account and resource verification.
- Frontend: Not yet deployed to Vercel.
- Commit: Set to the deployment commit SHA after the CD workflow publishes the image.

## Automated run

The repeatable live test is implemented in `scripts/live_test.py`. It must be run against a real public URL before the live-test report can claim pass status.

## Local rehearsal

Run:

```powershell
docker compose up -d
python scripts/live_test.py --base-url http://localhost:8000 --only records
```

## Manual run checklist

Desktop and mobile verification must cover repository submission, status polling, citations, not-found answers, invalid URLs, deduplication, retry, CORS, and backend restart behavior.

## Free-tier behavior

- Sleeping behavior: depends on the selected host.
- Index persistence: determined by `/data` volume configuration.
- Peak memory: recorded in `docs/adr/0001-backend-hosting.md` after the container memory test.
