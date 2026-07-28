"""Single authoritative controlled vocabulary for `CompositionBible`'s
governed fields (v1.3.0 -- "Composition Bible Foundation"). Every
consumer -- `CompositionBibleValidator`'s per-field diagnostics and
the `/api/composition-bible/vocabulary` endpoint the frontend fetches
to render its dropdown/multi-select controls -- reads from the one
dict below. Never hand-duplicated in TypeScript:
`CompositionBibleStudio.tsx` renders every controlled field from
whatever this module (via the backend endpoint) actually returns, so
adding or renaming an allowed value here is the only edit ever
required to keep Canon, validation, and the Studio's own form controls
in agreement -- the v1.3.0 spec's own "Python and TypeScript do not
rely on separately hand-maintained vocabulary lists" requirement.

Mirrors `numeria_forge.style.vocabulary`'s own "single table, many
readers" convention, generalized: where `StyleBible` has four
independent frozensets (one per field), `CompositionBible` has twelve
single-select fields plus two multi-select fields (`depth_layers`,
`target_use`), so this module keeps them together in one ordered dict
instead of twelve module-level names -- order matters here (used as
the *display* order for a dropdown/checklist), which a `frozenset`
can't preserve, so every value here is a `tuple[str, ...]` instead.

Deliberately NOT enforced by `resolve_composition_bible()` itself
(same split `numeria_forge.style.vocabulary`'s own docstring
describes): resolution only normalizes structure (every field
present, non-empty), it never rejects a value on vocabulary grounds --
that's `CompositionBibleValidator`'s job, raised as a WARNING, not a
hard failure that would make a Composition Bible impossible to resolve
at all while someone is still authoring it.
"""

from __future__ import annotations

#: Every single-select governed field, in the exact order the v1.3.0
#: spec itself lists them in its own "Composition vocabulary" section
#: -- also the field iteration order `CompositionBibleValidator` uses
#: to generate one `composition.invalid-<field-name-with-dashes>`
#: diagnostic code per field (see that module), and the order
#: `/api/composition-bible/vocabulary` returns them in.
SINGLE_SELECT_VOCABULARY: dict[str, tuple[str, ...]] = {
    "camera_distance": ("close_up", "medium", "wide", "establishing"),
    "camera_angle": (
        "eye_level",
        "low_angle",
        "high_angle",
        "overhead",
        "three_quarter",
    ),
    "subject_placement": (
        "centered",
        "rule_of_thirds_left",
        "rule_of_thirds_right",
        "symmetrical",
        "dynamic_diagonal",
    ),
    "reading_direction": ("left_to_right", "right_to_left", "center_out"),
    "focus_strategy": (
        "single_primary_subject",
        "primary_with_secondary",
        "ensemble",
        "environment_first",
    ),
    "background_complexity": ("minimal", "simple", "moderate", "detailed"),
    "foreground_density": ("none", "light", "moderate", "heavy"),
    "negative_space": ("minimal", "balanced", "generous"),
    "visual_emphasis": (
        "character_expression",
        "character_action",
        "object",
        "environment",
        "relationship",
        "educational_concept",
    ),
    "page_orientation": ("portrait", "landscape", "square"),
    "text_safe_area": (
        "none",
        "upper_left",
        "upper_right",
        "lower_left",
        "lower_right",
        "top_band",
        "bottom_band",
    ),
    "horizon_position": ("low", "middle", "high"),
}

#: `depth_layers` -- a multi-select, *ordered* field: a Composition
#: Bible's own `depth_layers` list must be a subset of this tuple, in
#: an order consistent with it (foreground in front of subject in
#: front of background) -- see `CompositionBibleValidator`'s own
#: ordering check.
SUPPORTED_DEPTH_LAYERS: tuple[str, ...] = ("foreground", "subject", "background")

#: `target_use` -- a multi-select, unordered field: which prompt-
#: building contexts a Composition Bible is declared to govern.
#: `resolve_character_appearance()`'s own portrait-only scoping has no
#: analog here -- composition folds into both `build_portrait_prompt()`
#: and `build_scene_prompt()`, so a Composition Bible must say which
#: of those (plus the Studio-facing `book_page` context, tracked for
#: forward compatibility with a future page-layout release) it
#: actually applies to.
SUPPORTED_TARGET_USE: tuple[str, ...] = ("portrait", "book_page", "scene_illustration")

#: Every controlled-vocabulary field this module governs, single- and
#: multi-select alike, in one place -- what
#: `/api/composition-bible/vocabulary` actually returns (see
#: `app.services.composition_bible_service.get_vocabulary()`).
FULL_VOCABULARY: dict[str, tuple[str, ...]] = {
    **SINGLE_SELECT_VOCABULARY,
    "depth_layers": SUPPORTED_DEPTH_LAYERS,
    "target_use": SUPPORTED_TARGET_USE,
}

#: Which `target_use` value corresponds to which artwork-pipeline take
#: kind -- read by `numeria_forge.artwork.pipeline`'s own
#: `_resolve_optional_composition()` to silently skip (never error) an
#: auto-resolved default Composition Bible that doesn't declare
#: support for the take kind actually being generated, and by
#: `CompositionBibleValidator`'s own `composition.unsupported-target`
#: check to flag a take that was *explicitly* generated with a
#: Composition Bible that doesn't support its kind.
TARGET_USE_FOR_ARTWORK_TYPE: dict[str, str] = {
    "Artwork": "portrait",
    "SceneArtwork": "scene_illustration",
}
