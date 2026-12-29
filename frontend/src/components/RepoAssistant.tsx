"use client";

import {
  ArrowDown,
  ArrowRight,
  Check,
  ChevronDown,
  CircleHelp,
  CircleOff,
  Clock3,
  Code2,
  ExternalLink,
  FileCode2,
  GitBranch,
  Github,
  LoaderCircle,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import {
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import {
  ApiError,
  askQuestion,
  checkHealth,
  createRepository,
  getRepository,
  retryRepository,
  validateGitHubUrl,
  type QueryResult,
  type Repository,
  type RepoStatus,
} from "@/lib/api";
import { MarkdownAnswer } from "@/components/MarkdownAnswer";
import { SourceCard } from "@/components/SourceCard";
import {
  adjustAnswerTextSize,
  readAnswerTextSize,
  saveAnswerTextSize,
  type AnswerTextSize,
} from "@/lib/answerPreferences";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  sources?: QueryResult["sources"];
  error?: boolean;
}

type BackendState = "checking" | "online" | "warming";

const POLL_LIMIT = 120;
const MAX_NETWORK_FAILURES = 24;

function delay(milliseconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("The operation was aborted.", "AbortError"));
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException("The operation was aborted.", "AbortError"));
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, milliseconds);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

function statusCopy(status: RepoStatus): string {
  switch (status) {
    case "pending":
      return "Waiting to start";
    case "ingesting":
      return "Indexing repository";
    case "ready":
      return "Ready to chat";
    case "failed":
      return "Indexing failed";
  }
}

function statusTone(status: RepoStatus): string {
  if (status === "ready") return "status-ready";
  if (status === "failed") return "status-failed";
  return "status-working";
}

