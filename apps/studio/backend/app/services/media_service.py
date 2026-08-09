"""Resolves a `VoiceLine`/`VoiceTake`/`Artwork`/`ArtworkTake` Canon
record to the one real media file it points to (v0.66.0 -- "Static
Media Serving"; extended in v0.67.0 -- "Artwork Generation Pipeline").

The whole point of this module is that `/api/media/{entity_type}/{id}`
never accepts a file path from the caller -- only a Canon entity id.
Every resolution walks through `graph_service`'s already-loaded Canon
(the same in-memory graph every other Studio read endpoint uses), so
the only files this can ever serve are the ones a real `VoiceTake`,
`Artwork`, or `ArtworkTake` record's own `audio.path`/`image_path`/
`image.path` field names, inside that record's own directory.
`_safe_join` additionally rejects an absolute path or a `..` segment
before ever touching the filesystem, and re-checks the resolved path
is still inside the entity's directory after resolving `..`/symlinks
-- defense in depth against a hand-edited or malicious `entity.yaml`,
even though only `numeria_forge.voice.pipeline`,
`numeria_forge.artwork.pipeline`, and the v0.65.0 authoring services
ever write these fields today, and all always write a bare filename.

Four entity types are resolvable, deliberately narrow (not "any Canon
entity" or "any file under knowledge/"):

- `voice-line` -- resolves to whichever `VoiceTake` has
  `published: true` (the "Play published voice" surface). 404s with a
  clear diagnostic if none is published yet -- generating and
  approving a take doesn't automatically make it servable at this
  entity type.
- `voice-take` -- resolves directly to one specific take's own audio,
  regardless of `approval_status` (draft/approved/rejected all
  servable) -- this is the "review" surface Studio's "Play generated
  take" and "Compare previous version" controls need; a reviewer must
  be able to hear a candidate before approving it.
- `artwork` -- resolves to whichever `ArtworkTake` has
  `published: true` for this slot, if any (v0.67.0's generated-take
  path, mirroring `voice-line`'s own resolution one media type over);
  falls back to the record's own legacy `image_path` (v0.65.0's
  manual-upload path) when no take has been published yet, so the 25
  real hand-authored Artwork records with no takes keep resolving
  exactly as they did before v0.67.0. Accepts either a Character's
  own `Artwork` slot id or a Book's own `SceneArtwork` slot id
  (v5.5.0) -- both are real, distinct Canon entity types, and a
  producer's browser never knows or cares which kind of slot it's
  asking for a picture of.
- `artwork-take` -- resolves directly to one specific take's own
  image, regardless of `approval_status` -- the ArtworkTake
  counterpart to `voice-take`, needed for Studio's take review/
  compare controls before a take is approved.
"""

from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from app.core import repository_root
from app.services import graph_service

ALLOWED_ENTITY_TYPES = ("voice-line", "voice-take", "artwork", "artwork-take")


class MediaEntityNotFoundError(LookupError):
    """No entity of the requested type/id exists in the Canon."""


class MediaAssetUnavailableError(LookupError):
    """The entity exists but has no asset to serve (no published
    take, no generated audio, no attached image)."""


class MediaAssetMissingOnDiskError(RuntimeError):
    """The entity records an asset path, but the file itself is
    missing on disk -- a data-integrity problem, not a bad request."""


class MediaPathTraversalError(RuntimeError):
    """The recorded asset path is not a safe relative filename inside
    its entity's own directory."""


@dataclass(frozen=True)
class ResolvedMedia:
    path: Path
    media_type: str
    #: The id of the record actually serving the bytes -- equal to
    #: the requested id for `voice-take`/`artwork`, but for
    #: `voice-line` this is the *published take's* id, so a caller can
    #: tell exactly which take it received.
    resolved_entity_id: str
    content_hash: str


def resolve_media(entity_type: str, entity_id: str) -> ResolvedMedia:
    if entity_type not in ALLOWED_ENTITY_TYPES:
        raise MediaEntityNotFoundError(
            f"Unknown media entity type '{entity_type}' -- expected one of: "
            + ", ".join(ALLOWED_ENTITY_TYPES)
        )

    if entity_type == "voice-line":
        return _resolve_voice_line(entity_id)

    if entity_type == "voice-take":
        return _resolve_voice_take(entity_id)

    if entity_type == "artwork-take":
        return _resolve_artwork_take(entity_id)

    return _resolve_artwork(entity_id)


def _get_entity(entity_id: str, expected_type: str):
    entity = graph_service.get_entity(entity_id)

    if entity is None or entity.type != expected_type:
        raise MediaEntityNotFoundError(
            f"No {expected_type} found with id '{entity_id}'."
        )

    return entity


def _resolve_voice_line(voice_line_id: str) -> ResolvedMedia:
    _get_entity(voice_line_id, "VoiceLine")

    published_take = next(
        (
            entity
            for entity in graph_service.get_entities()
            if entity.type == "VoiceTake"
            and (entity.data.get("voice_line") or {}).get("id") == voice_line_id
            and entity.data.get("published")
        ),
        None,
    )

    if published_take is None:
        raise MediaAssetUnavailableError(
            f"VoiceLine '{voice_line_id}' has no published take yet."
        )

    return _resolve_take_entity(published_take)


