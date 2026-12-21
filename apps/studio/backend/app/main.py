import os
from pathlib import Path

from dotenv import load_dotenv

# Load a `.env` file from the backend package root (this file's
# grandparent directory) before anything else runs, so
# `ANTHROPIC_API_KEY` (see app/services/ai_assist_service.py) can be
# set once in a file instead of re-exported in every shell session
# that starts this server. Does not override a variable already set
# for real in the process environment (python-dotenv's own default).
# Tests and the e2e suite set NUMERIA_NO_DOTENV so the owner's real key in
# .env can never reach a test run (Canon Write Access Hardening C4).
if not os.environ.get("NUMERIA_NO_DOTENV"):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.routers import router as graph_router
from app.core import integrity_logger
from app.core.cross_site import (
    ALLOWED_REQUEST_HEADERS,
    StudioRequestGuard,
    allowed_origins,
    check_bind_address,
)
from app.services import AmbiguousEntityIdError
from numeria_forge.integrity import (
    AmbiguousCanonIdError,
    CanonAccessNotConfigured,
    CanonIdNotFoundError,
    CanonLockTimeout,
    CanonScanIncompleteError,
    CanonWriteRejected,
    CanonWriteRequired,
    CanonWriteUnguarded,
    LedgerError,
)
from app.routers.ai import router as ai_router
from app.routers.story_architect import router as story_architect_router
from app.routers.animation_studio import router as animation_studio_router
from app.routers.artwork_authoring import router as artwork_authoring_router
from app.routers.artwork_style import router as artwork_style_router
from app.routers.character_appearance import router as character_appearance_router
from app.routers.character_dna import router as character_dna_router
from app.routers.composition_bible import router as composition_bible_router
from app.routers.quality_profile import router as quality_profile_router
from app.routers.character_reference_set import router as character_reference_set_router
from app.routers.scene_planning import router as scene_planning_router
from app.routers.scene_context import router as scene_context_router
from app.routers.hero_identity import router as hero_identity_router
from app.routers.asset_management import router as asset_management_router
from app.routers.auth import router as auth_router
from app.routers.book_studio import router as book_studio_router
from app.routers.build_explorer import router as build_explorer_router
from app.routers.production_studio import router as production_studio_router
from app.routers.production_jobs import router as production_jobs_router
from app.routers.compiler import router as compiler_router
from app.routers.creator import router as creator_router
from app.routers.dashboard import router as dashboard_router
from app.routers.generation_providers import router as generation_providers_router
from app.routers.generation_readiness import router as generation_readiness_router
from app.routers.media import router as media_router
from app.routers.voice_authoring import router as voice_authoring_router
from app.routers.workspace_members import router as workspace_members_router
from app.routers.workspace_studio import router as workspace_studio_router
from app.routers.world_creator import router as world_creator_router
from app.routers.characters import router as characters_router
from app.routers.galaxy import router as galaxy_router
from app.routers.constellation import router as constellation_router
from app.routers.drafts import router as drafts_router


app = FastAPI(
    title="Numeria Studio API",
    version="0.3.0",
    description=(
        "Graph-native Creator and World services "
        "for Numeria Studio."
    ),
)

# D2 (Canon-Safe Story Workspace, plan rev 4): an id declared by more
# than one entity file is never resolved to one of them. Documented
# contract: HTTP 409, detail.code == "ambiguous_id", with every path.
@app.on_event("startup")
def refuse_non_loopback_binding() -> None:
    """A8: refuse to start on anything but loopback, or in multi-user mode."""

    check_bind_address()


@app.exception_handler(CanonWriteUnguarded)
async def canon_write_unguarded_handler(request: Request, exc: CanonWriteUnguarded) -> JSONResponse:
    """A2: a route reached a Canon write without the Canon write guard."""

    integrity_logger.error("canon_write_unguarded method=%s path=%s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": {"code": "canon_write_unguarded", "message": str(exc)}},
    )


@app.on_event("startup")
def recover_interrupted_canon_writes() -> None:
    """D9 (Studio Draft Lane §4.7): finish or roll back any Canon write a
    crash interrupted, before serving requests. If it can't be recovered
    automatically, writes stay refused (503) until the owner repairs it;
    reads keep working."""

    from app.core import repository_root
    from numeria_forge.integrity import IncompleteWriteError, recover_incomplete_writes

    try:
        actions = recover_incomplete_writes(repository_root() / "knowledge")
    except IncompleteWriteError as error:
        integrity_logger.error("canon_incomplete_write_unrecoverable error=%s", error)
        return
    except Exception as error:  # noqa: BLE001 - never block start-up
        integrity_logger.error("canon_recovery_failed error=%s", error)
        return
    for action in actions:
        integrity_logger.warning("canon_recovery %s", action)