export function RepoAssistant() {
  const [repoUrl, setRepoUrl] = useState("");
  const [repoId, setRepoId] = useState<string | null>(null);
  const [repository, setRepository] = useState<Repository | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [repoError, setRepoError] = useState("");
  const [queryError, setQueryError] = useState("");
  const [urlError, setUrlError] = useState("");
  const [submittingRepo, setSubmittingRepo] = useState(false);
  const [submittingQuestion, setSubmittingQuestion] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [polling, setPolling] = useState(false);
  const [backendState, setBackendState] = useState<BackendState>("checking");
  const [restored, setRestored] = useState(false);
  const [pollKey, setPollKey] = useState(0);
  const [querySlow, setQuerySlow] = useState(false);
  const [showSources, setShowSources] = useState<Record<string, boolean>>({});
  const [showMobileRepo, setShowMobileRepo] = useState(false);
  const [showSidebar, setShowSidebar] = useState(true);
  const [answerTextSize, setAnswerTextSize] = useState<AnswerTextSize>("medium");
  const [answerTextSizeRestored, setAnswerTextSizeRestored] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setAnswerTextSize(readAnswerTextSize());
    setAnswerTextSizeRestored(true);
  }, []);

  useEffect(() => {
    if (answerTextSizeRestored) saveAnswerTextSize(answerTextSize);
  }, [answerTextSize, answerTextSizeRestored]);

  useEffect(() => {
    const savedRepoId = window.localStorage.getItem("repoId");
    if (savedRepoId) setRepoId(savedRepoId);
    setRestored(true);
  }, []);

  useEffect(() => {
    if (!restored) return;
    if (repoId) window.localStorage.setItem("repoId", repoId);
    else window.localStorage.removeItem("repoId");
  }, [repoId, restored]);

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        await checkHealth();
        if (active) setBackendState("online");
      } catch {
        if (active) setBackendState("warming");
      }
    };
    void check();
    const interval = window.setInterval(() => void check(), 20_000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    if (!submittingQuestion) {
      setQuerySlow(false);
      return;
    }

    const timeout = window.setTimeout(() => setQuerySlow(true), 15_000);
    return () => window.clearTimeout(timeout);
  }, [submittingQuestion]);

  useEffect(() => {
    if (!restored || !repoId) {
      setRepository(null);
      setPolling(false);
      return;
    }

    const controller = new AbortController();
    let active = true;
    const load = async () => {
      setPolling(true);
      setRepoError("");
      let pause = 1000;
      let networkFailures = 0;
      try {
        for (let attempt = 0; attempt < POLL_LIMIT; attempt += 1) {
          if (attempt > 0) await delay(pause, controller.signal);
          try {
            const next = await getRepository(repoId, { signal: controller.signal });
            if (!active) return;
            setRepository(next);
            networkFailures = 0;
            if (next.status === "ready" || next.status === "failed") return;
          } catch (error) {
            if (controller.signal.aborted) return;
            if (error instanceof ApiError && error.status === 404) {
              if (active) {
                setRepository(null);
                setRepoError("This saved repository could not be found. Add it again to continue.");
                setRepoId(null);
              }
              return;
            }
            if (error instanceof ApiError && error.status !== null && error.status < 500) {
              throw error;
            }
            networkFailures += 1;
            if (networkFailures >= MAX_NETWORK_FAILURES) throw error;
            if (active) setBackendState("warming");
          }
          pause = Math.min(Math.round(pause * 1.5), 5000);
        }
        throw new ApiError(
          "Indexing is taking longer than expected. You can keep this page open or check back later.",
          null,
          "poll_timeout",
        );
      } catch (error) {
        if (controller.signal.aborted || !active) return;
        setRepoError(
          error instanceof Error
            ? error.message
            : "Could not load this repository. Please try again.",
        );
      } finally {
        if (active) setPolling(false);
      }
    };

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [repoId, pollKey, restored]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, polling]);

  const startRepository = useCallback(
    async (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      setUrlError("");
      setRepoError("");
      const normalizedUrl = validateGitHubUrl(repoUrl);
      if (!normalizedUrl) {
        setUrlError("Enter a public GitHub repository URL, such as https://github.com/owner/repo.");
        return;
      }

      setSubmittingRepo(true);
      setMessages([]);
      setRepository(null);
      setRepoId(null);
      try {
        const created = await createRepository(normalizedUrl);
        setRepoId(created.repo_id);
        setPollKey((current) => current + 1);
        setRepoUrl(normalizedUrl);
        setShowMobileRepo(false);
      } catch (error) {
        setRepoError(
          error instanceof Error
            ? error.message
            : "Could not add this repository. Please try again.",
        );
      } finally {
        setSubmittingRepo(false);
      }
    },
    [repoUrl],
  );

  const retryIndexing = useCallback(async () => {
    if (!repoId) return;
    setRetrying(true);
    setRepoError("");
    try {
      await retryRepository(repoId);
      setRepository((current) =>
        current ? { ...current, status: "pending", error: null } : current,
      );
      setPollKey((current) => current + 1);
    } catch (error) {
      setRepoError(
        error instanceof Error
          ? error.message
          : "Could not restart indexing. Please try again.",
      );
    } finally {
      setRetrying(false);
    }
  }, [repoId]);

  const sendQuestion = useCallback(
    async (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      if (!repoId || repository?.status !== "ready" || submittingQuestion) return;
      const text = question.trim();
      if (!text) return;

      const userMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        text,
      };
      setQuestion("");
      setQueryError("");
      setMessages((current) => [...current, userMessage]);
      setSubmittingQuestion(true);
      try {
        const result = await askQuestion(repoId, text);
        setMessages((current) => [
          ...current,
          {
            id: crypto.randomUUID(),
            role: "assistant",
            text: result.answer,
            sources: result.sources,
          },
        ]);
      } catch (error) {
        const message =
          error instanceof Error
            ? error.message
            : "Your question could not be answered. Please try again.";
        setQueryError(message);
        setMessages((current) => [
          ...current,
          {
            id: crypto.randomUUID(),
            role: "assistant",
            text: message,
            error: true,
          },
        ]);
      } finally {
        setSubmittingQuestion(false);
      }
    },
    [question, repoId, repository?.status, submittingQuestion],
  );

  const clearRepository = useCallback(() => {
    setRepoId(null);
    setRepository(null);
    setMessages([]);
    setRepoError("");
    setQueryError("");
    setRepoUrl("");
  }, []);

  const ready = repository?.status === "ready";
  const working =
    repository?.status === "pending" || repository?.status === "ingesting";

  return (
    <main className="min-h-screen bg-canvas text-ink">
      <header className="topbar">
        <Link className="brand-lockup" href="/" aria-label="RepoLens home">
          <span className="brand-mark">
            <Code2 size={20} aria-hidden="true" />
          </span>
          <span>
            <span className="brand-name">RepoLens</span>
            <span className="brand-caption">Repository intelligence</span>
          </span>
        </Link>
        <div className="topbar-right">
          <span className="connection-indicator">
            <span
              className={`connection-dot ${
                backendState === "online" ? "is-online" : "is-warming"
              }`}
            />
            {backendState === "online" ? "Backend connected" : "Connecting to backend"}
          </span>
          <span className="topbar-divider" />
          <a
            className="topbar-link"
            href="https://github.com"
            target="_blank"
            rel="noopener noreferrer"
          >
            <Github size={16} aria-hidden="true" />
            <span>GitHub</span>
            <ExternalLink size={12} aria-hidden="true" />
          </a>
          <button
            type="button"
            className="mobile-repo-toggle"
            onClick={() => setShowMobileRepo((current) => !current)}
            aria-expanded={showMobileRepo}
            aria-label="Toggle repository panel"
          >
            {showMobileRepo ? <X size={18} /> : <ChevronDown size={18} />}
          </button>
        </div>
      </header>

      <div className={`workspace ${showSidebar ? "" : "workspace-sidebar-hidden"}`}>
        <aside
          className={`repo-sidebar ${showMobileRepo ? "repo-sidebar-open" : ""}`}
        >
          <div className="sidebar-heading">
            <div>
              <p className="eyebrow">Workspace</p>
              <h1 className="sidebar-title">Your repository</h1>
            </div>
            {repoId ? (
              <button
                type="button"
                className="icon-button"
                onClick={clearRepository}
                aria-label="Start with a different repository"
                title="Start with a different repository"
              >
                <Plus size={18} />
              </button>
            ) : null}
          </div>

          <form className="repo-form" onSubmit={startRepository} noValidate>
            <label htmlFor="repo-url" className="field-label">
              GitHub repository URL
            </label>
            <div className="input-wrap">
              <Github size={17} className="input-icon" aria-hidden="true" />
              <input
                id="repo-url"
                type="url"
                autoComplete="url"
                placeholder="github.com/owner/repo"
                value={repoUrl}
                onChange={(event) => {
                  setRepoUrl(event.target.value);
                  setUrlError("");
                }}
                aria-invalid={Boolean(urlError)}
                aria-describedby={urlError ? "repo-url-error" : undefined}
                disabled={submittingRepo}
              />
            </div>
            {urlError ? (
              <p className="field-error" id="repo-url-error" role="alert">
                {urlError}
              </p>
            ) : null}
            <button
              className="primary-button add-repo-button"
              type="submit"
              disabled={submittingRepo || !repoUrl.trim()}
            >
              {submittingRepo ? (
                <LoaderCircle size={16} className="animate-spin" aria-hidden="true" />
              ) : (
                <GitBranch size={16} aria-hidden="true" />
              )}
              {submittingRepo ? "Adding repository…" : "Add repository"}
              {!submittingRepo ? <ArrowRight size={15} aria-hidden="true" /> : null}
            </button>
          </form>

          {repoError ? (
            <div className="notice notice-error" role="alert">
              <CircleOff size={17} aria-hidden="true" />
              <p>{repoError}</p>
            </div>
          ) : null}

          {repository ? (
            <section className="repository-card" aria-label="Selected repository">
              <div className="repo-card-top">
                <span className="repo-avatar">
                  <Github size={18} aria-hidden="true" />
                </span>
                <span className={`status-pill ${statusTone(repository.status)}`}>
                  {working ? (
                    <LoaderCircle size={12} className="animate-spin" aria-hidden="true" />
                  ) : repository.status === "ready" ? (
                    <Check size={12} aria-hidden="true" />
                  ) : (
                    <CircleOff size={12} aria-hidden="true" />
                  )}
                  {statusCopy(repository.status)}
                </span>
              </div>
              <p className="repo-full-name">
                {repository.owner}/{repository.name}
              </p>
              {repository.status === "ready" ? (
                <div className="repo-stats">
                  {repository.file_count !== null ? (
                    <span>
                      <FileCode2 size={13} aria-hidden="true" />
                      {repository.file_count.toLocaleString()} files
                    </span>
                  ) : null}
                  {repository.commit_sha ? (
                    <span title={repository.commit_sha}>
                      <GitBranch size={13} aria-hidden="true" />
                      {repository.commit_sha.slice(0, 7)}
                    </span>
                  ) : null}
                </div>
              ) : null}
              {working ? (
                <div className="indexing-detail">
                  <span className="indexing-bar">
                    <span />
                  </span>
                  <p>
                    Preparing the files and building a searchable index. This can take
                    a few minutes for a new repository.
                  </p>
                  {polling ? (
                    <span className="polling-label">
                      <Clock3 size={12} aria-hidden="true" />
                      Updating status automatically
                    </span>
                  ) : null}
                </div>
              ) : null}
              {repository.status === "failed" ? (
                <div className="retry-block">
                  <p>{repository.error || "Indexing did not finish successfully."}</p>
                  <button
                    type="button"
                    className="secondary-button retry-button"
                    onClick={() => void retryIndexing()}
                    disabled={retrying}
                  >
                    {retrying ? (
                      <LoaderCircle size={15} className="animate-spin" />
                    ) : (
                      <RotateCcw size={15} />
                    )}
                    {retrying ? "Restarting…" : "Retry indexing"}
                  </button>
                </div>
              ) : null}
              {repoError && repository.status === "ready" ? (
                <p className="field-error mt-3">{repoError}</p>
              ) : null}
            </section>
          ) : repoId ? (
            <div className="restore-card">
              <LoaderCircle size={16} className="animate-spin" aria-hidden="true" />
              <span>Restoring your repository…</span>
            </div>
          ) : null}

          {backendState === "warming" ? (
            <div className="notice notice-warm">
              <Clock3 size={17} aria-hidden="true" />
              <p>
                The backend may be starting up or loading its embedding model. First
                requests can take a little longer.
              </p>
            </div>
          ) : null}

          <div className="sidebar-help">
            <span className="help-icon">
              <CircleHelp size={16} aria-hidden="true" />
            </span>
            <div>
              <p className="help-title">How it works</p>
              <p>
                Add a public repository. Once it is indexed, ask questions and explore
                answers with file-level citations.
              </p>
            </div>
          </div>

          <div className="sidebar-footer">
            <span className="privacy-mark">
              <Check size={12} aria-hidden="true" />
            </span>
            Only your repository ID is saved in this browser.
          </div>
        </aside>

        <section className="conversation">
          <div className="conversation-heading">
            <div className="conversation-context">
              <span className="context-icon">
                <MessageSquareText size={17} aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <p className="context-title">
                  {repository ? `${repository.owner}/${repository.name}` : "New conversation"}
                </p>
                <p className="context-caption">
                  {ready
                    ? "Ask about the codebase"
                    : working
                      ? "Indexing in progress"
                      : "Grounded answers from your code"}
                </p>
              </div>
            </div>
            <div className="conversation-actions">
              <button
                type="button"
                className="sidebar-toggle"
                onClick={() => setShowSidebar((current) => !current)}
                aria-expanded={showSidebar}
                aria-label={showSidebar ? "Hide repository sidebar" : "Show repository sidebar"}
                title={showSidebar ? "Hide sidebar" : "Show sidebar"}
              >
                {showSidebar ? (
                  <PanelLeftClose size={16} aria-hidden="true" />
                ) : (
                  <PanelLeftOpen size={16} aria-hidden="true" />
                )}
              </button>
              <div className="answer-size-controls" role="group" aria-label="Answer text size">
                <button
                  type="button"
                  className="answer-size-button"
                  onClick={() =>
                    setAnswerTextSize((current) =>
                      adjustAnswerTextSize(current, -1),
                    )
                  }
                  disabled={answerTextSize === "small"}
                  aria-label="Decrease answer text size"
                  title="Decrease answer text size"
                >
                  A−
                </button>
                <button
                  type="button"
                  className="answer-size-button"
                  onClick={() =>
                    setAnswerTextSize((current) =>
                      adjustAnswerTextSize(current, 1),
                    )
                  }
                  disabled={answerTextSize === "large"}
                  aria-label="Increase answer text size"
                  title="Increase answer text size"
                >
                  A+
                </button>
              </div>
              {ready ? (
                <span className="ready-badge">
                  <span />
                  Repository ready
                </span>
              ) : null}
            </div>
          </div>

          <div className="conversation-scroll">
            {!repository && !repoId ? (
              <div className="welcome-screen">
                <div className="welcome-icon">
                  <Sparkles size={24} aria-hidden="true" />
                </div>
                <p className="eyebrow welcome-eyebrow">Understand code, faster</p>
                <h2>
                  Get to know any
                  <br />
                  <span>GitHub repository.</span>
                </h2>
                <p className="welcome-copy">
                  Add a public repo and ask questions in plain language. Every answer is
                  grounded in the code, with citations you can open on GitHub.
                </p>
                <div className="welcome-features">
                  <div>
                    <span className="feature-icon"><FileCode2 size={17} /></span>
                    <span>
                      <strong>Answers with sources</strong>
                      <small>See the exact files and lines</small>
                    </span>
                  </div>
                  <div>
                    <span className="feature-icon"><GitBranch size={17} /></span>
                    <span>
                      <strong>Commit-pinned citations</strong>
                      <small>Trace every answer to a revision</small>
                    </span>
                  </div>
                  <div>
                    <span className="feature-icon"><MessageSquareText size={17} /></span>
                    <span>
                      <strong>Ask naturally</strong>
                      <small>Explore architecture and behavior</small>
                    </span>
                  </div>
                </div>
              </div>
            ) : null}

            {repository && !ready && !repository.status.includes("failed") ? (
              <div className="indexing-screen">
                <span className="indexing-orbit">
                  <span className="orbit-dot" />
                  <Code2 size={28} aria-hidden="true" />
                </span>
                <p className="eyebrow">Building your code map</p>
                <h2>
                  {repository.status === "pending"
                    ? "Your repository is in the queue."
                    : "We’re getting to know the code."}
                </h2>
                <p>
                  We’re preparing the repository for search. You can leave this tab open;
                  the status updates automatically.
                </p>
                <div className="progress-track"><span /></div>
                <span className="indexing-step">
                  <LoaderCircle size={14} className="animate-spin" />
                  {statusCopy(repository.status)}
                </span>
              </div>
            ) : null}

            {repository?.status === "failed" ? (
              <div className="state-card">
                <span className="state-icon state-icon-error"><CircleOff size={22} /></span>
                <h2>We couldn’t index this repository.</h2>
                <p>
                  Check the repository URL and try again. If it is a large repository,
                  indexing may take longer than expected.
                </p>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => void retryIndexing()}
                  disabled={retrying}
                >
                  <RotateCcw size={15} />
                  {retrying ? "Restarting…" : "Retry indexing"}
                </button>
              </div>
            ) : null}

            {ready && messages.length === 0 ? (
              <div className="ready-welcome">
                <span className="ready-welcome-icon"><Sparkles size={21} /></span>
                <p className="eyebrow">Your codebase is ready</p>
                <h2>What would you like to understand?</h2>
                <p>Ask a question below to get a grounded answer with source citations.</p>
                <div className="suggestion-list">
                  {[
                    "How is the project organized?",
                    "Where is the main entry point?",
                    "How does the data flow through the app?",
                  ].map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      className="suggestion-button"
                      onClick={() => setQuestion(suggestion)}
                    >
                      <span>{suggestion}</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {messages.length > 0 ? (
              <div className="message-list">
                {messages.map((message) => (
                  <article
                    key={message.id}
                    className={`message-row ${
                      message.role === "user" ? "message-user" : "message-assistant"
                    }`}
                  >
                    <span
                      className={`message-avatar ${
                        message.role === "user" ? "avatar-user" : "avatar-assistant"
                      }`}
                    >
                      {message.role === "user" ? (
                        <span>You</span>
                      ) : (
                        <Code2 size={16} aria-hidden="true" />
                      )}
                    </span>
                    <div className="message-content">
                      <p className="message-author">
                        {message.role === "user" ? "You" : "RepoLens"}
                        {message.error ? <span className="answer-error-tag">Couldn’t answer</span> : null}
                      </p>
                      {message.role === "user" ? (
                        <p className="user-message-text">{message.text}</p>
                      ) : message.error ? (
                        <p className="assistant-error-text">{message.text}</p>
                      ) : (
                        <>
                          {message.sources?.length === 0 ? (
                            <div className="not-found-note">
                              <CircleHelp size={15} aria-hidden="true" />
                              <span>No matching source files were returned for this answer.</span>
                            </div>
                          ) : null}
                          <div className={`answer-size-${answerTextSize}`}>
                            <MarkdownAnswer answer={message.text} />
                          </div>
                          {message.sources && message.sources.length > 0 ? (
                            <div className="sources-section">
                              <button
                                type="button"
                                className="sources-toggle"
                                onClick={() =>
                                  setShowSources((current) => ({
                                    ...current,
                                    [message.id]: !current[message.id],
                                  }))
                                }
                                aria-expanded={Boolean(showSources[message.id])}
                              >
                                <span>
                                  <FileCode2 size={14} aria-hidden="true" />
                                  {message.sources.length}{" "}
                                  {message.sources.length === 1 ? "source" : "sources"}
                                </span>
                                <ArrowDown
                                  size={14}
                                  className={showSources[message.id] ? "rotate-180" : ""}
                                  aria-hidden="true"
                                />
                              </button>
                              {showSources[message.id] && repository ? (
                                <div className="source-list">
                                  {message.sources.map((source, index) => (
                                    <SourceCard
                                      key={`${source.path}-${source.start_line ?? index}`}
                                      repository={repository}
                                      source={source}
                                      index={index}
                                    />
                                  ))}
                                </div>
                              ) : null}
                            </div>
                          ) : null}
                        </>
                      )}
                    </div>
                  </article>
                ))}
                {submittingQuestion ? (
                  <div className="message-row message-assistant">
                    <span className="message-avatar avatar-assistant">
                      <Code2 size={16} aria-hidden="true" />
                    </span>
                    <div className="message-content">
                      <p className="message-author">RepoLens</p>
                      <div className="thinking-indicator">
                        <span /><span /><span />
                        <small>
                          {querySlow
                            ? "The first answer can take a while while the model warms up."
                            : "Searching the repository…"}
                        </small>
                      </div>
                    </div>
                  </div>
                ) : null}
                <div ref={chatEndRef} />
              </div>
            ) : null}
          </div>

          <div className="composer-wrap">
            {queryError ? (
              <p className="composer-error" role="alert">{queryError}</p>
            ) : null}
            <form className={`composer ${!ready ? "composer-disabled" : ""}`} onSubmit={sendQuestion}>
              <label className="sr-only" htmlFor="question">
                Ask a question about this repository
              </label>
              <textarea
                id="question"
                rows={1}
                maxLength={1000}
                placeholder={
                  ready
                    ? "Ask anything about this codebase…"
                    : repository?.status === "failed"
                      ? "Retry indexing to start asking questions"
                      : "Add and index a repository to start asking"
                }
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
                disabled={!ready || submittingQuestion}
              />
              <div className="composer-bottom">
                <span className="composer-hint">
                  <Sparkles size={13} aria-hidden="true" />
                  Answers are grounded in repository code
                </span>
                <div className="composer-actions">
                  <span className="character-count">{question.length}/1000</span>
                  <button
                    type="submit"
                    className="send-button"
                    disabled={!ready || !question.trim() || submittingQuestion}
                    aria-label="Send question"
                  >
                    {submittingQuestion ? (
                      <LoaderCircle size={17} className="animate-spin" aria-hidden="true" />
                    ) : (
                      <Send size={16} aria-hidden="true" />
                    )}
                  </button>
                </div>
              </div>
            </form>
            <p className="disclaimer">
              AI-generated responses can be inaccurate. Verify important details in the cited files.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
