/** Client for `/api/book-studio` (v0.71.0 -- "Book Studio"). Mirrors
 * `api/artwork-authoring.ts`'s fetch-wrapper convention.
 *
 * Deliberately only two server endpoints: everything about a Book's
 * pages -- which Scene/SceneArtwork/ArtworkTake/Narration/PageLayout
 * each page resolves to, and whether those references are complete --
 * is already visible client-side through `entities`, the full Canon
 * graph `useStudio()` loads once for the whole app (the same
 * "no new endpoint needed, the graph already has it" shape
 * `ArtworkStudio` established at v0.54.0). `compileBook` and
 * `bookArtifactUrl` are the two things that genuinely need the
 * server: running a real compile, and serving the real files that
 * compile writes to `build/books/<book_id>/`. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface BookCompileDiagnostic {
  severity: string;
  code: string;
  message: string;
}

export interface BookCompileResult {
  book_id: string;
  success: boolean;
  diagnostics: BookCompileDiagnostic[];
  artifact_paths: string[];
}

/** Resolve, compose, and render `bookId` for real -- writes
 * `book.html`/`pages/*.html`/`book.pdf`/`manifest.json` to
 * `build/books/{bookId}/`. Fails (rejects) if any page has an
 * ERROR-severity diagnostic, matching `forge book compile`'s own
 * exit-code behavior. */
export function compileBook(bookId: string): Promise<BookCompileResult> {
  return request<BookCompileResult>(
    `/api/book-studio/books/${bookId}/compile`,
    { method: "POST" },
  );
}

/** URL for one compiled artifact -- `"book.html"`, `"book.pdf"`,
 * `"manifest.json"`, `"pages/page-001.html"`, etc. -- handed straight
 * to an `<iframe>`/`<a>`. 404s until `compileBook` has actually
 * written that file at least once. */
export function bookArtifactUrl(bookId: string, artifactPath: string): string {
  return `${API_BASE_URL}/api/book-studio/books/${bookId}/artifacts/${artifactPath}`;
}
