"""Count files in public GitHub repositories through the Git Trees API."""

from __future__ import annotations

import os
import sys

import httpx

API = "https://api.github.com"


def count_files(client: httpx.Client, slug: str) -> tuple[int, float, bool]:
    response = client.get(f"/repos/{slug}")
    response.raise_for_status()
    branch = response.json()["default_branch"]
    response = client.get(
        f"/repos/{slug}/git/trees/{branch}", params={"recursive": "1"}
    )
    response.raise_for_status()
    data = response.json()
    blobs = [entry for entry in data["tree"] if entry["type"] == "blob"]
    size_mb = sum(entry.get("size", 0) for entry in blobs) / 1_000_000
    return len(blobs), size_mb, bool(data.get("truncated"))


def main(slugs: list[str]) -> int:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url=API, headers=headers, timeout=30) as client:
        for slug in slugs:
            try:
                count, size, truncated = count_files(client, slug)
            except httpx.HTTPError as exc:
                print(f"{slug}: error: {exc}")
                continue
            suffix = " (tree truncated; actual count is higher)" if truncated else ""
            print(f"{slug}: {count} files, {size:.1f} MB{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
