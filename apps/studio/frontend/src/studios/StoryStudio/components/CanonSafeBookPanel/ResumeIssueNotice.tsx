/** Canon-Safe Story Workspace (plan rev 4, Phase 5): the persisted
 * `activeBookId` could not be resumed. Shown instead of silently
 * dropping it, falling back to a title match, or picking a duplicate.
 * "Retry" reloads Canon; "Forget" only clears the remembered UI
 * pointer (no Canon record changes). */
import { useEffect } from "react";

import { Button } from "../../../../components/ui";
import { recordCanonDiagnostic } from "../../../../diagnostics/canonDiagnostics";
import { DUPLICATE_ID_WARNING } from "../../../../workflow/canonSafeSelection";
import type { ResumeIssue } from "../../livingWorkspaceProfile";

import "./CanonSafeBookPanel.css";

interface ResumeIssueNoticeProps {
  issue: ResumeIssue;
  onRetry: () => void;
  onForget: () => void;
}

export default function ResumeIssueNotice({ issue, onRetry, onForget }: ResumeIssueNoticeProps) {
  useEffect(() => {
    recordCanonDiagnostic(
      issue.kind === "missing" ? "missing_resume_target" : "ambiguous_resume",
      [issue.bookId],
      issue.kind,
    );
  }, [issue.kind, issue.bookId]);

  return (
    <section className="canon-safe-book-panel canon-safe-book-panel-integrity" role="alert">
      {issue.kind === "missing" ? (
        <>
          <strong>The book you were last working on can&apos;t be found.</strong>
          <p>
            <code>{issue.bookId}</code> doesn&apos;t match any book right now. It may have been
            removed, or its file couldn&apos;t be read. No other book has been opened in its place.
          </p>
        </>
      ) : (
        <>
          <strong>
            {DUPLICATE_ID_WARNING}: <code>{issue.bookId}</code>
          </strong>
          <p>
            The book you were last working on is declared by more than one file, so it won&apos;t be
            reopened until the duplicate is resolved.
          </p>
          <ul>
            {issue.paths.map((path) => (
              <li key={path}>
                <code>{path}</code>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="canon-safe-book-panel-meta">
        <Button onClick={onRetry}>Retry</Button>
        <Button variant="secondary" onClick={onForget}>
          Forget this book
        </Button>
      </div>
    </section>
  );
}
