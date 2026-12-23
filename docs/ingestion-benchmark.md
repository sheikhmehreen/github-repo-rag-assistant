# Ingestion benchmark (v0.2)

Run on 2026-12-23: Windows 10, 8 logical CPUs, CPU-only embedding, backend memory limit at the Compose default (1 GB).
The benchmark config raises the ingestion timeout from 300 s to 3600 s.

| Repo | Status | Files kept | Chunks | Download s | Processing s | Chunking s | Embedding s | Insertion s | Total s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pallets/click | ready | 169 | 3095 | 2.3 | 0.3 | 12.9 | 171.6 | 19.5 | 206.7 |
| scrapy/scrapy | ready | 663 | 11840 | 3.5 | 1.1 | 52.1 | 750.8 | 76.8 | 884.3 |
| TheAlgorithms/Java | ready | 1699 | 11793 | 3.6 | 3.3 | 39.6 | 735.3 | 89.4 | 871.2 |
| psf/requests | rejected | - | - | 3.7 | 0.1 | - | - | - | 3.8 |

## Findings
- Embedding takes about 83 to 85% of pipeline time in the completed runs.
- scrapy and TheAlgorithms/Java exceed the default 300 s timeout. click fits within it.
- psf/requests was rejected because one file (ext/requests-logo.ai, 2.1 MB) exceeds the 1 MiB per-file archive limit. One large file rejects the whole repository.
- TheAlgorithms/Python was not run: it has 3 files over the same limit.
- Each completed repo was timed once, on one machine.
- The benchmark config raised the ingestion timeout from 300 s to 3600 s.
