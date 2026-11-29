import Link from "next/link";
import { ArrowLeft, CircleHelp } from "lucide-react";

export default function NotFoundPage() {
  return (
    <main className="error-page">
      <span className="state-icon"><CircleHelp size={22} /></span>
      <h1>We can’t find that page</h1>
      <p>The address may be outdated, or the page may have moved.</p>
      <Link href="/" className="secondary-button">
        <ArrowLeft size={15} />
        Back to RepoLens
      </Link>
    </main>
  );
}
