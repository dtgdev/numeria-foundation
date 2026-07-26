# Book Composition Pipeline (v0.70.0)

## What this is

Every prior release built the pieces a book needs -- `Book` and
`Scene` (v0.19.0's Story Graph), narrative structure and atmosphere
(v0.63.0's Story Cinematics), governed character artwork (v0.67.0's
Artwork Generation Pipeline), Production Planning's `Page`/`Shot`/
`Sequence` for animation staging (v0.48.0). None of them compiled a
book. This release closes that gap: four new entity types
(`BookPage`, `SceneArtwork`, `Narration`, `PageLayout`), a compiler
stage (`CompileBooksStage`) that resolves and composes them against
live Canon data, and two real output formats -- HTML and a hand-rolled
PDF -- written to `build/books/<book_id>/`.

The governing principle, unchanged from the release brief: **a book
page is composition, not duplicated content**. A `BookPage` never
contains prose, an image path, or markup -- it references the `Scene`,
`Narration`, `PageLayout`, and (indirectly, via the `Scene`'s
`SceneArtwork`) `ArtworkTake` entities that already exist in the
Canon, and the compiler resolves and assembles them fresh on every
run. `BookReferenceIntegrityValidator` (below) enforces this as a
real, checked rule, not just a convention.

## Scope decisions

The user's original spec (reproduced in full in the release plan) was
intentionally larger than what actually shipped. Three deliberate
narrowings, all confirmed with the user before implementation:

1. **Six scenes, not eight.** Book 1 ("The Adventures of Detective
   Derivative") has exactly six real, pre-existing canonical `Scene`
   entities (`NUM-SCN-000001` through `NUM-SCN-000006`). Rather than
   fabricate two more scenes to hit the spec's illustrative "eight-page"
   number, the proof-of-concept book uses all six real scenes and
   nothing invented.
2. **`Scene` reused as-is, not duplicated.** The spec's field list for
   a story "Scene" already exists on the real `Scene` type (`summary`,
   `participants`, `location`, plus v0.46.0's Scene Production Card and
   v0.63.0's Story Cinematics fields). A `BookPage` points at these
   existing `Scene` records via `COMPOSES_SCENE` rather than a new,
   parallel scene-like type.
3. **`Series` dropped.** The spec listed `Book.series` as a pointer to
   a new `Series` entity. `Book.series` is currently a plain string,
   read directly by real, working code (`build_explorer_service.py`'s
   `BookDetail.series: str | None`, `BooksTab.tsx`'s description line).
   `Series` isn't in the spec's own Definition of Done, so it wasn't
   built this release -- `Book.series` is untouched.

## The four new entity types

All four are brand-new Canon entity types, registered in
`domain/canon/prefixes.py` (`PREFIX_BY_TYPE` and
`REQUIRED_FIELDS_BY_TYPE`) and `knowledge/ontology/relationship-types.yaml`
the same way every entity type before them was.

### `BookPage` (prefix `NUM-BOOKPAGE`, `knowledge/book-pages/`)

One page of a compiled book. Deliberately has no content fields of its
own -- only pointers.

```yaml
id: NUM-BOOKPAGE-000001
name: Page 1 -- Derivative Meets Delta
type: BookPage
status: CANON
version: 1.0.0
slug: page-01-num-scn-000001

book:
  id: NUM-BOOK-000001
page_number: 1
scene:
  id: NUM-SCN-000001
layout:
  id: NUM-LAYOUT-000001
narration:
  id: NUM-NARR-000001
```

`BookReferenceIntegrityValidator` (below) hard-forbids `image_path`,
`narration_text`, `character_description`, `scene_description`,
`html`, and `css` ever appearing on a `BookPage` record -- these are
exactly the fields that would turn "compose" into "duplicate."

### `SceneArtwork` (prefix `NUM-SCNART`, `knowledge/scene-artwork/`)

A scene's illustration *requirement* -- distinct from a `Scene`
itself and distinct from a character's `Artwork` portrait slot
(v0.52.0/v0.67.0). `published_take` is deliberately optional: a
`SceneArtwork` can exist as an unfulfilled requirement before any
`ArtworkTake` has been generated for it, mirroring `Artwork`'s own
draft-before-fulfilled shape.

```yaml
id: NUM-SCNART-000001
name: Derivative Meets Delta -- Scene Illustration
type: SceneArtwork
status: CANON
version: 1.0.0
slug: derivative-meets-delta-illustration

scene:
  id: NUM-SCN-000001
category: pose
artwork_slot: primary-scene-illustration
published_take:
  id: NUM-ARTTAKE-000005
```

### `Narration` (prefix `NUM-NARR`, `knowledge/narrations/`)

The approved reading text for a `Scene` -- real prose, not a pointer
to prose living somewhere else.

```yaml
id: NUM-NARR-000001
name: Derivative Meets Delta -- Narration
type: Narration
status: CANON
version: 1.0.0
slug: derivative-meets-delta-narration

scene:
  id: NUM-SCN-000001
text: >
  Derivative stood at the edge of the garden and looked, but nothing
  seemed new. Then a calm voice said, 'Look again -- slower this
  time.' It was Delta. She was not in a hurry. She just wanted him to
  notice.
reading_level: grade-3
word_count: 44
approval_status: approved
```

### `PageLayout` (prefix `NUM-LAYOUT`, `knowledge/page-layouts/`)

A reusable visual-composition template -- authored directly, not
generated, the same simple shape `Location`/`Concept` use. `regions`
is a percentage-based (0-100) layout grid; both the HTML and PDF
renderers read the same `regions` block, so a layout change affects
both output formats identically.

```yaml
id: NUM-LAYOUT-000002
name: Split Artwork and Text
type: PageLayout
status: CANON
version: 1.0.0
slug: split-artwork-text

template: split-artwork-text
regions:
  artwork: {x: 0, y: 0, width: 60, height: 100}
  narration: {x: 64, y: 10, width: 32, height: 80}
```

The proof-of-concept book uses three layouts: `full-bleed-overlay-caption`
(the opening page), `split-artwork-text` (the four interior story
pages), and `full-bleed-lower-caption` (the closing page) -- three
reusable templates driving six pages, not six near-identical
one-off records.

## The relationship model

Eight new relationship types, registered in
`knowledge/ontology/relationship-types.yaml` alongside the existing
`HAS_ARTWORK_TAKE`:

| Relationship | Source | Target |
|---|---|---|
| `HAS_BOOK_PAGE` | `Book` | `BookPage` |
| `COMPOSES_SCENE` | `BookPage` | `Scene` |
| `USES_LAYOUT` | `BookPage` | `PageLayout` |
| `USES_NARRATION` | `BookPage` | `Narration` |
| `HAS_SCENE_ARTWORK` | `Scene` | `SceneArtwork` |
| `HAS_NARRATION` | `Scene` | `Narration` |
| `USES_ARTWORK_TAKE` | `SceneArtwork` | `ArtworkTake` |
| `MAY_HAVE_VOICE_LINE` | `Narration` | `VoiceLine` |

None of these reuse an existing relationship *name* for a different
source/target pair -- the ontology's one-name-one-pair rule
(discovered during design) meant `HAS_BOOK_PAGE` couldn't reuse
`HAS_PAGE` (Production Planning's `Page` type) and `USES_ARTWORK_TAKE`
couldn't reuse `HAS_ARTWORK_TAKE` (`Artwork -> ArtworkTake`), even
though both pairs are conceptually similar.

Every pointer field on the four new types (`BookPage.scene`,
`SceneArtwork.published_take`, and so on) is dual-modeled -- present
both as an embedded `{id: ...}` field and as a formal relationship
edge, the same redundant-but-consistent convention every other Canon
type already follows. The compiler's own resolution (below) always
walks the formal edges, never the embedded pointers directly.

## Canon resolution

`numeria_forge.books.resolver.resolve_book()` walks three chains for
every page, using `KnowledgeQuery.related()` (formal edges) rather
than reading embedded pointer fields:

```
BookPage --COMPOSES_SCENE--> Scene --HAS_SCENE_ARTWORK--> SceneArtwork
                                                                |
                                                    USES_ARTWORK_TAKE
                                                                |
                                                                v
                                                          ArtworkTake (must be published + approved)

BookPage --USES_NARRATION--> Narration (must be approved, non-empty text)

BookPage --USES_LAYOUT--> PageLayout
```

Any missing edge, duplicate page number, non-contiguous page
numbering, unapproved narration, or unpublished/unapproved artwork
take produces an ERROR-severity `Diagnostic` and the whole book fails
to compile -- the same "no orphan lessons allowed" all-or-nothing rule
`CompiledLesson` already established: a book with one broken page
never produces a partially-composed output.

## The compiler pipeline

```
numeria_forge/books/
    models.py     -- BookCompositionError, ComposedBookPage, CompiledBook
    resolver.py   -- resolve_book(): ResolveBookStage + ValidateBookCompositionStage combined
    composer.py   -- compose_book(): resolved refs -> immutable ComposedBookPage view models
    renderer.py   -- render_book_html(): book.html + pages/page-NNN.html
    pdf.py        -- build_book_pdf(): hand-rolled, stdlib-only PDF writer
    pipeline.py   -- compile_book(): the one high-level entry point every caller uses
```

`resolver.py` and `renderer.py`/`pdf.py` are separated from the spec's
own five-stage naming (`ResolveBookStage`, `ValidateBookCompositionStage`,
`ComposeBookPagesStage`, `RenderBookHtmlStage`, `RenderBookPdfStage`)
because a page's validity is entirely a function of whether its
references resolve to publishable Canon state -- there's nothing a
separate validation pass finds that resolution doesn't already
discover while walking the graph. Mirrors `numeria_forge.lessons
.resolve_lesson()`'s own resolve-and-validate-together shape.

`compile_book()` is the single function both `CompileBooksStage` (the
real compiler pipeline, wired into `FoundationCompiler` right after
`CompileCurriculumStage`) and the `forge book compile`/`inspect` CLI
commands call -- one pipeline module, multiple callers, the same shape
`numeria_forge.artwork.pipeline` already established.

`CompileBooksStage` iterates every `Book` entity; a `Book` with no
`page_ids` is silently skipped (not an error -- most books haven't
been composed yet). Only `NUM-BOOK-000001` has `page_ids` today, so a
real compile reports `books_considered: 1, books_compiled: 1,
books_skipped_no_pages: 3, books_failed: 0, pages_compiled: 6`.

## Output package

```
build/books/NUM-BOOK-000001/
    book.html
    book.pdf
    manifest.json
    pages/
        page-001.html ... page-006.html
    assets/
        scene-artwork/
            NUM-ARTTAKE-000005.png ... NUM-ARTTAKE-000010.png
```

`manifest.json` is every page's full traceability back to its source
Canon entities and media hash -- deliberately no wall-clock timestamp
field, so two compiles of the same unchanged Canon produce
byte-identical JSON (Compiler Law #1):

```json
{
  "book_id": "NUM-BOOK-000001",
  "title": "The Adventures of Detective Derivative",
  "page_count": 6,
  "pages": [
    {
      "page_id": "NUM-BOOKPAGE-000001",
      "page_number": 1,
      "scene_id": "NUM-SCN-000001",
      "scene_artwork_id": "NUM-SCNART-000001",
      "narration_id": "NUM-NARR-000001",
      "layout_id": "NUM-LAYOUT-000001",
      "artwork_take_id": "NUM-ARTTAKE-000005",
      "artwork_sha256": "9a0e0af3...",
      "artwork_width": 256,
      "artwork_height": 256,
      "character_ids": ["NUM-CHR-000001", "NUM-CHR-000002"]
    }
  ]
}
```

## The hand-rolled PDF

No PDF library can be installed in this environment, so `pdf.py`
writes a minimal valid PDF directly with only `zlib`/`struct`/`hashlib`
-- the exact same "hand-roll it, control both ends" precedent
`DeterministicRenderProvider` already set for PNG encoding
(v0.67.0). `_PdfWriter` tracks real byte offsets for every indirect
object, writes a correct xref table and trailer, and a `patch()`
method resolves forward references (a page needs the Pages tree's
object number before the Pages array itself is known). Each page's
artwork is a `/Subtype /Image` XObject with a hand-rolled PNG decoder
(`_png_scanlines_to_rgb()`) feeding raw, zlib-recompressed RGB sample
bytes -- decoding only the exact narrow PNG subset
`DeterministicRenderProvider` itself ever produces (8-bit RGB
truecolor, no interlace, single IDAT, filter-type-byte 0 per row),
the same "we control both ends" reasoning applied on the decode side.
Body text uses the standard Helvetica font (no embedding needed) via
plain content-stream operators (`BT`/`Tf`/`Td`/`Tj`/`ET`), with a
small word-wrapper (`_wrap_text()`) sizing lines against the page's
narration region width. No `/CreationDate` or `/ID` -- both would
break determinism.

## Scene illustration generation: extending, not duplicating, `forge artwork`

A `SceneArtwork`'s illustration is a real, generated, reviewed,
approved, published `ArtworkTake` -- the exact same entity type
v0.67.0 built for character portraits, reused rather than duplicated.
The existing `generate_take()`/`build_portrait_prompt()` pair is
tightly coupled to a `Character` + portrait `Artwork` slot, so this
release adds a parallel pair scoped to scenes:

- `build_scene_prompt()` (`artwork/prompt.py`) composes a governed
  prompt from a `Scene`'s own real Canon fields -- `summary` +
  `visual_action` (the Scene Production Card, v0.46.0) plus
  `atmosphere` (time of day, weather, mood -- Story Cinematics,
  v0.63.0) -- framed as a wide, full-scene illustration rather than a
  single-character portrait. Same governed-fields-only discipline,
  gated on `scene.status == CANON`, never a free-typed override.
- `generate_scene_take()` (`artwork/pipeline.py`) mirrors
  `generate_take()` field-for-field, except it resolves a `Scene` via
  a `SceneArtwork`'s `scene` pointer and records the fulfillment
  relationship as `USES_ARTWORK_TAKE` instead of `HAS_ARTWORK_TAKE`.

Crucially, `approve_take()`, `reject_take()`, and `publish_take()` are
reused completely unchanged -- none of them assume the take's own
`artwork: {id: ...}` pointer resolves to an `Artwork`-typed entity,
they only ever read/write by `take_id` or filter existing takes by
that one generic pointer value. The take's own `artwork` field is
reused generically here as "the slot this take fulfills," already
true of character-portrait takes before this release.

## The five validators

`domain/canon/validation/book_composition.py`, all opt-in
(`default_enabled=False`, mirroring `ArtworkGenerationValidator`/
`VoiceGenerationValidator`'s own "advisory, not default" reasoning for
a still-small proof-of-concept), all WARNING severity. They check the
*composition-time state* of BookPage/SceneArtwork/Narration/PageLayout
records independently of whether any given `Book` has actually been
compiled yet -- complementary to, not a replacement for,
`resolve_book()`'s own ERROR-severity compile-time gates.

Because `ValidationContext` deliberately carries only a `Canon` (no
`KnowledgeQuery`/relationship-graph access -- confirmed by reading
`domain/canon/validation/context.py` in full), all five read only
`entity.data`'s embedded pointer fields, never the formal relationship
edges `resolve_book()` uses.

- **`BookCompositionValidator`** (`canon.book-composition.integrity`)
  -- every `Book.page_ids` entry resolves to a real `BookPage`, no
  duplicate page ids or page numbers, numbering is contiguous from 1,
  and each `BookPage.book` pointer agrees with the `Book` that lists
  it.
- **`BookMediaValidator`** (`canon.book-media.unpublished-artwork`) --
  every `SceneArtwork.published_take` (when set) resolves to a real,
  published, approved `ArtworkTake` whose image file exists on disk;
  flags a `Scene` used by some `BookPage` that has no `SceneArtwork`
  at all, or one with no resolved take yet.
- **`BookNarrationValidator`** (`canon.book-narration.incomplete`) --
  an approved `Narration`'s text is non-empty and it declares a
  `reading_level`; a recorded `word_count` matches the text's actual
  word count.
- **`BookLayoutValidator`** (`canon.book-layout.invalid-template`) --
  a `PageLayout.template` is one of the three registered templates;
  its `regions` block declares both an `artwork` and a `narration`
  region with sane 0-100 percentage coordinates.
- **`BookReferenceIntegrityValidator`**
  (`canon.book-reference-integrity.embedded-content`) -- rejects any
  of `image_path`, `narration_text`, `character_description`,
  `scene_description`, `html`, `css` appearing on a `BookPage`.

## CLI

`forge book compile <book_id>` / `forge book inspect <book_id>` /
`forge book validate` -- thin wrappers over `numeria_forge.books` and
the five validators, mirroring `forge artwork`/`forge voice`'s shape.
`typer` isn't importable in this sandbox (broken `.venv` symlinks), so
the CLI module itself couldn't be exercised directly; every function
it calls (`compile_book()`, `resolve_book()`, the five validators) was
instead verified by direct call, per this repository's established
sandbox-constraint workaround.

## Proof-of-concept: Book 1, six pages

All six real, pre-existing `Scene` entities for "The Adventures of
Detective Derivative" (`NUM-SCN-000001` through `NUM-SCN-000006`) were
composed into a complete six-page book: 6 `SceneArtwork` records, 6
real `ArtworkTake`s generated via `generate_scene_take()` and taken
through the full generate -> approve -> publish workflow, 6 approved
`Narration` records (grade-3 reading level prose, written from each
scene's own `summary`/`visual_action` fields -- not fabricated from
scratch), 3 `PageLayout` templates, 6 `BookPage` records, and `Book
1`'s new `page_ids` field listing them in order. 24 new relationship
entities wire it all together.

## Verification

**Resolution**: `resolve_book("NUM-BOOK-000001", ...)` against the
live Canon resolves all 6 pages with zero diagnostics -- every
`Scene`/`SceneArtwork`/`ArtworkTake`/`Narration`/`PageLayout`
reference present and valid.

**Real compile, twice, byte-diffed**: `compile_book()` run twice
independently (fresh `CanonicalKnowledgeModel` each time) against two
separate output directories produces 15 files each run; `diff -rq`
between the two runs reports zero differences. `sha256sum` on
`book.pdf`/`book.html`/`manifest.json` matches exactly, satisfying
Compiler Law #1.

**Full compiler integration**: a real, direct
`FoundationCompiler().compile()` run against the live repository
succeeds (`success: True`, 0 ERROR diagnostics) and reports
`CompileBooksStage` metrics of `books_considered: 1, books_compiled:
1, books_skipped_no_pages: 3, books_failed: 0, pages_compiled: 6`.
The real `build/books/NUM-BOOK-000001/` package this run wrote is
byte-identical (`sha256sum` match on `book.pdf` and `manifest.json`)
to the standalone `compile_book()` runs above -- proving the compiler
stage and the CLI/direct-call path produce identical output.

**PDF structural validity**: `qpdf --check build/books/.../book.pdf`
reports no syntax or stream-encoding errors. `pdftotext -layout`
extracts each page's narration text correctly, including the escaped
apostrophes in dialogue. `pypdf.PdfReader` confirms 6 pages, each
with exactly one embedded 256x256 image -- matching
`DeterministicRenderProvider`'s real output dimensions.

**Validators**: all five run cleanly against the real, complete
content (0 diagnostics total). A negative test -- injecting a
forbidden `html` field into a scratch copy of `NUM-BOOKPAGE-000001`
-- confirms `BookReferenceIntegrityValidator` correctly flags exactly
one violation. A full default-profile `forge validate`-equivalent run
(the five book validators are opt-in, so excluded from this count)
reports the same 61 diagnostics (59 orphan warnings + 2 duplicate-
concept warnings, 0 errors) as before this release's content was
authored -- confirming none of the 24 new entities introduced an
orphan or a regression.

## What this deliberately doesn't do

- No `Series` entity (see "Scope decisions" above).
- No CLI exercise through `typer` itself (sandbox constraint, not a
  release gap -- every underlying function is verified directly).
- No cloud PDF/HTML rendering pipeline -- both renderers are
  hand-rolled and stdlib-only, matching this repository's existing
  "control both ends" precedent for generated media.
- Scoped to Book 1's six real scenes; Books 2-4 have no `page_ids` yet
  and are silently skipped by `CompileBooksStage`, exactly as
  designed.

This closes the gap the release thesis named: Numeria no longer
stores a finished book as a document. It stores governed knowledge
(`Scene`), story text (`Narration`), media (`ArtworkTake` via
`SceneArtwork`), and layout (`PageLayout`) entities, and compiles
them into a book -- the same architectural step that, without
duplicating or rewriting any of that source content, can later
produce interactive books, narrated read-alongs, classroom slides, or
translated editions from the exact same Canon.
