"""Call the backend host deploy hook."""

from __future__ import annotations

import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROVIDERS = ("none", "render", "northflank")


def build_request(
    provider: str | None, hook_url: str | None, image_tag: str | None
) -> tuple[str, str] | None:
    name = (provider or "none").strip().lower()
    if name not in PROVIDERS:
        raise ValueError(f"unknown DEPLOY_PROVIDER {name!r}; expected one of {PROVIDERS}")
    if name == "none":
        return None
    if not hook_url:
        raise ValueError("DEPLOY_HOOK_URL is empty")
    if name == "render" or not image_tag:
        return "POST", hook_url
    separator = "&" if "?" in hook_url else "?"
    query = urllib.parse.urlencode({"image_tag": image_tag})
    return "POST", f"{hook_url}{separator}{query}"


def call(method: str, url: str, attempts: int = 3, timeout: float = 30.0) -> int:
    last = "no attempt made"
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(url, data=b"", method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            if exc.code < 500:
                break
        except (urllib.error.URLError, OSError) as exc:
            last = type(exc).__name__
        time.sleep(2 * attempt)
    raise RuntimeError(f"deploy hook failed: {last}")


def main() -> int:
    provider = os.environ.get("DEPLOY_PROVIDER")
    hook_url = os.environ.get("DEPLOY_HOOK_URL")
    image_tag = os.environ.get("IMAGE_TAG")
    dry_run = "--dry-run" in sys.argv[1:]
    try:
        request = build_request(provider, hook_url, image_tag)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if request is None:
        print("DEPLOY_PROVIDER is none or empty: skipping the deploy hook.")
        return 0
    method, url = request
    host = urllib.parse.urlsplit(url).hostname
    if dry_run:
        print(f"DRY RUN: would {method} the {provider} hook on {host}")
        return 0
    try:
        status = call(method, url)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Deploy hook accepted by {host} (HTTP {status}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
