"""Backend for `/api/artwork-authoring` (v0.65.0 -- "Canon Authoring
Studio"). `ArtworkStudio.tsx` (v0.54.0) has always been read-only
against the Canon; this closes the other half of the loop the user
asked for -- Author -> Generate -> Review -> Approve -> Compile ->
Experience -- for `Artwork` records specifically.

Unlike Voice (`voice_authoring_service.py`), there is no separate
"take" entity here to wrap a pipeline around: `Artwork` itself already
*is* the one-record-per-version shape (`approval_status` +
`portrait_slot`, chained by `supersedes` -- see
`docs/architecture/ARTWORK_PIPELINE.md`), so "review and approve
versions" means operating directly on `Artwork` records, and "create a
new version" means creating a new `Artwork` record with `supersedes`
pointing at the one it replaces.

"Attach generated or imported assets" is implemented as a real file
upload, not an image-generation call -- unlike Voice's `forge voice
generate`, none of this release's Artwork bullets asked for actual
image generation, only for attaching whatever asset already exists
(AI-generated elsewhere, or imported), which correctly avoids needing
a network-dependent image API this sandbox could never verify -- the
exact reasoning `LocalToneSynthesizerProvider` documents for audio.
The uploaded file is saved as `image.<ext>` inside the record's own
directory, the same deterministic-naming convention
`numeria_forge.voice.pipeline` established for `audio.<format>`.

v0.67.0 -- "Artwork Generation Pipeline" adds the other path to a live
image: generating a governed, versioned `ArtworkTake` rather than
uploading one. Exactly like `voice_authoring_service`'s own
generate/approve/reject/publish methods, none of this is
reimplemented here -- every one of those calls straight into
`numeria_forge.artwork.pipeline`, the same module `forge artwork`
itself wraps, so Studio and the CLI can never disagree about what
"approved" or "published" means or which hard gates apply.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from numeria_forge.appearance import find_appearance_for_character
from numeria_forge.artwork import pipeline as artwork_pipeline
from numeria_forge.books import find_book_ids_for_scene
from numeria_forge.composition import default_composition_bible_id_for_target_use
from numeria_forge.continuity import (
    ArtworkIdentityEvaluationError,
    evaluate_take_identity,
    record_manual_identity_override,
)
from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.loader import CanonLoader
from numeria_forge.generation.config import load_generation_config
from numeria_forge.generation.defaults import default_registry
from numeria_forge.generation.errors import ProviderNotFoundError
from numeria_forge.generation.provider import DOMAIN_ARTWORK
from numeria_forge.generation.readiness import provider_readiness_report
from numeria_forge.knowledge import CanonicalKnowledgeModel
from numeria_forge.quality import (
    ArtworkQualityEvaluationError,
    default_artwork_quality_profile_id,
    evaluate_artwork_take,
    record_manual_quality_review,
)
from numeria_forge.reference import (
    ReferenceResolutionError,
    find_active_reference_set_for_character,
    resolve_character_reference_set,
)
from numeria_forge.style import default_style_bible_id

from app.core.canon_writes import rewrite_record, studio_canon_write
from app.core import repository_root
from app.models.artwork_authoring import (
    ArtworkActionResponse,
    ArtworkDetail,
    ArtworkPreview,
    ArtworkProviderOption,
    ArtworkTakeSummary,
    AttachAssetResponse,
    CreateArtworkRequest,
    CreativeBriefResponse,
    GenerateArtworkResponse,
    GenerateForSceneTargetRequest,
    GenerateForSceneTargetResponse,
    GenerateForTargetRequest,
    GenerateForTargetResponse,
    GenerationDiagnosticOption,
    IdentityReportResponse,
    ManualIdentityOverrideResponse,
    PublishedArtwork,
    ManualQualityReviewResponse,
    QualityReportResponse,
    RegenerateWithIdentityLockResponse,
    ResolvedBibleStatus,
    SceneIllustrationBriefResponse,
    SceneIllustrationOption,
    SceneParticipant,
    ScenePageContext,
    TakeActionResponse,
    UpdateArtworkRequest,
    UploadTakeResponse,
)
from app.services import graph_service
from app.services.creator_service import load_yaml_mapping, slugify

ARTWORK_ID_PATTERN = re.compile(r"^NUM-ARTWORK-(\d{6})$")
RELATIONSHIP_ID_PATTERN = re.compile(r"^NUM-REL-(\d{6})$")

#: Kept narrow and explicit rather than accepting any extension --
#: these are the formats `<img>` in a browser can render directly,
#: and matches this project's own "prove it renders for real"
#: discipline rather than accepting arbitrary uploaded bytes.
ALLOWED_ASSET_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}

#: v1.6.2 -- "Artwork Generation Experience Polish". Producer-facing
#: names for the two providers this Foundation ships knowing about by
#: id -- kept as a small lookup here (Studio-only presentation detail)
#: rather than a new field on `GenerationProvider` itself, so adding a
#: friendly name for a future provider never requires touching the
#: core plugin interface (see `numeria_forge.api`'s own compatibility-
#: lock policy). A provider id not in this table falls back to a
#: title-cased version of its own id (`_provider_display_name()`
#: below) -- never a raw, unformatted id like the mockup this release
#: fixes explicitly called out.
PROVIDER_DISPLAY_NAMES: dict[str, str] = {
    "placeholder-artwork": "Local Placeholder Renderer",
    "openai-artwork": "OpenAI GPT Image",
}


def _provider_display_name(provider_id: str) -> str:
    if provider_id in PROVIDER_DISPLAY_NAMES:
        return PROVIDER_DISPLAY_NAMES[provider_id]

    return provider_id.replace("-", " ").replace("_", " ").title()


class CharacterNotFoundError(LookupError):
    """No Character exists with the requested id."""


class ArtworkNotFoundError(LookupError):
    """No Artwork exists with the requested id."""


class SceneArtworkNotFoundError(LookupError):
    """v1.6.6 -- "Scene Illustration Generation". No `SceneArtwork`
    exists with the requested id, or it exists but has no resolvable
    `Scene` to build a governed prompt from -- the Scene-illustration
    counterpart to `CharacterNotFoundError`/`ArtworkNotFoundError`."""


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)


class ArtworkAuthoringService:
    def _knowledge_root(self) -> Path:
        return repository_root() / "knowledge"

    def _artwork_entity_path(self, artwork_id: str) -> Path:
        entity = graph_service.get_entity(artwork_id)

        if entity is None or entity.type != "Artwork":
            raise ArtworkNotFoundError(
                f"No Artwork found with id '{artwork_id}'."
            )

        return repository_root() / entity.path

    def next_artwork_id(self) -> str:
        highest = 0

        for entity in graph_service.get_entities():
            if entity.type != "Artwork":
                continue

            match = ARTWORK_ID_PATTERN.fullmatch(entity.id)

            if match:
                highest = max(highest, int(match.group(1)))

        return f"NUM-ARTWORK-{highest + 1:06d}"

    def next_relationship_id(self) -> str:
        highest = 0

        for relationship in graph_service.get_relationships():
            match = RELATIONSHIP_ID_PATTERN.fullmatch(relationship.id)

            if match:
                highest = max(highest, int(match.group(1)))

        return f"NUM-REL-{highest + 1:06d}"

    # ---------------------------------------------------- create/read

    def create_artwork(self, request: CreateArtworkRequest) -> PublishedArtwork:
        character = graph_service.get_entity(request.character_id)

        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{request.character_id}'."
            )

        if request.supersedes is not None:
            superseded = graph_service.get_entity(request.supersedes)

            if superseded is None or superseded.type != "Artwork":
                raise ArtworkNotFoundError(
                    f"No Artwork found with id '{request.supersedes}' "
                    "to supersede."
                )

        with studio_canon_write() as canon_write:
            artwork_id = canon_write.allocate_for_type("Artwork")
            name = request.name or f"{character.name} -- {request.category.title()}"
            slug = slugify(name)

            directory = self._knowledge_root() / "artwork" / f"{artwork_id}-{slug}"

            if directory.exists():
                raise FileExistsError(
                    f"Artwork directory already exists: {directory}"
                )


            entity: dict[str, Any] = {
                "id": artwork_id,
                "name": name,
                "type": "Artwork",
                "status": "CANON",
                "version": "1.0.0",
                "slug": slug,
                "character": {"id": request.character_id},
                "category": request.category,
                "approval_status": "draft",
                "portrait_slot": False,
                "source_prompt": request.source_prompt,
                "generation_metadata": {},
                "supersedes": request.supersedes,
                "image_path": "",
                "notes": request.notes,
            }

            entity_path = directory / "entity.yaml"

            canon_write.write_text(entity_path, _dump(entity))

            relationship_id = canon_write.allocate_for_type("Relationship")
            relationship_dir = (
                self._knowledge_root()
                / "relationships"
                / f"{relationship_id}-has_artwork-{slug}"
            )

            relationship = {
                "id": relationship_id,
                "type": "HAS_ARTWORK",
                "status": "CANON",
                "version": "1.0.0",
                "source": {
                    "id": request.character_id,
                    "type": "Character",
                    "name": character.name,
                },
                "target": {
                    "id": artwork_id,
                    "type": "Artwork",
                    "name": name,
                },
                "description": f"{character.name}'s {name}.",
            }
            canon_write.write_text(relationship_dir / "entity.yaml",
                _dump(relationship), encoding="utf-8"
            )

        graph_service.refresh()

        return PublishedArtwork(
            id=artwork_id,
            name=name,
            path=str(entity_path.relative_to(repository_root())),
            message="Artwork published to the Numeria canon.",
        )

    def get_artwork_detail(self, artwork_id: str) -> ArtworkDetail:
        # v1.6.6 -- "Scene Illustration Generation". Also accepts a
        # `SceneArtwork` slot id -- `ArtworkTakeSummary`'s own fields
        # (image/generation/quality/validation, all open dicts) and
        # every take action below (approve/reject/publish, already
        # generic by `take_id`) already work identically for a scene-
        # illustration take, so the Studio's Result Card/History can
        # reuse this exact same detail endpoint for both Generation
        # Modes with zero further backend branching.
        entity = graph_service.get_entity(artwork_id)

        if entity is None or entity.type not in ("Artwork", "SceneArtwork"):
            raise ArtworkNotFoundError(
                f"No Artwork or SceneArtwork found with id '{artwork_id}'."
            )

        takes = artwork_pipeline.list_takes(
            knowledge_root=self._knowledge_root(),
            artwork_id=artwork_id,
        )

        take_summaries = [
            ArtworkTakeSummary(
                id=take.id,
                name=take.get("name") or take.id,
                approval_status=take.get("approval_status") or "draft",
                published=bool(take.get("published")),
                image=take.get("image") or {},
                validation=take.get("validation") or {},
                generation=take.get("generation") or {},
                quality=take.get("quality") or {},
                identity_evaluation=take.get("identity_evaluation") or {},
                notes=take.get("notes") or "",
            )
            for take in takes
        ]

        published_take_id = next(
            (take.id for take in take_summaries if take.published), None
        )

        return ArtworkDetail(
            id=entity.id,
            name=entity.name,
            character_id=(entity.data.get("character") or {}).get("id"),
            category=entity.data.get("category") or "",
            approval_status=entity.data.get("approval_status") or "draft",
            portrait_slot=bool(entity.data.get("portrait_slot")),
            source_prompt=entity.data.get("source_prompt") or "",
            generation_metadata=entity.data.get("generation_metadata") or {},
            supersedes=entity.data.get("supersedes"),
            image_path=entity.data.get("image_path") or "",
            notes=entity.data.get("notes") or "",
            takes=take_summaries,
            published_take_id=published_take_id,
        )

    # ------------------------------------------------------- update

    def update_artwork(
        self, artwork_id: str, update: UpdateArtworkRequest
    ) -> ArtworkDetail:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)

        # v1.28.0 -- "Artwork Take Studio", Draft Workflow Rename action.
        # `name` was previously write-once at creation time
        # (`CreateArtworkRequest.name`) -- this is the first path that
        # can change it after the fact.
        if update.name is not None:
            data["name"] = update.name

        if update.category is not None:
            data["category"] = update.category

        if update.source_prompt is not None:
            data["source_prompt"] = update.source_prompt

        if update.generation_metadata is not None:
            data["generation_metadata"] = update.generation_metadata

        if update.notes is not None:
            data["notes"] = update.notes

        rewrite_record(path, _dump(data), data.get("id"))
        graph_service.refresh()

        return self.get_artwork_detail(artwork_id)

    # --------------------------------------------------- asset attach

    def attach_asset(
        self, artwork_id: str, filename: str, content: bytes
    ) -> AttachAssetResponse:
        path = self._artwork_entity_path(artwork_id)

        extension = Path(filename).suffix.lower()

        if extension not in ALLOWED_ASSET_EXTENSIONS:
            raise ValueError(
                f"Unsupported asset extension '{extension}' -- allowed: "
                + ", ".join(sorted(ALLOWED_ASSET_EXTENSIONS))
            )

        directory = path.parent
        asset_filename = f"image{extension}"
        asset_path = directory / asset_filename

        # A6: the uploaded file and the Artwork record change in one
        # CanonWrite; the record is re-read under the lock.
        with studio_canon_write() as canon_write:
            data = load_yaml_mapping(path)
            canon_write.write_media(asset_path, content)
            data["image_path"] = asset_filename
            rewrite_record(path, _dump(data), data.get("id"))
        graph_service.refresh()

        return AttachAssetResponse(
            id=artwork_id,
            image_path=str(asset_path.relative_to(repository_root())),
            message="Asset attached to the Artwork record.",
        )

    # ----------------------------------------------- take-level upload

    def upload_take(
        self,
        artwork_id: str,
        filename: str,
        content: bytes,
        uploaded_by: str | None = None,
    ) -> UploadTakeResponse:
        """v1.28.0 -- "Artwork Take Studio", Upload Artwork. Deliberately
        NOT built on `attach_asset()` above: that method writes straight
        to the Artwork record's `image_path`, bypassing the entire
        Draft -> Review -> Approve -> Publish take pipeline every
        generated image already goes through. A producer uploading
        their own file deserves the same governed lifecycle a generated
        take gets -- draft by default, approvable, publishable, kept in
        history, never silently live -- not a shortcut around it. This
        calls the new `artwork_pipeline.create_upload_take()`, the
        upload counterpart to `generate_take()`, and returns the same
        shape `generate_for_target()` does so the Studio's "after
        Generate" and "after Upload" rendering can share one code path."""

        try:
            result = artwork_pipeline.create_upload_take(
                knowledge_root=self._knowledge_root(),
                artwork_id=artwork_id,
                filename=filename,
                image_bytes=content,
                uploaded_by=uploaded_by,
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            error = ValueError(str(exc))
            if exc.code:
                error.code = exc.code  # type: ignore[attr-defined]
            raise error from exc

        graph_service.refresh()

        return UploadTakeResponse(
            take_id=result.take_id,
            image_path=str(result.image_path.relative_to(repository_root())),
            width=result.width,
            height=result.height,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
        )

    # ------------------------------------------------- review/approve

    def approve_artwork(self, artwork_id: str) -> ArtworkActionResponse:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)
        data["approval_status"] = "approved"
        rewrite_record(path, _dump(data), data.get("id"))
        graph_service.refresh()

        return ArtworkActionResponse(
            id=artwork_id,
            approval_status="approved",
            portrait_slot=bool(data.get("portrait_slot")),
            message=f"Artwork {artwork_id} approved.",
        )

    def reject_artwork(self, artwork_id: str, reason: str) -> ArtworkActionResponse:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)
        data["approval_status"] = "rejected"
        data["portrait_slot"] = False

        if reason:
            data["notes"] = reason

        rewrite_record(path, _dump(data), data.get("id"))
        graph_service.refresh()

        return ArtworkActionResponse(
            id=artwork_id,
            approval_status="rejected",
            portrait_slot=False,
            message=f"Artwork {artwork_id} rejected.",
        )

    def set_portrait_slot(
        self, artwork_id: str, enabled: bool
    ) -> ArtworkActionResponse:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)

        if enabled and data.get("approval_status") != "approved":
            raise ValueError(
                f"Artwork '{artwork_id}' must be approved before it can "
                "become the character's portrait slot "
                f"(current status: {data.get('approval_status')!r})."
            )

        data["portrait_slot"] = enabled
        rewrite_record(path, _dump(data), data.get("id"))
        graph_service.refresh()

        if enabled:
            character_id = (data.get("character") or {}).get("id")

            if character_id:
                self._unset_sibling_portrait_slots(character_id, keep=artwork_id)

        return ArtworkActionResponse(
            id=artwork_id,
            approval_status=data.get("approval_status") or "draft",
            portrait_slot=enabled,
            message=(
                f"Artwork {artwork_id} "
                + ("set as portrait slot." if enabled else "unset as portrait slot.")
            ),
        )

    def _unset_sibling_portrait_slots(self, character_id: str, keep: str) -> None:
        """Mirrors `voice_authoring_service`'s own
        `_unset_sibling_line_slots` -- selecting one Artwork as a
        character's portrait unselects any other Artwork of that same
        character that previously held the slot, so at most one is
        ever selected, matching `ArtworkValidator`'s ambiguous-slot
        check."""

        changed = False

        for entity in graph_service.get_entities():
            if entity.type != "Artwork" or entity.id == keep:
                continue

            if (entity.data.get("character") or {}).get("id") != character_id:
                continue

            if not entity.data.get("portrait_slot"):
                continue

            sibling_path = repository_root() / entity.path
            sibling_data = load_yaml_mapping(sibling_path)
            sibling_data["portrait_slot"] = False
            rewrite_record(sibling_path, _dump(sibling_data), sibling_data.get("id"))
            changed = True

        if changed:
            graph_service.refresh()


    # ------------------------------------------- generate/review/publish

    def generate_artwork(self, artwork_id: str) -> GenerateArtworkResponse:
        self._artwork_entity_path(artwork_id)  # existence check

        # v0.98.0 -- resolved through the same Generation Provider
        # Registry `_artwork_generate_handler()` (v0.96.0) and `forge
        # artwork generate` (v0.97.0) already use, rather than a
        # hardcoded `DeterministicRenderProvider()` -- this endpoint
        # is the "Regenerate" action the new Asset Management Studio
        # calls, and it must honor whichever provider `numeria.yaml`
        # actually configures, not silently ignore it.
        from numeria_forge.generation.config import load_generation_config
        from numeria_forge.generation.defaults import default_registry
        from numeria_forge.generation.provider import DOMAIN_ARTWORK

        generation_config = load_generation_config(repository_root())
        provider = default_registry().get_default(DOMAIN_ARTWORK, config=generation_config)
        self._require_ready(provider, generation_config)

        try:
            result = artwork_pipeline.generate_take(
                knowledge_root=self._knowledge_root(),
                artwork_id=artwork_id,
                provider=provider.legacy_artwork_provider,
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return GenerateArtworkResponse(
            take_id=result.take_id,
            image_path=str(result.image_path.relative_to(repository_root())),
            width=result.width,
            height=result.height,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
        )

    def approve_take(self, take_id: str) -> TakeActionResponse:
        try:
            take = artwork_pipeline.approve_take(
                knowledge_root=self._knowledge_root(), take_id=take_id
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} approved.",
        )

    def reject_take(self, take_id: str, reason: str) -> TakeActionResponse:
        try:
            take = artwork_pipeline.reject_take(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                reason=reason,
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} rejected.",
        )

    def publish_take(self, take_id: str) -> TakeActionResponse:
        try:
            publish_result = artwork_pipeline.publish_take_with_result(
                knowledge_root=self._knowledge_root(), take_id=take_id
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        take = publish_result.take
        graph_service.refresh()

        # v1.6.6 -- "Scene Illustration Generation". A published take
        # is the "live image" for whatever slot it fulfills -- for a
        # Character `Artwork` slot that's always been enough (nothing
        # else derives from it at build time), but for a `SceneArtwork`
        # slot a Book's own compiled `build/books/<book_id>/` snapshot
        # depends on it (see `books.resolver.resolve_book()`) and never
        # updates itself. Recompiling here, as a side effect of the
        # exact same Publish click, is what actually makes "Publish ->
        # Book immediately shows the new image" true rather than
        # requiring a producer to separately remember to run Book
        # Studio's own Compile action afterwards. A recompile failure
        # here is never allowed to undo the publish that already
        # succeeded -- it's surfaced as a `books_refreshed=False` (the
        # message below stays silent about it; the Book Studio's own
        # Compile action remains available to retry by hand).
        #
        # v1.9.1 -- "Published Scene Artwork Propagation Fix". Every
        # Book depending on this take's Scene is now reported back as
        # `affected_books`, whether or not its recompile actually
        # succeeded, plus a `books_refreshed` flag that's only ever
        # true when every one of them did -- this is what lets Studio
        # show "Book updated -- <title> now uses Take <n>" directly off
        # this one response instead of guessing.
        affected_book_ids, recompiled_book_ids = (
            self._affected_and_recompiled_books(take)
        )
        books_refreshed = bool(affected_book_ids) and set(
            recompiled_book_ids
        ) == set(affected_book_ids)

        message = f"Take {take.id} published."
        if recompiled_book_ids:
            book_titles = self._book_titles(recompiled_book_ids)
            # Matches the user's own example wording exactly: "Take
            # 000027" is the take's own numeric id suffix (`NUM-
            # ARTTAKE-000027` -> `000027`), not its per-slot attempt
            # number -- the id is what a producer sees everywhere else
            # in Studio (take history, media URLs), so it's the least
            # ambiguous thing to put in a success toast.
            take_label = take.id.rsplit("-", 1)[-1]
            updates = ", ".join(
                f"{book_titles.get(book_id, book_id)} now uses Take "
                f"{take_label}"
                for book_id in recompiled_book_ids
            )
            message = f"Book updated -- {updates}."

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=message,
            recompiled_book_ids=recompiled_book_ids,
            parent_kind=publish_result.parent_kind,
            parent_id=publish_result.parent_id,
            affected_books=affected_book_ids,
            books_refreshed=books_refreshed,
        )

    def _affected_and_recompiled_books(self, take) -> tuple[list[str], list[str]]:
        """v1.6.6, extended v1.9.1. `([], [])` for every ordinary
        Character Artwork publish (the overwhelmingly common case) --
        only does real work when `take` fulfills a `SceneArtwork` slot
        that's actually composed into at least one Book's own
        page_ids. Reuses Book Studio's own `compile_book()` (the exact
        same entry point `CompileBooksStage` and `forge book compile`
        call) rather than reimplementing compilation here, so a
        Studio-triggered recompile can never disagree with a manual
        one. Returns `(affected_book_ids, recompiled_book_ids)` --
        the first is every Book that depends on this take's Scene
        regardless of recompile outcome, the second is the subset that
        actually recompiled successfully."""

        slot_id = (take.get("artwork") or {}).get("id")
        if not slot_id:
            return [], []

        canon = CanonLoader().load(self._knowledge_root())
        slot = canon.entities.get(slot_id)
        if slot is None or slot.type != "SceneArtwork":
            return [], []

        scene_id = (slot.get("scene") or {}).get("id")
        if not scene_id:
            return [], []

        model = CanonicalKnowledgeModel.build_from_root(self._knowledge_root())
        book_ids = list(find_book_ids_for_scene(scene_id, model.query))

        recompiled: list[str] = []
        for book_id in book_ids:
            try:
                from app.services.book_studio_service import compile_book as _studio_compile_book

                result = _studio_compile_book(book_id)
            except Exception:
                # Never let a recompile failure roll back the publish
                # that already succeeded above -- see this method's
                # own docstring.
                continue
            if result.success:
                recompiled.append(book_id)

        return book_ids, recompiled

    def _book_titles(self, book_ids: list[str]) -> dict[str, str]:
        """v1.9.1. Best-effort `book_id -> title` lookup for the
        Publish success message -- falls back to the bare id for any
        Book record missing a `title` (or missing entirely, which
        should never happen for an id `find_book_ids_for_scene()`
        itself just returned, but this stays defensive rather than
        crashing a publish response over display text)."""

        canon = CanonLoader().load(self._knowledge_root())
        titles: dict[str, str] = {}
        for book_id in book_ids:
            book = canon.entities.get(book_id)
            if book is not None:
                titles[book_id] = book.get("title") or book.name or book_id
        return titles

    def evaluate_take_quality(
        self, take_id: str, quality_profile_id: str | None = None
    ) -> QualityReportResponse:
        """v1.4.0 -- "Artwork Quality Gate Foundation". Re-run the
        quality gate for one take, writing a fresh `quality:` block --
        the Studio's own "re-evaluate" action, backed by the exact
        same `evaluate_artwork_take()` `forge artwork quality
        evaluate` itself calls."""

        try:
            report = evaluate_artwork_take(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                quality_profile_id=quality_profile_id,
            )
        except ArtworkQualityEvaluationError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return QualityReportResponse(take_id=take_id, report=report.to_dict())

    def record_manual_quality_review(
        self, take_id: str, reason: str, reviewed_by: str | None
    ) -> ManualQualityReviewResponse:
        """v1.14.3 -- "Artwork Quality Evaluation Transparency". The
        governed fallback the release's own spec calls for: a producer
        records that they reviewed a take by eye, most usefully when the
        automated evaluator errored (`quality.status == "ERROR"`) or no
        Quality Profile could be resolved at all. Never touches the
        take's own automated `status`/`checks`/`error` -- only adds a
        `manual_review:` block alongside them, so a take reviewed this
        way still honestly reports `ERROR` afterward, now with a
        recorded human judgment next to it."""

        try:
            manual_review = record_manual_quality_review(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                reviewed_by=reviewed_by or "unknown",
                reason=reason,
            )
        except ArtworkQualityEvaluationError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return ManualQualityReviewResponse(take_id=take_id, manual_review=manual_review)

    # --------------------------------- v1.16.0 Character Identity Lock

    def evaluate_take_identity(
        self, take_id: str, continuity_profile_id: str | None = None
    ) -> IdentityReportResponse:
        """v1.16.0 -- "Character Identity Consistency for Production".
        Re-run Character Identity Continuity evaluation for one take,
        writing a fresh `identity_evaluation:` block -- the Studio's
        own "re-evaluate" action, backed by the exact same
        `evaluate_take_identity()` `forge artwork identity evaluate`
        itself calls. Field-for-field the identity sibling of
        `evaluate_take_quality()` above; the two evaluation systems
        never share state."""

        try:
            report = evaluate_take_identity(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                continuity_profile_id=continuity_profile_id,
            )
        except ArtworkIdentityEvaluationError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return IdentityReportResponse(take_id=take_id, report=report.to_dict())

    def record_manual_identity_override(
        self, take_id: str, character_id: str, reason: str, reviewed_by: str | None
    ) -> ManualIdentityOverrideResponse:
        """v1.16.0's own governed manual-override fallback -- a
        producer submits an override with a reason for one
        Character's identity continuity result within a take. Never
        touches that Character's own automated `status`/`score`/
        `drift` -- only adds an `override:` sub-block alongside them,
        so the take's own `identity_evaluation.characters[]` entry
        still honestly reports its automated result, now with a
        recorded human judgment (and `effective_status: "overridden"`)
        next to it."""

        try:
            override = record_manual_identity_override(
                knowledge_root=self._knowledge_root(),
                take_id=take_id,
                character_id=character_id,
                reviewed_by=reviewed_by or "unknown",
                reason=reason,
            )
        except ArtworkIdentityEvaluationError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return ManualIdentityOverrideResponse(
            take_id=take_id, character_id=character_id, override=override
        )

    def regenerate_with_identity_lock(
        self, take_id: str
    ) -> RegenerateWithIdentityLockResponse:
        """v1.16.0's own "Regenerate with Identity Lock" action --
        distinct from the plain `generate_artwork()`/`generate_for_
        target()` "Generate" actions above: creates a brand-new
        ArtworkTake for the same slot `take_id` belongs to, reusing
        its own creative brief but re-resolving each participating
        Character's *current* governing identity reference, and links
        the new take back to `take_id` as regeneration provenance.
        Resolved through the exact same Generation Provider Registry
        every other generation path in this service already uses."""

        generation_config = load_generation_config(repository_root())
        registry = default_registry()

        try:
            provider = registry.get_default(DOMAIN_ARTWORK, config=generation_config)
        except ProviderNotFoundError as exc:
            raise ValueError(str(exc)) from exc

        self._require_ready(provider, generation_config)

        try:
            result = artwork_pipeline.regenerate_with_identity_lock(
                knowledge_root=self._knowledge_root(),
                failed_take_id=take_id,
                provider=provider.legacy_artwork_provider,
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return RegenerateWithIdentityLockResponse(
            take_id=result.take_id,
            regenerated_from_take_id=take_id,
            image_path=str(result.image_path.relative_to(repository_root())),
            width=result.width,
            height=result.height,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
        )

    # ------------------------------------- v1.6.1 Generation Experience

    def _bible_status_from_id(
        self, canon: Canon, entity_id: str | None
    ) -> ResolvedBibleStatus:
        """Shared by every row of the Resolved Canon checklist below:
        an id that failed to resolve at all (`None`) means "not
        authored yet" -- the same quiet-if-absent meaning every
        `_resolve_optional_*` helper in `artwork.pipeline` already
        gives it. An id that resolves to a real entity reports its
        `name`/`version`; the (practically unreachable, since these
        ids come from this Foundation's own `default_*`/`find_*`
        lookups a moment earlier) case of an id that no longer
        resolves is still handled defensively rather than raising."""

        if not entity_id:
            return ResolvedBibleStatus(resolved=False)

        entity = canon.entities.get(entity_id)
        if entity is None:
            return ResolvedBibleStatus(resolved=False)

        return ResolvedBibleStatus(
            resolved=True,
            id=entity.id,
            name=str(entity.get("name") or entity.id),
            version=str(entity.get("version") or ""),
        )

    def _appearance_status(self, canon: Canon, character_id: str) -> ResolvedBibleStatus:
        """v1.8.0 -- "Character Appearance Approval & Publishing
        Workflow" (Diagnostics section). Same as `_bible_status_from_id()`
        for the happy path, but when this Character has *no* CANON
        Appearance Bible, checks for a DRAFT one before giving up --
        surfaces it as `draft_id`/`draft_name` so the Studio can render
        "Character Appearance is Draft. Approve the Appearance Bible
        before it can govern portrait generation." with a one-click
        "Open Appearance Bible" action, instead of the generic "Not
        authored yet" every other unresolved row shows."""

        resolved_id = find_appearance_for_character(character_id, canon=canon)
        status = self._bible_status_from_id(canon, resolved_id)
        if status.resolved:
            return status

        draft = next(
            (
                entity
                for entity in canon.by_type("CharacterAppearance")
                if entity.get("status") == "DRAFT"
                and isinstance(entity.get("character"), dict)
                and str(entity.get("character", {}).get("id") or "").strip()
                == character_id
            ),
            None,
        )
        if draft is None:
            return status

        return ResolvedBibleStatus(
            resolved=False,
            draft_id=draft.id,
            draft_name=str(draft.get("name") or draft.id),
        )

    def _require_ready(self, provider, generation_config) -> None:
        """v1.6.3 -- "Real Provider Readiness". Server-side pre-flight
        gate: refuses to attempt generation with a provider that isn't
        actually ready, regardless of *how* that provider was chosen
        -- an explicit `request.provider_id` from the Studio, an
        explicit `numeria.yaml` default, or the registry's own
        readiness-aware fallback. This exists because none of those
        three paths alone guarantees readiness: a caller can name any
        registered provider explicitly (ready or not), and
        `numeria.yaml`'s own explicit preference is deliberately
        honored by `GenerationProviderRegistry.get_default()` even
        when the configured provider isn't ready (see that method's
        own docstring -- "an explicit preference is authoritative
        here"), specifically so the *report* can surface it rather
        than silently substitute something else. This method is what
        turns "surfaced" into "blocked" at the one place that matters
        -- immediately before a real generation attempt -- so the spec's
        own requirement ("prevent generation with a non-ready
        provider") holds no matter which of the three paths a caller
        took to get here, not just the Studio's own UI-level
        gating."""

        readiness = provider.readiness(config=generation_config)
        if readiness.ready:
            return

        reasons = "; ".join(d.message for d in readiness.diagnostics)
        # v1.6.4 -- "First Real Image". Prefixed with the stable
        # `generation.provider-not-ready` code -- the one diagnostic
        # code in the spec's own 10-code table that isn't emitted by
        # a provider's own `generate()` (see `openai_artwork.py`'s
        # updated module docstring), because refusing generation
        # before it's even attempted is this method's job, not the
        # provider's.
        raise ValueError(
            f"generation.provider-not-ready: Cannot generate artwork "
            f"with '{provider.provider_id}': provider is not ready"
            + (f" ({reasons})" if reasons else ".")
        )

    def _artwork_providers(self) -> list[ArtworkProviderOption]:
        """Every registered provider that supports the `artwork`
        domain, plus which one is the resolved default -- exactly the
        same readiness report `generate_for_target()`'s own pre-flight
        gate below reads, so this list can never disagree with what
        generation itself will actually allow.

        v1.6.3 -- "Real Provider Readiness" replaces the old "every
        listed provider is ready by construction" assumption (true
        before this release, when a real provider like
        `OpenAIArtworkProvider` only ever registered when its
        credentials already existed) with a real per-provider
        `ready`/`provider_kind`/`diagnostics` computed by
        `provider_readiness_report()` -- the same function
        `/api/generation/providers/artwork` itself calls. A non-ready
        provider still appears here (per the spec's own "Provider
        Selector Behavior": "a non-ready option may remain visible for
        diagnostics, but it must not be selectable for generation") --
        the Studio is responsible for rendering it disabled, not this
        method for omitting it."""

        registry = default_registry()
        generation_config = load_generation_config(repository_root())
        report = provider_readiness_report(
            registry, DOMAIN_ARTWORK, config=generation_config
        )

        return [
            ArtworkProviderOption(
                provider_id=readiness.provider_id,
                provider_version=(
                    registry.get(readiness.provider_id).provider_version
                    if readiness.registered
                    else None
                ),
                display_name=readiness.display_name or _provider_display_name(readiness.provider_id),
                ready=readiness.ready,
                provider_kind=readiness.provider_kind,
                is_default=readiness.default,
                supports_reference_images=readiness.capabilities.supports_reference_images,
                diagnostics=[
                    GenerationDiagnosticOption(
                        code=diagnostic.code,
                        severity=diagnostic.severity.value,
                        message=diagnostic.message,
                        provider_id=diagnostic.provider_id,
                    )
                    for diagnostic in readiness.diagnostics
                ],
            )
            for readiness in report.providers
        ]

    def _find_existing_artwork_slot(
        self, character_id: str, category: str
    ) -> str | None:
        """Read-only sibling of `_find_or_create_artwork_slot()` --
        looks for an existing Artwork slot for this exact (Character,
        Artwork Type) pair but never creates one. Used by
        `get_creative_brief()` to build a `current_artwork` preview
        *before* a producer has clicked Generate; `generate_for_target()`
        itself still calls the find-or-create version below, so this
        method never influences what generation actually does."""

        for entity in graph_service.get_entities():
            if entity.type != "Artwork":
                continue
            if (entity.data.get("character") or {}).get("id") != character_id:
                continue
            if entity.data.get("category") != category:
                continue
            return entity.id

        return None

    def _artwork_preview(self, artwork_id: str | None) -> ArtworkPreview | None:
        """v1.6.2. The take the Studio should show as this Target's
        "current" artwork: the published take if one exists, otherwise
        the most recently generated take of any status (so a Target
        that has only ever been rejected still shows *something*
        rather than nothing), otherwise `None` (a slot exists but has
        no takes yet -- rare, but possible for a manually-created
        Artwork record that was never generated against)."""

        if not artwork_id:
            return None

        takes = artwork_pipeline.list_takes(
            knowledge_root=self._knowledge_root(), artwork_id=artwork_id
        )

        if not takes:
            return None

        published = next((take for take in takes if take.get("published")), None)
        chosen = published or takes[-1]

        return ArtworkPreview(
            artwork_id=artwork_id,
            take_id=chosen.id,
            published=bool(chosen.get("published")),
            approval_status=chosen.get("approval_status") or "draft",
        )

    def get_creative_brief(
        self,
        character_id: str,
        category: str,
        scene_plan_id: str | None = None,
    ) -> CreativeBriefResponse:
        """The "Resolved Creative Brief": exactly what
        `artwork.pipeline.generate_take()` would auto-resolve for this
        Character right now, computed the same way (the same public
        `default_*`/`find_*` lookups the pipeline itself calls) but
        *before* anything is generated, so the Studio can show a
        producer what governs their next click. `composition` always
        resolves against `target_use="portrait"` -- every category
        this pipeline generates today builds through
        `build_portrait_prompt()`, which hardcodes that same
        `target_use` regardless of the Artwork slot's own `category`
        (see `generate_take()`'s own call site) -- so resolving
        against anything else here would show a checklist that
        doesn't match what generation itself actually uses."""

        canon = CanonLoader().load(self._knowledge_root())

        character = canon.entities.get(character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{character_id}'."
            )

        style_status = self._bible_status_from_id(canon, default_style_bible_id(canon))
        appearance_status = self._appearance_status(canon, character_id)
        composition_status = self._bible_status_from_id(
            canon,
            default_composition_bible_id_for_target_use(canon, "portrait"),
        )
        reference_set_status = self._bible_status_from_id(
            canon, find_active_reference_set_for_character(character_id, canon=canon)
        )
        quality_status = self._bible_status_from_id(
            canon, default_artwork_quality_profile_id(canon)
        )
        scene_plan_status = self._bible_status_from_id(canon, scene_plan_id)

        existing_artwork_id = self._find_existing_artwork_slot(character_id, category)

        return CreativeBriefResponse(
            character_id=character.id,
            character_name=str(character.get("name") or character.id),
            category=category,
            scene_plan=scene_plan_status,
            style=style_status,
            appearance=appearance_status,
            composition=composition_status,
            reference_set=reference_set_status,
            quality_profile=quality_status,
            providers=self._artwork_providers(),
            current_artwork=self._artwork_preview(existing_artwork_id),
        )

    def _find_or_create_artwork_slot(
        self, character_id: str, category: str, character_name: str
    ) -> str:
        """The Target section's whole point is that a producer never
        sees or supplies an Artwork id -- this resolves one
        automatically: reuse the existing Artwork slot for this exact
        (Character, Artwork Type) pair if one already exists (so
        "Generate" a second time for the same target adds another
        take/attempt to the same slot's own history, matching the
        Git-like "Attempt 1 / Attempt 2 / ..." model), or create a
        fresh one via the same `create_artwork()` this module already
        exposes for the manual authoring path."""

        existing = self._find_existing_artwork_slot(character_id, category)
        if existing is not None:
            return existing

        created = self.create_artwork(
            CreateArtworkRequest(
                character_id=character_id,
                category=category,
                name=f"{character_name} -- {category.title()}",
                source_prompt="",
                notes="",
            )
        )
        return created.id

    def generate_for_target(
        self, request: GenerateForTargetRequest
    ) -> GenerateForTargetResponse:
        """The single "Generate Artwork" action the new Studio flow
        calls: Target (Character + Artwork Type, optional ScenePlan)
        in, a real governed take out -- no Artwork id, no prompt, no
        provider choice required from the caller. Finds or creates the
        Artwork slot, resolves whichever provider was requested (or
        the domain default), generates through the exact same
        `artwork_pipeline.generate_take()` every other call site in
        this Foundation uses, and returns the resolved brief alongside
        the take so the Studio never needs a second round trip to
        render the "after generation" card."""

        # v1.9.2 -- "Scene Illustration Generation UX Fix". `generation_mode`
        # is optional (every caller before this release omits it, and
        # still means exactly what it always meant: Character Artwork,
        # because that is what this endpoint does). A caller that does
        # supply it and gets it wrong -- asserting "scene_illustration"
        # against the one endpoint that has never generated anything but
        # Character Artwork -- is a real, catchable mistake, not a
        # generic 400; see `generate_for_scene_target()`'s mirror-image
        # check below for the other direction.
        if request.generation_mode is not None and request.generation_mode != "character_artwork":
            error = ValueError(
                "generation_mode must be 'character_artwork' for "
                f"/generate-for-target (got {request.generation_mode!r})."
            )
            error.code = "artwork.generation.invalid-type-for-mode"  # type: ignore[attr-defined]
            raise error

        canon = CanonLoader().load(self._knowledge_root())
        character = canon.entities.get(request.character_id)
        if character is None or character.type != "Character":
            raise CharacterNotFoundError(
                f"No Character found with id '{request.character_id}'."
            )
        character_name = str(character.get("name") or character.id)

        artwork_id = self._find_or_create_artwork_slot(
            request.character_id, request.category, character_name
        )

        registry = default_registry()
        generation_config = load_generation_config(repository_root())
        if request.provider_id:
            try:
                provider = registry.get(request.provider_id)
            except ProviderNotFoundError as exc:
                raise ValueError(str(exc)) from exc
        else:
            try:
                provider = registry.get_default(
                    DOMAIN_ARTWORK, config=generation_config
                )
            except ProviderNotFoundError as exc:
                raise ValueError(str(exc)) from exc

        self._require_ready(provider, generation_config)

        try:
            result = artwork_pipeline.generate_take(
                knowledge_root=self._knowledge_root(),
                artwork_id=artwork_id,
                provider=provider.legacy_artwork_provider,
                scene_plan_id=request.scene_plan_id,
                # v1.28.0 -- "Artwork Take Studio", AI Prompt Editor.
                # `seed` is the one field an Artwork Take Studio user
                # can edit and regenerate from -- everything else
                # about the prompt stays governed. `generate_take()`
                # already `setdefault("seed", attempt_number)`s when
                # absent, so passing `None` here (the common case, no
                # seed override requested) is identical to today's
                # behavior.
                generation_params=(
                    {"seed": request.seed} if request.seed is not None else None
                ),
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            # v1.7.0 -- "Canon-Governed Character-Scene Selection".
            # This is the one `generate_take()` call site in this
            # service that ever passes a `scene_plan_id`, so it is the
            # only place `ArtworkPipelineError.code` can be
            # `artwork.character-not-in-scene`. Every other raise site
            # in `generate_take()` still has `code=None`, so `error`
            # below carries no `.code` for them -- identical behavior
            # to before this release. Attaching `.code` directly to
            # the `ValueError` instance (rather than a new exception
            # class) is enough for the router below to read it back
            # with a plain `getattr`, without teaching every other
            # `except ValueError` call site in this Foundation about a
            # new type.
            error = ValueError(str(exc))
            if exc.code:
                error.code = exc.code  # type: ignore[attr-defined]
            raise error from exc

        graph_service.refresh()

        brief = self.get_creative_brief(
            request.character_id, request.category, request.scene_plan_id
        )

        return GenerateForTargetResponse(
            artwork_id=artwork_id,
            take_id=result.take_id,
            image_path=str(result.image_path.relative_to(repository_root())),
            width=result.width,
            height=result.height,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
            provider_id=provider.provider_id,
            provider_version=provider.provider_version,
            brief=brief,
        )

    # ------------------------------------- v1.6.6 Scene Illustration Generation

    def _resolve_scene_page_context(self, scene_id: str, canon: Canon) -> ScenePageContext:
        """A Scene's placement inside a Book, resolved purely for
        display -- scans `BookPage` entities (a simple direct-pointer
        entity type, no relationship traversal needed, mirroring
        `books.resolver.resolve_book()`'s own approach to the same
        data) for the first one whose `scene.id` matches. Returns an
        all-`None` context when the Scene hasn't been placed into any
        Book's `page_ids` yet -- common, not an error."""

        for page in canon.by_type("BookPage"):
            if (page.get("scene") or {}).get("id") != scene_id:
                continue

            book_id = (page.get("book") or {}).get("id")
            book = canon.entities.get(book_id) if book_id else None
            book_title = None
            if book is not None:
                book_title = str(book.get("title") or book.get("name") or book.id)

            layout_id = (page.get("layout") or {}).get("id")
            layout = canon.entities.get(layout_id) if layout_id else None
            layout_name = str(layout.get("name") or layout.id) if layout is not None else None

            return ScenePageContext(
                book_id=book_id,
                book_title=book_title,
                page_number=page.get("page_number"),
                layout_name=layout_name,
            )

        return ScenePageContext()

    def _scene_participants(self, scene, canon: Canon) -> list[SceneParticipant]:
        """Display list for the Scene Illustration brief/picker. As of
        v1.17.0 -- "Visual Reference-Driven Scene Generation" -- this
        also resolves each participant's active `CharacterReferenceSet`
        (auto-discovery only, mirroring `generate_scene_take()`'s own
        resolution), purely so the Studio can show the same published
        artwork the pipeline will actually anchor generation to, before
        a producer clicks Generate. Resolution failures are swallowed
        per-participant (`reference_set_id`/`reference_take_id` simply
        stay `None`) -- this is a read-only preview list, so one
        Character's malformed reference set should never break the
        whole picker."""

        participants: list[SceneParticipant] = []
        for character_id in scene.get("participants") or []:
            character = canon.entities.get(character_id)
            name = (
                str(character.get("name") or character_id)
                if character is not None
                else str(character_id)
            )

            reference_set_id: str | None = None
            reference_take_id: str | None = None
            reference_role: str | None = None
            try:
                resolved_id = find_active_reference_set_for_character(
                    character_id, canon=canon
                )
                if resolved_id is not None:
                    resolved_set = resolve_character_reference_set(
                        resolved_id, canon=canon
                    )
                    reference_set_id = resolved_set.reference_set_id
                    if resolved_set.references:
                        first_asset = resolved_set.references[0]
                        reference_take_id = first_asset.artwork_take_id
                        reference_role = first_asset.role
            except ReferenceResolutionError:
                pass

            participants.append(
                SceneParticipant(
                    id=character_id,
                    name=name,
                    reference_set_id=reference_set_id,
                    reference_take_id=reference_take_id,
                    reference_role=reference_role,
                )
            )
        return participants

    def list_scene_illustration_targets(self) -> list[SceneIllustrationOption]:
        """Every CANON `SceneArtwork` slot whose own `scene.id`
        resolves to a real CANON `Scene` -- the Scene Illustration
        Generation Mode's own picker. A `SceneArtwork` with no
        resolvable Scene is silently skipped rather than raised here
        -- this is a list endpoint, not a single-target lookup, so one
        malformed record should never break the whole picker."""

        canon = CanonLoader().load(self._knowledge_root())
        options: list[SceneIllustrationOption] = []

        for scene_artwork in canon.by_type("SceneArtwork"):
            if scene_artwork.get("status") != "CANON":
                continue

            scene_id = (scene_artwork.get("scene") or {}).get("id")
            scene = canon.entities.get(scene_id) if scene_id else None
            if scene is None or scene.type != "Scene" or scene.get("status") != "CANON":
                continue

            options.append(
                SceneIllustrationOption(
                    scene_id=scene.id,
                    scene_name=str(scene.get("name") or scene.id),
                    scene_artwork_id=scene_artwork.id,
                    participants=self._scene_participants(scene, canon),
                    page_context=self._resolve_scene_page_context(scene.id, canon),
                )
            )

        options.sort(key=lambda option: option.scene_artwork_id)
        return options

    def get_scene_illustration_brief(
        self, scene_artwork_id: str
    ) -> SceneIllustrationBriefResponse:
        """The Scene Illustration counterpart to `get_creative_brief()`
        -- exactly what `artwork.pipeline.generate_scene_take()` would
        auto-resolve for this `SceneArtwork` slot right now, computed
        the same way (`_bible_status_from_id()` against the same
        public `default_*` lookups the pipeline itself calls) but
        before anything is generated. Narrower than the Character
        brief by design: `generate_scene_take()` only ever resolves
        Style, Composition (against `target_use="scene_illustration"`),
        and a Quality Profile -- there is no Appearance, Reference Set,
        or ScenePlan concept for a scene-illustration target."""

        canon = CanonLoader().load(self._knowledge_root())

        scene_artwork = canon.entities.get(scene_artwork_id)
        if scene_artwork is None or scene_artwork.type != "SceneArtwork":
            raise SceneArtworkNotFoundError(
                f"No SceneArtwork found with id '{scene_artwork_id}'."
            )

        scene_id = (scene_artwork.get("scene") or {}).get("id")
        scene = canon.entities.get(scene_id) if scene_id else None
        if scene is None or scene.type != "Scene":
            raise SceneArtworkNotFoundError(
                f"SceneArtwork '{scene_artwork_id}' has no resolvable Scene "
                f"(scene.id={scene_id!r})."
            )

        style_status = self._bible_status_from_id(canon, default_style_bible_id(canon))
        composition_status = self._bible_status_from_id(
            canon,
            default_composition_bible_id_for_target_use(canon, "scene_illustration"),
        )
        quality_status = self._bible_status_from_id(
            canon, default_artwork_quality_profile_id(canon)
        )

        return SceneIllustrationBriefResponse(
            scene_id=scene.id,
            scene_name=str(scene.get("name") or scene.id),
            scene_artwork_id=scene_artwork.id,
            participants=self._scene_participants(scene, canon),
            page_context=self._resolve_scene_page_context(scene.id, canon),
            style=style_status,
            composition=composition_status,
            quality_profile=quality_status,
            providers=self._artwork_providers(),
            current_artwork=self._artwork_preview(scene_artwork.id),
        )

    def generate_for_scene_target(
        self, request: GenerateForSceneTargetRequest
    ) -> GenerateForSceneTargetResponse:
        """The Scene Illustration Generation Mode's own "Generate"
        action -- mirrors `generate_for_target()` field-for-field
        except: no Artwork-slot find-or-create step (a `SceneArtwork`
        slot is a producer-selected, pre-existing Canon record -- this
        release never creates one), and generation calls
        `artwork_pipeline.generate_scene_take()` rather than
        `generate_take()`, exactly as `forge artwork generate --scene`
        would (see `numeria_forge.commands.artwork` for the CLI
        counterpart, out of this release's own scope)."""

        # v1.9.2 -- see the mirror-image check in `generate_for_target()`
        # above.
        if request.generation_mode is not None and request.generation_mode != "scene_illustration":
            error = ValueError(
                "generation_mode must be 'scene_illustration' for "
                f"/scene-illustration/generate (got {request.generation_mode!r})."
            )
            error.code = "artwork.generation.invalid-type-for-mode"  # type: ignore[attr-defined]
            raise error

        canon = CanonLoader().load(self._knowledge_root())
        scene_artwork = canon.entities.get(request.scene_artwork_id)
        if scene_artwork is None or scene_artwork.type != "SceneArtwork":
            # v1.9.2 -- tagged with the spec's own recommended
            # diagnostic code alongside the pre-existing, unchanged
            # `SceneArtworkNotFoundError` -- the router below still
            # maps this exception type to 404 either way (see
            # `except SceneArtworkNotFoundError`), `.code` just travels
            # along on the exception instance for any caller that
            # wants the stable string rather than only the human
            # message.
            not_found = SceneArtworkNotFoundError(
                f"No SceneArtwork found with id '{request.scene_artwork_id}'."
            )
            not_found.code = "artwork.generation.scene-artwork-not-found"  # type: ignore[attr-defined]
            raise not_found

        registry = default_registry()
        generation_config = load_generation_config(repository_root())
        if request.provider_id:
            try:
                provider = registry.get(request.provider_id)
            except ProviderNotFoundError as exc:
                raise ValueError(str(exc)) from exc
        else:
            try:
                provider = registry.get_default(
                    DOMAIN_ARTWORK, config=generation_config
                )
            except ProviderNotFoundError as exc:
                raise ValueError(str(exc)) from exc

        self._require_ready(provider, generation_config)

        try:
            result = artwork_pipeline.generate_scene_take(
                knowledge_root=self._knowledge_root(),
                scene_artwork_id=request.scene_artwork_id,
                provider=provider.legacy_artwork_provider,
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        brief = self.get_scene_illustration_brief(request.scene_artwork_id)

        return GenerateForSceneTargetResponse(
            scene_artwork_id=request.scene_artwork_id,
            take_id=result.take_id,
            image_path=str(result.image_path.relative_to(repository_root())),
            width=result.width,
            height=result.height,
            validation_passed=result.validation.passed,
            validation_reasons=list(result.validation.reasons),
            provider_id=provider.provider_id,
            provider_version=provider.provider_version,
            brief=brief,
        )



artwork_authoring_service = ArtworkAuthoringService()
