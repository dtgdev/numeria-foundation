from pathlib import Path

from dotenv import load_dotenv

# Load a `.env` file from the backend package root (this file's
# grandparent directory) before anything else runs, so
# `ANTHROPIC_API_KEY` (see app/services/ai_assist_service.py) can be
# set once in a file instead of re-exported in every shell session
# that starts this server. Does not override a variable already set
# for real in the process environment (python-dotenv's own default).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.routers import router as graph_router
from app.core import integrity_logger
from app.services import AmbiguousEntityIdError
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


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "numeria-studio-api",
        "version": "0.3.0",
    }
