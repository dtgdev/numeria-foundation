"""v1.6.4 -- "First Real Image". Narrow, Canon-independent unit
coverage for `artwork.pipeline.GenerateResult`'s new `diagnostics`
field. The heavier, Canon-dependent behaviors this release added to
`generate_take()`/`generate_scene_take()` themselves -- readback-
checksum verification (`generation.output-write-failed`), the
`generation.creative_brief` provenance block, and the two non-fatal
diagnostics (`generation.reference-images-unsupported`, `generation.
quality-failed`) actually firing during a real generation -- are
proven against this monorepo's own real Detective Derivative Canon
(`NUM-CHR-000001`) rather than a synthetic fixture, following this
project's established convention for `CanonLoader`-dependent pipeline
logic (see e.g. `test_creator_router.py`). That real-Canon run is
recorded in this release's own architecture doc rather than
duplicated here as a mocked integration test, since building a
throwaway Canon fixture large enough to exercise
`generate_take()`'s full dependency chain (Character, Style Bible,
Appearance, Composition Bible, Reference Set, Quality Profile) would
mostly re-test `CanonLoader` itself, not this release's actual
changes."""

from __future__ import annotations

import dataclasses

from numeria_forge.artwork.pipeline import GenerateResult


def test_generate_result_diagnostics_defaults_to_empty_tuple() -> None:
    """Every pre-v1.6.4 call site that constructs a `GenerateResult`
    without naming `diagnostics=` explicitly (there are none left in
    this release's own `pipeline.py`, but any external caller
    constructing one directly, e.g. in a test double) still gets the
    same empty-tuple shape a take with nothing to report has always
    implicitly had."""

    fields = {f.name for f in dataclasses.fields(GenerateResult)}
    assert "diagnostics" in fields

    diagnostics_field = next(f for f in dataclasses.fields(GenerateResult) if f.name == "diagnostics")
    assert diagnostics_field.default == ()


def test_generate_result_diagnostics_is_a_tuple_field_not_a_list() -> None:
    """Matches every other plural provenance field on this dataclass
    (`validation`, ...) and the stable-tuple convention
    `GenerationResult.diagnostics` (the domain-neutral framework's own
    equivalent field) already established -- a `list` default would
    be a classic mutable-default-argument bug for a frozen-adjacent
    dataclass reused across many takes."""

    diagnostics_field = next(f for f in dataclasses.fields(GenerateResult) if f.name == "diagnostics")
    assert diagnostics_field.type in ("tuple[str, ...]", tuple)
