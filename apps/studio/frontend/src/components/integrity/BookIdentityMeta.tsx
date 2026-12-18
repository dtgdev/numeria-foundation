import { POSSIBLE_DUPLICATE_WARNING } from "../../workflow/canonSafeSelection";

import "./BookIdentityMeta.css";

interface BookIdentityMetaProps {
  id: string;
  similarBookIds?: string[];
  className?: string;
}

/** Keeps a book's identity and review-only title warning visible on
 * every book list. Similar titles never disable or rank either book. */
export default function BookIdentityMeta({
  id,
  similarBookIds = [],
  className,
}: BookIdentityMetaProps) {
  return (
    <span className={`book-identity-meta${className ? ` ${className}` : ""}`}>
      <code>{id}</code>
      {similarBookIds.length > 0 && (
        <span className="book-identity-meta-warning">
          {POSSIBLE_DUPLICATE_WARNING}: {similarBookIds.join(", ")}
        </span>
      )}
    </span>
  );
}
