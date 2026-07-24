from enum import Enum


class HookPoint(str, Enum):
    """Stable lifecycle points exposed by the Forge compiler.

    The first six (v0.19.0-era) are named after the legacy,
    per-`manifest.yaml` package pipeline (`LoadManifestStage` /
    `RegisterBuiltinArtifactsStage` / `RenderTemplatesStage` /
    `PublishArtifactsStage`) and remain defined for backward
    compatibility, but are not invoked by that pipeline today.

    The next six (v0.28.0 -- "Extension System") are named after the
    real, foundation-wide `FoundationCompiler.compile()` pipeline --
    Canon load, validation, knowledge model, generation, and the very
    end of a compile -- which is the pipeline every real Foundation
    (including this monorepo's own `knowledge/`) actually goes
    through. See `docs/architecture/EXTENSION_SYSTEM.md`.
    """

    # Legacy per-manifest.yaml pipeline (v0.19.0). Defined, not wired.
    AFTER_LOAD_MANIFEST = "after_load_manifest"
    AFTER_REGISTER_ARTIFACTS = "after_register_artifacts"
    BEFORE_RENDER = "before_render"
    AFTER_RENDER = "after_render"
    BEFORE_PUBLISH = "before_publish"
    AFTER_PUBLISH = "after_publish"

    # Foundation-wide pipeline (v0.28.0). Wired into
    # FoundationCompiler.compile() -- see numeria_forge.compiler.foundation_compiler.
    AFTER_LOAD_CANON = "after_load_canon"
    AFTER_VALIDATE_CANON = "after_validate_canon"
    AFTER_BUILD_KNOWLEDGE_MODEL = "after_build_knowledge_model"
    BEFORE_GENERATE = "before_generate"
    AFTER_GENERATE = "after_generate"
    AFTER_COMPILE = "after_compile"
