import { ArrowUpRight, FileCode2 } from "lucide-react";
import { citationUrl, type Repository, type Source } from "@/lib/api";

export function SourceCard({
  repository,
  source,
  index,
}: {
  repository: Repository;
  source: Source;
  index: number;
}) {
  const href = citationUrl(repository, source);
  const location =
    source.start_line && source.end_line && source.end_line > source.start_line
      ? `Lines ${source.start_line}-${source.end_line}`
      : source.start_line
        ? `Line ${source.start_line}`
        : "Source file";

  return (
    <article className="group min-w-0 rounded-xl border border-line bg-white p-3 transition hover:border-brand/40 hover:shadow-sm">
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-brand-pale text-brand">
          <FileCode2 size={16} aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          {href ? (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-w-0 items-center gap-1 text-sm font-semibold text-ink hover:text-brand"
            >
              <span className="truncate">{source.path}</span>
              <ArrowUpRight
                size={13}
                className="shrink-0 opacity-60"
                aria-hidden="true"
              />
            </a>
          ) : (
            <p className="truncate text-sm font-semibold text-ink">{source.path}</p>
          )}
          <p className="mt-1 text-xs text-muted">
            Source {index + 1} <span aria-hidden="true">·</span> {location}
          </p>
        </div>
      </div>
      {source.snippet ? (
        <pre className="mt-3 max-h-36 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 font-mono text-xs leading-5 text-slate-700">
          <code>{source.snippet}</code>
        </pre>
      ) : null}
    </article>
  );
}
