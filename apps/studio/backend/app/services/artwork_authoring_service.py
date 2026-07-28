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

from numeria_forge.artwork import pipeline as artwork_pipeline
from numeria_forge.quality import ArtworkQualityEvaluationError, evaluate_artwork_take

from app.core import repository_root
from app.models.artwork_authoring import (
    ArtworkActionResponse,
    ArtworkDetail,
    ArtworkTakeSummary,
    AttachAssetResponse,
    CreateArtworkRequest,
    GenerateArtworkResponse,
    PublishedArtwork,
    QualityReportResponse,
    TakeActionResponse,
    UpdateArtworkRequest,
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


class CharacterNotFoundError(LookupError):
    """No Character exists with the requested id."""


class ArtworkNotFoundError(LookupError):
    """No Artwork exists with the requested id."""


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

        artwork_id = self.next_artwork_id()
        name = request.name or f"{character.name} -- {request.category.title()}"
        slug = slugify(name)

        directory = self._knowledge_root() / "artwork" / f"{artwork_id}-{slug}"

        if directory.exists():
            raise FileExistsError(
                f"Artwork directory already exists: {directory}"
            )

        directory.mkdir(parents=True, exist_ok=False)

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

        try:
            entity_path.write_text(_dump(entity), encoding="utf-8")

            relationship_id = self.next_relationship_id()
            relationship_dir = (
                self._knowledge_root()
                / "relationships"
                / f"{relationship_id}-has_artwork-{slug}"
            )
            relationship_dir.mkdir(parents=True, exist_ok=False)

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
            (relationship_dir / "entity.yaml").write_text(
                _dump(relationship), encoding="utf-8"
            )
        except Exception:
            if entity_path.exists():
                entity_path.unlink()

            if directory.exists() and not any(directory.iterdir()):
                directory.rmdir()

            raise

        graph_service.refresh()

        return PublishedArtwork(
            id=artwork_id,
            name=name,
            path=str(entity_path.relative_to(repository_root())),
            message="Artwork published to the Numeria canon.",
        )

    def get_artwork_detail(self, artwork_id: str) -> ArtworkDetail:
        entity = graph_service.get_entity(artwork_id)

        if entity is None or entity.type != "Artwork":
            raise ArtworkNotFoundError(
                f"No Artwork found with id '{artwork_id}'."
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

        if update.category is not None:
            data["category"] = update.category

        if update.source_prompt is not None:
            data["source_prompt"] = update.source_prompt

        if update.generation_metadata is not None:
            data["generation_metadata"] = update.generation_metadata

        if update.notes is not None:
            data["notes"] = update.notes

        path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()

        return self.get_artwork_detail(artwork_id)

    # --------------------------------------------------- asset attach

    def attach_asset(
        self, artwork_id: str, filename: str, content: bytes
    ) -> AttachAssetResponse:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)

        extension = Path(filename).suffix.lower()

        if extension not in ALLOWED_ASSET_EXTENSIONS:
            raise ValueError(
                f"Unsupported asset extension '{extension}' -- allowed: "
                + ", ".join(sorted(ALLOWED_ASSET_EXTENSIONS))
            )

        directory = path.parent
        asset_filename = f"image{extension}"
        asset_path = directory / asset_filename
        asset_path.write_bytes(content)

        data["image_path"] = asset_filename
        path.write_text(_dump(data), encoding="utf-8")
        graph_service.refresh()

        return AttachAssetResponse(
            id=artwork_id,
            image_path=str(asset_path.relative_to(repository_root())),
            message="Asset attached to the Artwork record.",
        )

    # ------------------------------------------------- review/approve

    def approve_artwork(self, artwork_id: str) -> ArtworkActionResponse:
        path = self._artwork_entity_path(artwork_id)
        data = load_yaml_mapping(path)
        data["approval_status"] = "approved"
        path.write_text(_dump(data), encoding="utf-8")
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

        path.write_text(_dump(data), encoding="utf-8")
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
        path.write_text(_dump(data), encoding="utf-8")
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
            sibling_path.write_text(_dump(sibling_data), encoding="utf-8")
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
            take = artwork_pipeline.publish_take(
                knowledge_root=self._knowledge_root(), take_id=take_id
            )
        except artwork_pipeline.ArtworkPipelineError as exc:
            raise ValueError(str(exc)) from exc

        graph_service.refresh()

        return TakeActionResponse(
            id=take.id,
            approval_status=take.get("approval_status") or "draft",
            published=bool(take.get("published")),
            message=f"Take {take.id} published.",
        )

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


artwork_authoring_service = ArtworkAuthoringService()
