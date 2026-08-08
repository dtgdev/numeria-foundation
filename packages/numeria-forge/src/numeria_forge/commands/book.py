"""`forge book` -- the v0.70.0 ("Book Composition Pipeline") CLI
surface: compile a Book's ordered `page_ids` into `build/books/<id>/`
(HTML + PDF + manifest.json), inspect a Book's resolved composition
without writing anything, or run the five opt-in book validators
(`domain/canon/validation/book_composition.py`) against every
BookPage/SceneArtwork/Narration/PageLayout entity in the Canon.
Mirrors `forge artwork`/`forge voice`'s shape: thin CLI wrapper over a
package (`numeria_forge.books`) that does the real work, so nothing
here has business logic of its own.

    forge book compile   -- resolve, compose, render, and write one
                             Book to build/books/<id>/
    forge book inspect   -- resolve_book() only, no writes -- see
                             every page's diagnostics before compiling
    forge book validate  -- run the five book validators against the
                             whole Canon (not scoped to one Book)
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from numeria_forge.commands._shared import resolve_knowledge_root

console = Console()

book_app = typer.Typer(
    help="Compile, inspect, and validate governed Books.",
    no_args_is_help=True,
)

PATH_HELP = (
    "Foundation root (containing numeria.yaml), a directory containing "
    "knowledge/, or a knowledge root itself. Defaults to the current "
    "directory."
)


def _knowledge_root(path: Path | None) -> Path:
    target = path if path is not None else Path.cwd()
    return resolve_knowledge_root(target)


def _diagnostic_dict(diagnostic) -> dict:
    return {
        "severity": diagnostic.severity.value,
        "code": diagnostic.code,
        "message": diagnostic.message,
        "location": str(diagnostic.location) if diagnostic.location else None,
    }


def _print_diagnostics(diagnostics) -> None:
    from numeria_forge.diagnostics import Severity

    for diagnostic in diagnostics:
        color = "red" if diagnostic.severity == Severity.ERROR else "yellow"
        console.print(
            f"  [bold {color}]{diagnostic.severity.value}[/bold {color}] "
            f"{diagnostic.code}: {diagnostic.message}"
        )


# --------------------------------------------------------------- compile


@book_app.command("compile")
def compile_command(
    book_id: str = typer.Argument(..., help="The Book id, e.g. NUM-BOOK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    output: Path = typer.Option(
        None,
        "--output",
        help="Output root for build/books/. Defaults to <knowledge_root>/../build/books.",
    ),
    formats: str = typer.Option(
        "html,pdf",
        "--formats",
        help="Comma-separated output formats to write: html, pdf, or both.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve BOOK_ID's ordered `page_ids`, compose every page against
    live Canon state, and write `book.html`, `pages/*.html`,
    `book.pdf`, and `manifest.json` to `build/books/BOOK_ID/`. Fails
    (exit code 1) if any page has an ERROR-severity diagnostic --
    matches `CompileBooksStage`'s own compiler-time behavior exactly,
    since both call the same `compile_book()`."""

    from numeria_forge.books import compile_book, BookCompositionError
    from numeria_forge.books.manuscript import (
        compile_manuscript,
        is_manuscript_book,
    )
    from numeria_forge.knowledge import CanonicalKnowledgeModel

    knowledge_root = _knowledge_root(path)
    output_root = output if output is not None else knowledge_root.parent / "build" / "books"
    requested_formats = frozenset(f.strip() for f in formats.split(",") if f.strip())

    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    # v4.40.0 -- route by the Book's real shape: `page_ids` books take
    # the v0.70 picture-book pipeline; Scene-draft books (Story
    # Architect model) take the manuscript compile. One command, both
    # production forms.
    book_entity = model.query.get(book_id)

    try:
        if book_entity is not None and book_entity.type == "Book" and is_manuscript_book(book_entity):
            result = compile_manuscript(
                query=model.query,
                book_id=book_id,
                output_root=output_root,
            )
        else:
            result = compile_book(
                query=model.query,
                book_id=book_id,
                output_root=output_root,
                formats=requested_formats,
            )
    except BookCompositionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "book_id": result.book_id,
                "success": result.success,
                "diagnostics": [_diagnostic_dict(d) for d in result.diagnostics],
                "written_paths": [str(p) for p in result.written_paths],
            }
        )
    else:
        if result.success:
            console.print(f"[bold green]Compiled[/bold green] {result.book_id}")
            console.print(f"  {len(result.written_paths)} file(s) written to {output_root / book_id}")
        else:
            console.print(f"[bold red]Failed to compile[/bold red] {result.book_id}")
        if result.diagnostics:
            _print_diagnostics(result.diagnostics)

    if not result.success:
        raise typer.Exit(code=1)


# --------------------------------------------------------------- inspect


