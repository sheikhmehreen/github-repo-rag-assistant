"""Poll a URL until it returns HTTP 200."""

from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request


def wait_for_ok(url: str, timeout: float, interval: float = 2.0) -> str:
    deadline = time.monotonic() + timeout
    last = "no attempt made"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                body = resp.read().decode("utf-8", "replace")
                if resp.status == 200:
                    return body
                last = f"HTTP {resp.status}"
        except (urllib.error.URLError, OSError) as exc:
            last = repr(exc)
        time.sleep(interval)
    raise TimeoutError(f"{url} was not healthy after {timeout:.0f}s (last result: {last})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)
    try:
        body = wait_for_ok(args.url, args.timeout)
    except TimeoutError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {args.url} -> {body[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