@app.exception_handler(AmbiguousEntityIdError)
async def ambiguous_entity_id_handler(
    request: Request, exc: AmbiguousEntityIdError
) -> JSONResponse:
    integrity_logger.warning(
        "canon_ambiguous_id_request id=%s path=%s",
        exc.entity_id,
        request.url.path,
    )
    return JSONResponse(
        status_code=409,
        content={
            "detail": {
                "code": "ambiguous_id",
                "id": exc.entity_id,
                "message": "This ID is declared by more than one entity file.",
                "paths": exc.paths,
            }
        },
    )


def _relative_paths(paths) -> list[str]:
    from app.core import repository_root

    root = repository_root()
    out: list[str] = []
    for path in paths:
        try:
            out.append(Path(path).resolve().relative_to(root).as_posix())
        except ValueError:
            out.append(str(path))
    return out


@app.exception_handler(AmbiguousCanonIdError)
async def ambiguous_canon_id_handler(request: Request, exc: AmbiguousCanonIdError) -> JSONResponse:
    integrity_logger.warning(
        "canon_ambiguous_id_write id=%s path=%s", exc.canon_id, request.url.path
    )
    return JSONResponse(
        status_code=409,
        content={
            "detail": {
                "code": "ambiguous_id",
                "id": exc.canon_id,
                "message": "This ID is declared by more than one entity file; the edit was not made.",
                "paths": _relative_paths(exc.paths),
            }
        },
    )


@app.exception_handler(CanonIdNotFoundError)
async def canon_id_not_found_handler(request: Request, exc: CanonIdNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": {"code": "not_found", "id": exc.canon_id, "message": str(exc)}},
    )


@app.exception_handler(CanonWriteRejected)
async def canon_write_rejected_handler(request: Request, exc: CanonWriteRejected) -> JSONResponse:
    integrity_logger.warning(
        "canon_write_rejected path=%s codes=%s",
        request.url.path,
        ",".join(sorted({f.code for f in exc.findings})),
    )
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "canon_write_rejected",
                "message": str(exc),
                "findings": [
                    {"code": f.code, "id": f.canon_id, "paths": list(f.paths), "message": f.message}
                    for f in exc.findings
                ],
            }
        },
    )


@app.exception_handler(CanonAccessNotConfigured)
async def canon_access_not_configured_handler(request: Request, exc: CanonAccessNotConfigured) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": {"code": "canon_access_not_configured", "message": str(exc)}},
    )


@app.exception_handler(CanonScanIncompleteError)
async def canon_scan_incomplete_handler(request: Request, exc: CanonScanIncompleteError) -> JSONResponse:
    integrity_logger.error(
        "canon_scan_incomplete id=%s path=%s unreadable=%d", exc.canon_id, request.url.path, len(exc.paths)
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "canon_scan_incomplete",
                "id": exc.canon_id,
                "message": (
                    "Part of the Canon couldn't be read, so this ID can't be confirmed as unique; "
                    "the edit was not made."
                ),
                "paths": _relative_paths(exc.paths),
            }
        },
    )


@app.exception_handler(LedgerError)
@app.exception_handler(CanonLockTimeout)
@app.exception_handler(CanonWriteRequired)
async def canon_write_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    integrity_logger.error("canon_write_unavailable path=%s error=%s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "canon_write_unavailable",
                "message": f"Canon writes are unavailable: {exc}",
            }
        },
    )


# A3: the exact Studio origins. Extra origins (e.g. the Playwright e2e
# suite on free ports) come from NUMERIA_STUDIO_EXTRA_ORIGINS and must be
# loopback origins themselves, or the backend refuses to start.
STUDIO_ORIGINS = allowed_origins()

# Added first, so it runs *inside* CORS: a refusal sent to an allowed
# Studio origin still carries CORS headers and the Studio can show it.
app.add_middleware(StudioRequestGuard, origins=STUDIO_ORIGINS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(STUDIO_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=list(ALLOWED_REQUEST_HEADERS),
)

app.include_router(graph_router)
app.include_router(ai_router)
app.include_router(story_architect_router)
app.include_router(animation_studio_router)
app.include_router(auth_router)
app.include_router(build_explorer_router)
app.include_router(production_studio_router)
app.include_router(production_jobs_router)
app.include_router(compiler_router)
app.include_router(creator_router)
app.include_router(dashboard_router)
app.include_router(generation_providers_router)
app.include_router(generation_readiness_router)
app.include_router(media_router)
app.include_router(voice_authoring_router)
app.include_router(artwork_authoring_router)
app.include_router(artwork_style_router)
app.include_router(character_appearance_router)
app.include_router(character_dna_router)
app.include_router(composition_bible_router)
app.include_router(quality_profile_router)
app.include_router(character_reference_set_router)
app.include_router(scene_planning_router)
app.include_router(scene_context_router)
app.include_router(hero_identity_router)
app.include_router(asset_management_router)
app.include_router(book_studio_router)
app.include_router(workspace_studio_router)
app.include_router(workspace_members_router)
app.include_router(world_creator_router)
app.include_router(characters_router)
app.include_router(galaxy_router)
app.include_router(constellation_router)
app.include_router(drafts_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "numeria-studio-api",
        "version": "0.3.0",
    }
