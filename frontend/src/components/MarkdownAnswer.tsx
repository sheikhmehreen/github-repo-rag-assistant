import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { safeMarkdownUrl } from "@/lib/api";

export function MarkdownAnswer({ answer }: { answer: string }) {
  return (
    <div className="prose prose-slate max-w-none break-words prose-a:text-brand prose-a:underline-offset-4 prose-pre:overflow-x-auto prose-pre:rounded-xl prose-pre:bg-slate-950 prose-pre:text-slate-100 prose-code:before:content-none prose-code:after:content-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={safeMarkdownUrl}
        components={{
          a: ({ href, children, ...props }) => {
            const safeHref = href ? safeMarkdownUrl(href) : "";
            if (!safeHref) return <span>{children}</span>;
            return (
              <a
                {...props}
                href={safeHref}
                target="_blank"
                rel="noopener noreferrer"
              >
                {children}
              </a>
            );
          },
          img: () => null,
          table: ({ children }) => (
            <div className="overflow-x-auto">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {answer}
      </ReactMarkdown>
    </div>
  );
}
