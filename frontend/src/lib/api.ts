export type RepoStatus = "pending" | "ingesting" | "ready" | "failed";

export interface Repository {
  repo_id: string;
  owner: string;
  name: string;
  status: RepoStatus;
  commit_sha: string | null;
  file_count: number | null;
  chunk_count: number | null;
  error: string | null;
}

export interface Source {
  path: string;
  snippet: string;
  start_line: number | null;
  end_line: number | null;
  score: number | null;
}

export interface QueryResult {
  answer: string;
  sources: Source[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
    readonly code: string | null = null,
    readonly retryAfterSeconds: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");
const QUERY_TIMEOUT_MS = 210_000;

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function nullableString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function nullableNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function normalizeRepoStatus(value: unknown): RepoStatus {
  if (typeof value !== "string") {
    throw new ApiError("The server returned an unknown repository status.", null);
  }

  switch (value.toLowerCase()) {
    case "pending":
    case "queued":
    case "created":
      return "pending";
    case "ingesting":
    case "running":
    case "processing":
    case "in_progress":
      return "ingesting";
    case "ready":
    case "complete":
    case "completed":
      return "ready";
    case "failed":
    case "error":
      return "failed";
    default:
      throw new ApiError("The server returned an unknown repository status.", null);
  }
}

function parseRepository(value: unknown): Repository {
  if (!isObject(value)) {
    throw new ApiError("The server returned an invalid repository response.", null);
  }

  const repoId = nullableString(value.repo_id) ?? nullableString(value.id);
  const owner = nullableString(value.owner);
  const name = nullableString(value.name);
  if (!repoId || !owner || !name) {
    throw new ApiError("The server returned an incomplete repository response.", null);
  }

  return {
    repo_id: repoId,
    owner,
    name,
    status: normalizeRepoStatus(value.status),
    commit_sha: nullableString(value.commit_sha),
    file_count: nullableNumber(value.file_count),
    chunk_count: nullableNumber(value.chunk_count),
    error: nullableString(value.error),
  };
}

function parseSources(value: unknown): Source[] {
  if (!Array.isArray(value)) {
    throw new ApiError("The server returned an invalid citations response.", null);
  }

  return value.map((item) => {
    if (!isObject(item) || typeof item.path !== "string") {
      throw new ApiError("The server returned an invalid citation.", null);
    }
    return {
      path: item.path,
      snippet: typeof item.snippet === "string" ? item.snippet : "",
      start_line: nullableNumber(item.start_line),
      end_line: nullableNumber(item.end_line),
      score: nullableNumber(item.score),
    };
  });
}

function retryAfterSeconds(value: string | null): number | null {
  if (!value) return null;
  const seconds = Number(value);
  if (Number.isFinite(seconds)) return Math.max(0, seconds);
  const date = Date.parse(value);
  return Number.isNaN(date) ? null : Math.max(0, Math.ceil((date - Date.now()) / 1000));
}

function errorFromResponse(
  status: number,
  body: unknown,
  retryAfter: string | null,
): ApiError {
  const envelope =
    isObject(body) && isObject(body.error) ? body.error : undefined;
  let message =
    envelope && typeof envelope.message === "string"
      ? envelope.message
      : `The request failed (${status}).`;

  if (envelope && Array.isArray(envelope.details) && envelope.details.length > 0) {
    const detail = envelope.details.find(
      (item) => isObject(item) && typeof item.message === "string",
    );
    if (isObject(detail) && typeof detail.message === "string") {
      message = detail.message;
    }
  }

  return new ApiError(
    message,
    status,
    envelope && typeof envelope.code === "string" ? envelope.code : null,
    retryAfterSeconds(retryAfter),
  );
}

async function request(
  path: string,
  init: RequestInit = {},
  timeoutMs = 15_000,
  timeoutMessage = "The backend took too long to respond. It may still be starting up.",
): Promise<unknown> {
  const controller = new AbortController();
  const externalSignal = init.signal;
  const abortFromCaller = () => controller.abort(externalSignal?.reason);
  if (externalSignal?.aborted) abortFromCaller();
  else externalSignal?.addEventListener("abort", abortFromCaller, { once: true });

  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });

    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      if (response.ok) {
        throw new ApiError("The server returned an unreadable response.", response.status);
      }
    }
    if (!response.ok) {
      throw errorFromResponse(
        response.status,
        body,
        response.headers.get("Retry-After"),
      );
    }
    return body;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (controller.signal.aborted) {
      if (externalSignal?.aborted) throw error;
      throw new ApiError(
        timeoutMessage,
        null,
        "request_timeout",
      );
    }
    throw new ApiError(
      "Could not reach the backend. Check that it is running and try again.",
      null,
      "network_error",
    );
  } finally {
    clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromCaller);
  }
}

