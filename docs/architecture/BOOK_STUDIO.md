# Book Studio (v0.71.0)

## What this is

The product treatment `ARTWORK_STUDIO.md` gave the Artwork Generation
Pipeline (v0.67.0), applied here to the Book Composition Pipeline
(v0.70.0): a dedicated top-level workspace to open a Book, walk its
six ordered pages, see each page's Scene/SceneArtwork/ArtworkTake/
Narration/PageLayout resolution status at a glance, preview the
composed page live, and compile real `book.html`/`book.pdf`/
`manifest.json` from the same screen. Before this release, the only
way to see any of this was `forge book inspect`/`forge book compile`
at a terminal, or reading `build/books/<id>/manifest.json` by hand --
real, but invisible to anyone not already comfortable with the CLI.

## Mostly no new backend

Following `ARTWORK_STUDIO.md`'s own precedent exactly: every page's
resolution status is already fully visible client-side through
`entities`, the full Canon entity list `StudioContext` loads once for
the whole app. `BookPage`/`SceneArtwork`/`Narration`/`PageLayout` all
carry the same embedded `{id: ...}` pointer fields
`resolve_book()`'s server-side walk resolves via the formal
relationship graph (`COMPOSES_SCENE`, `USES_LAYOUT`, `USES_NARRATION`,
`HAS_SCENE_ARTWORK`, `USES_ARTWORK_TAKE`) -- `bookProfile.ts`
re-derives the same walk from those embedded pointers instead, so the
read-only browsing view needs zero new endpoints. Scene-illustration
images need no new media-serving code either: a scene's
`SceneArtwork.published_take` is a real `ArtworkTake` id, and
`/api/media/artwork-take/{id}` (v0.66.0) already serves any
`ArtworkTake` regardless of whether it fulfills a character `Artwork`
slot or a `SceneArtwork` requirement.

Two things the client graph genuinely can't produce on its own:

- **Actually compiling.** `POST /api/book-studio/books/{book_id}/compile`
  calls the exact same `numeria_forge.books.compile_book()` entry
  point `CompileBooksStage` and `forge book compile` both use, so a
  Book Studio compile, a full `forge compile`, and the CLI always
  agree on output.
- **Serving the compiled files.** `book.html`/`book.pdf`/
  `manifest.json`/`pages/*.html` are real compiler *output*, not a
  Canon entity's own field -- `/api/media` (which only ever reads a
  Canon record's own field-named file) is deliberately not reused for
  this. `GET /api/book-studio/books/{book_id}/artifacts/{artifact_path:path}`
  resolves strictly inside that book's own `build/books/{book_id}/`
  directory, guarding against `../`-style traversal the same way
  `media_service._safe_join` already does for Canon-record paths.

## Backend

`apps/studio/backend/`:

- `app/models/book_studio.py` -- `BookCompileDiagnostic`,
  `BookCompileResult`. Deliberately the only two response models this
  release needs.
- `app/services/book_studio_service.py` -- `compile_book(book_id)`
  (wraps `numeria_forge.books.compile_book()`, raises
  `BookStudioBookNotFoundError` for an unknown book or one with no
  `page_ids` yet) and `resolve_artifact(book_id, artifact_path)`
  (path-traversal-guarded file resolution + extension-based media
  type, raising `BookStudioArtifactNotFoundError` or
  `BookStudioPathTraversalError`).
- `app/routers/book_studio.py` -- the two endpoints above, wired into
  `app/main.py` alongside every other router.

## Frontend

`apps/studio/frontend/src/studios/BookStudio/`:

- `bookProfile.ts` -- pure, side-effect-free helpers: `resolveBooks()`
  walks every `Book` entity (including ones with no `page_ids` yet, so
  they show "not composed yet" rather than being hidden), and for each
  composed page resolves Scene -> SceneArtwork -> ArtworkTake and
  Narration/PageLayout, collecting a plain-language `issues[]` list
  for anything unresolved (missing reference, unapproved narration,
  unpublished or unapproved artwork take). A page is `ready` exactly
  when `issues` is empty.
- `BookPagePreview.tsx` -- the live in-app page render: absolutely
  positions an artwork region (`<img src={mediaUrl("artwork-take",
  takeId)}>`) and a narration region (the resolved `Narration.text`)
  inside a fixed `612:792`-aspect-ratio frame (matching
  `build_book_pdf`'s own `PAGE_WIDTH_PT`/`PAGE_HEIGHT_PT`), using each
  region's `PageLayout.regions` percentages directly as CSS `left`/
  `top`/`width`/`height`. Always available, updates instantly as
  dependencies change -- not pixel-identical to the real compiled
  output, which is what the artifact viewer below is for.
- `BookStudio.tsx` -- three-column layout: book list, page rail (with
  per-page ready/incomplete badges, the "Compile HTML + PDF" action,
  and -- once a compile succeeds -- the compiled-artifacts panel), and
  page detail (dependency checklist + `BookPagePreview`). The
  artifacts panel embeds `book.html` and `book.pdf` each in their own
  `<iframe>`, plus explicit "Open book.html" / "Open book.pdf" /
  "Open manifest.json" links -- confirmed per the user's own choice
  between an "inline viewer + download links" and "download links
  only" scope for this release.
- `index.ts`, `BookStudio.css`.

`apps/studio/frontend/src/api/bookStudio.ts` -- `compileBook()` and
`bookArtifactUrl()`, mirroring `api/artwork-authoring.ts`'s
fetch-wrapper convention.

## Nav wiring

A new top-level `"books"` entry in `StudioRegistry.ts` (title "Books",
icon `books` -- a new open-book glyph added to `Icon.tsx`, distinct
from `artwork`'s framed-picture glyph), positioned directly before
Compiler: Book Studio composes and previews a book from already-
governed Canon entities, then hands off to the same compiler Compiler
Studio exposes for everything else -- the same "one step before the
pipeline that consumes it" ordering Art already has relative to
Compiler. Wired into `StudioRouter.tsx`'s switch alongside every other
Studio.

## Verification

`npx tsc -b` passes clean across every frontend change.

The backend service can't be exercised through FastAPI directly in
this sandbox (`fastapi`/`pydantic` unimportable -- broken `.venv`
symlinks, the same constraint every backend release in this project
works around), so `book_studio_service.py`'s exact logic was
reimplemented standalone and run for real against the live repository:

- `compile_book("NUM-BOOK-000001")` succeeds, writes the same 15
  files `docs/architecture/BOOK_COMPOSITION_PIPELINE.md`'s own
  verification already confirmed.
- `compile_book("NUM-BOOK-000002")` (a real Book with no `page_ids`
  yet) returns the same "nothing to compile" error
  `BookStudioBookNotFoundError` is built to catch.
- `resolve_artifact("NUM-BOOK-000001", "book.pdf")` resolves the real,
  just-compiled file.
- `resolve_artifact("NUM-BOOK-000001", "does-not-exist.txt")` reports
  not-found rather than crashing.
- `resolve_artifact("NUM-BOOK-000001", "../../../etc/passwd")` is
  correctly rejected by the path-traversal guard.

This closes the gap the user asked about directly: the Book
Composition Pipeline (v0.70.0) was real but entirely invisible in the
Studio UI. It now has the same product treatment Artwork Studio gave
the Artwork Generation Pipeline -- open, inspect, preview, and compile
a book, without touching a terminal.
