# Vector store comparison (FR-31)

Same chunks and vectors, top 8, vector search only.

| Repo | Chunks | Store | Build s | Disk MB | Median search ms | Expected file found |
|---|---:|---|---:|---:|---:|---:|
| kennethreitz/records | 95 | ChromaDB | 0.27 | 1.14 | 10.86 | 5/5 |
| kennethreitz/records | 95 | FAISS | 0.94 | 0.20 | 0.10 | 5/5 |
| pallets/flask | 2375 | ChromaDB | 6.57 | 15.57 | 7.77 | 8/8 |
| pallets/flask | 2375 | FAISS | 0.08 | 5.18 | 0.37 | 8/8 |
| jlevy/the-art-of-command-line | 261 | ChromaDB | 0.49 | 1.89 | 7.28 | 6/6 |
| jlevy/the-art-of-command-line | 261 | FAISS | 0.01 | 0.51 | 0.11 | 6/6 |

ChromaDB returned 100% of the exact FAISS top 8.

Limits: one machine, three repos. Chroma time includes the app's collection check.
Build time for the first FAISS row includes the one-time import of faiss, and disk sizes are not like for like (the Chroma folder includes its SQLite files). Search was measured on at most 2,375 chunks.

Decision: Keep ChromaDB. On the 19 answerable questions it returned 100% of FAISS's exact top 8 and found the expected file in the same 19 of 19 cases. FAISS searched about 20 to 110 times faster (0.10 to 0.37 ms against 7.28 to 10.86 ms median), but that is a few milliseconds against a 0.8 s hosted answer time (50.9 s local, M1), so it does not change what the user waits for.