def _resolve_voice_take(take_id: str) -> ResolvedMedia:
    take = _get_entity(take_id, "VoiceTake")
    return _resolve_take_entity(take)


def _resolve_take_entity(take) -> ResolvedMedia:
    audio = take.data.get("audio") or {}
    relative_path = str(audio.get("path") or "").strip()

    if not relative_path:
        raise MediaAssetUnavailableError(
            f"VoiceTake '{take.id}' has no generated audio."
        )

    file_path = _safe_join(take, relative_path)

    return ResolvedMedia(
        path=file_path,
        media_type=mimetypes.guess_type(file_path.name)[0] or "audio/wav",
        resolved_entity_id=take.id,
        content_hash=_hash_file(file_path),
    )


#: v5.5.0 -- "Creative Continuity & Production Confidence". A
#: Character's own `Artwork` slot and a Book's own `SceneArtwork`
#: slot are both "an Artwork slot an `ArtworkTake` can fulfill" in
#: every way `_resolve_artwork()` actually cares about -- the same
#: precedent `numeria_forge.artwork.pipeline.list_takes()` already
#: established for the generation/CLI side ("both are 'an Artwork
#: slot' ... narrowed to these two known slot types"). Before this
#: fix, `_resolve_artwork()` hard-required Canon `type == "Artwork"`,
#: so every `mediaUrl("artwork", sceneArtwork.id)` call Book Studio,
#: World Studio, and Story Studio all make for a Scene's own
#: illustration slot 404'd unconditionally -- the take-selection
#: logic below (and `publish_take_with_result()`'s single-published-
#: take exclusivity upstream) was always correct, but the entity-type
#: gate in front of it never let a `SceneArtwork` id through to reach
#: it. This is why a chapter could show "illustrated" in Book Studio
#: (the frontend's own existence check passed) while its actual
#: `<img>` never loaded.
_ARTWORK_SLOT_TYPES = ("Artwork", "SceneArtwork")


def _get_artwork_slot_entity(entity_id: str):
    entity = graph_service.get_entity(entity_id)

    if entity is None or entity.type not in _ARTWORK_SLOT_TYPES:
        raise MediaEntityNotFoundError(
            f"No Artwork or SceneArtwork found with id '{entity_id}'."
        )

    return entity


def _resolve_artwork(artwork_id: str) -> ResolvedMedia:
    artwork = _get_artwork_slot_entity(artwork_id)

    published_take = next(
        (
            entity
            for entity in graph_service.get_entities()
            if entity.type == "ArtworkTake"
            and (entity.data.get("artwork") or {}).get("id") == artwork_id
            and entity.data.get("published")
        ),
        None,
    )

    if published_take is not None:
        return _resolve_artwork_take_entity(published_take)

    relative_path = str(artwork.data.get("image_path") or "").strip()

    if not relative_path:
        raise MediaAssetUnavailableError(
            f"Artwork '{artwork_id}' has no published take and no "
            "attached asset."
        )

    file_path = _safe_join(artwork, relative_path)

    return ResolvedMedia(
        path=file_path,
        media_type=(
            mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        ),
        resolved_entity_id=artwork.id,
        content_hash=_hash_file(file_path),
    )


def _resolve_artwork_take(take_id: str) -> ResolvedMedia:
    take = _get_entity(take_id, "ArtworkTake")
    return _resolve_artwork_take_entity(take)


def _resolve_artwork_take_entity(take) -> ResolvedMedia:
    image = take.data.get("image") or {}
    relative_path = str(image.get("path") or "").strip()

    if not relative_path:
        raise MediaAssetUnavailableError(
            f"ArtworkTake '{take.id}' has no generated image."
        )

    file_path = _safe_join(take, relative_path)

    return ResolvedMedia(
        path=file_path,
        media_type=(
            mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        ),
        resolved_entity_id=take.id,
        content_hash=_hash_file(file_path),
    )


def _safe_join(entity, relative_path: str) -> Path:
    root = repository_root()
    entity_dir = (root / entity.path).parent.resolve()

    candidate = Path(relative_path)

    if candidate.is_absolute() or ".." in candidate.parts:
        raise MediaPathTraversalError(
            f"Recorded asset path '{relative_path}' on '{entity.id}' is not "
            "a safe relative filename."
        )

    resolved = (entity_dir / candidate).resolve()

    if not resolved.is_relative_to(entity_dir):
        raise MediaPathTraversalError(
            f"Resolved asset path for '{entity.id}' escapes its own "
            "entity directory."
        )

    if not resolved.is_file():
        raise MediaAssetMissingOnDiskError(
            f"Recorded asset '{relative_path}' does not exist on disk "
            f"for entity '{entity.id}'."
        )

    return resolved


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()