export function validateGitHubUrl(value: string): string | null {
  try {
    const url = new URL(value.trim());
    if (
      url.protocol !== "https:" ||
      url.hostname.toLowerCase() !== "github.com" ||
      url.username ||
      url.password ||
      url.search ||
      url.hash
    ) {
      return null;
    }

    const segments = url.pathname.split("/").filter(Boolean);
    if (segments.length !== 2) return null;
    const [owner, rawName] = segments;
    const name = rawName.replace(/\.git$/i, "");
    if (!owner || !name || owner === "." || owner === ".." || name === "." || name === "..") {
      return null;
    }
    return `https://github.com/${owner}/${name}`;
  } catch {
    return null;
  }
}

export async function createRepository(url: string): Promise<Repository> {
  const result = await request("/api/repos", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
  if (!isObject(result)) {
    throw new ApiError("The server returned an invalid submission response.", null);
  }
  const repoId = nullableString(result.repo_id);
  if (!repoId || typeof result.status !== "string") {
    throw new ApiError("The server returned an incomplete submission response.", null);
  }

  const parts = new URL(url).pathname.split("/").filter(Boolean);
  return {
    repo_id: repoId,
    owner: parts[0] ?? "",
    name: (parts[1] ?? "").replace(/\.git$/i, ""),
    status: normalizeRepoStatus(result.status),
    commit_sha: null,
    file_count: null,
    chunk_count: null,
    error: null,
  };
}

export async function getRepository(
  repoId: string,
  options: { signal?: AbortSignal } = {},
): Promise<Repository> {
  const result = await request(
    `/api/repos/${encodeURIComponent(repoId)}`,
    { signal: options.signal },
    15_000,
  );
  return parseRepository(result);
}

export async function retryRepository(repoId: string): Promise<void> {
  await request(`/api/repos/${encodeURIComponent(repoId)}/retry`, {
    method: "POST",
  });
}

export async function askQuestion(
  repoId: string,
  question: string,
): Promise<QueryResult> {
  const result = await request(`/api/repos/${encodeURIComponent(repoId)}/query`, {
    method: "POST",
    body: JSON.stringify({ question }),
  }, QUERY_TIMEOUT_MS, "The answer request timed out. Check that the backend's language model is reachable, then try again.");
  if (!isObject(result) || typeof result.answer !== "string") {
    throw new ApiError("The server returned an invalid answer.", null);
  }
  return { answer: result.answer, sources: parseSources(result.sources) };
}

export async function checkHealth(): Promise<void> {
  const result = await request("/health", {}, 5_000);
  if (!isObject(result) || result.status !== "OK") {
    throw new ApiError("The backend health check returned an unexpected response.", null);
  }
}

export function citationUrl(
  repository: Repository,
  source: Source,
): string | null {
  if (!repository.commit_sha) return null;
  const path = source.path
    .split("/")
    .filter((segment) => segment && segment !== "." && segment !== "..")
    .map(encodeURIComponent)
    .join("/");
  if (!path) return null;
  const lines =
    source.start_line && source.start_line > 0
      ? `#L${source.start_line}${
          source.end_line && source.end_line > source.start_line
            ? `-L${source.end_line}`
            : ""
        }`
      : "";
  return `https://github.com/${encodeURIComponent(repository.owner)}/${encodeURIComponent(
    repository.name,
  )}/blob/${encodeURIComponent(repository.commit_sha)}/${path}${lines}`;
}

export function safeMarkdownUrl(value: string): string {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}
