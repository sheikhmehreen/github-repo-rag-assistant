"use client";

import { useEffect } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="error-page">
      <span className="state-icon state-icon-error"><AlertTriangle size={22} /></span>
      <h1>Something went wrong</h1>
      <p>The page hit an unexpected error. Try again, or reload the app.</p>
      <button type="button" className="secondary-button" onClick={() => reset()}>
        <RotateCcw size={15} />
        Try again
      </button>
    </main>
  );
}