@book_app.command("inspect")
def inspect_command(
    book_id: str = typer.Argument(..., help="The Book id, e.g. NUM-BOOK-000001."),
    path: Path = typer.Option(None, "--path", help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Resolve BOOK_ID's composition (`resolve_book()`) without
    writing anything -- see every page's resolved Scene/SceneArtwork/
    Narration/PageLayout and every diagnostic before running a real
    `forge book compile`."""

    from numeria_forge.books.resolver import resolve_book
    from numeria_forge.books.models import BookCompositionError
    from numeria_forge.knowledge import CanonicalKnowledgeModel

    knowledge_root = _knowledge_root(path)
    model = CanonicalKnowledgeModel.build_from_root(knowledge_root)

    try:
        resolved = resolve_book(book_id, model.query)
    except BookCompositionError as error:
        console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1) from error

    if as_json:
        console.print_json(
            data={
                "book_id": resolved.book.id,
                "title": resolved.book.get("title") or resolved.book.get("name"),
                "pages": [
                    {
                        "page_id": page.book_page.id,
                        "page_number": page.page_number,
                        "scene_id": page.scene.id if page.scene else None,
                        "scene_artwork_id": page.scene_artwork.id if page.scene_artwork else None,
                        "artwork_take_id": page.artwork_take.id if page.artwork_take else None,
                        "narration_id": page.narration.id if page.narration else None,
                        "layout_id": page.layout.id if page.layout else None,
                    }
                    for page in resolved.pages
                ],
                "diagnostics": [_diagnostic_dict(d) for d in resolved.diagnostics],
            }
        )
        return

    title = resolved.book.get("title") or resolved.book.get("name") or resolved.book.id
    console.print(f"[bold]{resolved.book.id}[/bold] -- {title}")
    console.print(f"  {len(resolved.pages)} page(s) declared")
    console.print()

    for page in resolved.pages:
        status = "[bold green]resolved[/bold green]" if all(
            (page.scene, page.scene_artwork, page.artwork_take, page.narration, page.layout)
        ) else "[bold yellow]incomplete[/bold yellow]"
        console.print(f"  page {page.page_number}: {page.book_page.id}  {status}")
        console.print(f"    scene:         {page.scene.id if page.scene else '-'}")
        console.print(f"    scene_artwork: {page.scene_artwork.id if page.scene_artwork else '-'}")
        console.print(f"    artwork_take:  {page.artwork_take.id if page.artwork_take else '-'}")
        console.print(f"    narration:     {page.narration.id if page.narration else '-'}")
        console.print(f"    layout:        {page.layout.id if page.layout else '-'}")

    if resolved.diagnostics:
        console.print()
        console.print(f"[bold]{len(resolved.diagnostics)} diagnostic(s)[/bold]")
        _print_diagnostics(resolved.diagnostics)


# -------------------------------------------------------------- validate


@book_app.command("validate")
def validate_command(
    path: Path = typer.Argument(None, help=PATH_HELP),
    as_json: bool = typer.Option(False, "--json", help="Emit the result as JSON."),
) -> None:
    """Run the five book validators (`BookCompositionValidator`,
    `BookMediaValidator`, `BookNarrationValidator`, `BookLayoutValidator`,
    `BookReferenceIntegrityValidator`) against the whole Canon --
    every BookPage/SceneArtwork/Narration/PageLayout entity, not
    scoped to one Book. All five are opt-in (`default_enabled=False`
    in the registry), so this command explicitly `include`s them
    rather than relying on `forge validate`'s default profile --
    matches `forge artwork`/`forge voice` having no separate
    `validate` subcommand of their own only because their own
    generation validators are exercised through `forge validate
    --include`; this one is spelled out as its own command since the
    spec calls for `forge book validate` explicitly."""

    from numeria_forge.domain.canon.loader import CanonLoader
    from numeria_forge.domain.canon.validation.context import ValidationContext
    from numeria_forge.domain.canon.validation.registry import build_default_registry

    BOOK_VALIDATOR_IDS = frozenset(
        {
            "canon.book-composition.integrity",
            "canon.book-media.unpublished-artwork",
            "canon.book-narration.incomplete",
            "canon.book-layout.invalid-template",
            "canon.book-reference-integrity.embedded-content",
        }
    )

    knowledge_root = _knowledge_root(path)
    canon = CanonLoader().load(knowledge_root)
    registry = build_default_registry()
    validators = registry.active_pipeline(include=BOOK_VALIDATOR_IDS)
    context = ValidationContext(canon=canon)

    all_diagnostics = []
    for validator in validators:
        if validator.name not in BOOK_VALIDATOR_IDS:
            continue
        result = validator.validate(context)
        all_diagnostics.extend(result.diagnostics)

    if as_json:
        console.print_json(data=[_diagnostic_dict(d) for d in all_diagnostics])
    else:
        if not all_diagnostics:
            console.print("[bold green]No issues found.[/bold green]")
        else:
            console.print(f"[bold]{len(all_diagnostics)} diagnostic(s)[/bold]")
            _print_diagnostics(all_diagnostics)

    from numeria_forge.diagnostics import Severity

    if any(d.severity == Severity.ERROR for d in all_diagnostics):
        raise typer.Exit(code=1)
