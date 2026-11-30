import { afterEach, describe, expect, it, vi } from "vitest";
import {
  askQuestion,
  citationUrl,
  createRepository,
  normalizeRepoStatus,
  safeMarkdownUrl,
  validateGitHubUrl,
  type Repository,
  type Source,
} from "./api";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("validateGitHubUrl", () => {
  it("normalizes repository-root URLs and optional .git suffixes", () => {
    expect(validateGitHubUrl(" https://github.com/octo/cat.git/ ")).toBe(
      "https://github.com/octo/cat",
    );
  });

  it.each([
    "http://github.com/octo/cat",
    "https://github.com.evil.example/octo/cat",
    "https://github.com/octo",
    "https://github.com/octo/cat/tree/main",
    "https://github.com/octo/cat?tab=readme",
  ])("rejects unsupported URL %s", (value) => {
    expect(validateGitHubUrl(value)).toBeNull();
  });
});

describe("normalizeRepoStatus", () => {
  it("maps API and legacy in-progress values to supported states", () => {
    expect(normalizeRepoStatus("pending")).toBe("pending");
    expect(normalizeRepoStatus("running")).toBe("ingesting");
    expect(normalizeRepoStatus("complete")).toBe("ready");
    expect(normalizeRepoStatus("error")).toBe("failed");
  });
});

describe("citationUrl", () => {
  const repository: Repository = {
    repo_id: "repo-1",
    owner: "octo",
    name: "cat",
    status: "ready",
    commit_sha: "abc123",
    file_count: 2,
    chunk_count: 3,
    error: null,
  };
  const source: Source = {
    path: "src/a file.py",
    snippet: "print('hello')",
    start_line: 4,
    end_line: 8,
    score: 0.8,
  };

  it("creates a commit-pinned, line-specific GitHub link", () => {
    expect(citationUrl(repository, source)).toBe(
      "https://github.com/octo/cat/blob/abc123/src/a%20file.py#L4-L8",
    );
  });

  it("does not create a citation without a commit", () => {
    expect(citationUrl({ ...repository, commit_sha: null }, source)).toBeNull();
  });
});

describe("safeMarkdownUrl", () => {
  it("allows web links and rejects executable or relative URLs", () => {
    expect(safeMarkdownUrl("https://example.com")).toBe("https://example.com/");
    expect(safeMarkdownUrl("javascript:alert(1)")).toBe("");
    expect(safeMarkdownUrl("/relative/path")).toBe("");
  });
});

describe("API adapters", () => {
  it("submits a repository and maps the backend's create response", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ repo_id: "repo-1", status: "pending" }), {
        status: 202,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      createRepository("https://github.com/octo/cat"),
    ).resolves.toMatchObject({
      repo_id: "repo-1",
      owner: "octo",
      name: "cat",
      status: "pending",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/repos",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ url: "https://github.com/octo/cat" }),
      }),
    );
  });

  it("maps query answers and structured source citations", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          answer: "The query returns a Record.",
          sources: [
            {
              path: "records.py",
              snippet: "class Record:",
              start_line: 12,
              end_line: 18,
              score: 0.9,
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(askQuestion("repo-1", "What is a row?")).resolves.toEqual({
      answer: "The query returns a Record.",
      sources: [
        {
          path: "records.py",
          snippet: "class Record:",
          start_line: 12,
          end_line: 18,
          score: 0.9,
        },
      ],
    });
  });

  it("surfaces API error details and rate-limit retry timing", async () => {
    const validationFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "validation_error",
            message: "The request is invalid.",
            details: [{ field: "question", message: "Field required" }],
          },
        }),
        { status: 422, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", validationFetch);
    await expect(askQuestion("repo-1", "")).rejects.toMatchObject({
      status: 422,
      code: "validation_error",
      message: "Field required",
    });

    const rateLimitFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: "rate_limited", message: "Try again shortly." },
        }),
        {
          status: 429,
          headers: { "Content-Type": "application/json", "Retry-After": "7" },
        },
      ),
    );
    vi.stubGlobal("fetch", rateLimitFetch);
    await expect(askQuestion("repo-1", "Question")).rejects.toMatchObject({
      status: 429,
      code: "rate_limited",
      retryAfterSeconds: 7,
    });
  });

  it("does not abort a query at the old 15-second deadline", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn(
      (_url: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const query = askQuestion("repo-1", "A slow question");
    const timeoutAssertion = expect(query).rejects.toMatchObject({
      code: "request_timeout",
      message:
        "The answer request timed out. Check that the backend's language model is reachable, then try again.",
    });

    await vi.advanceTimersByTimeAsync(15_001);
    expect(fetchMock.mock.calls[0]?.[1]?.signal?.aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(194_999);
    await timeoutAssertion;
  });
});
