"""Select Canon objects for a package (v0.23.0 -- "Multi-Package
Publishing").

`PackageSelector` is deliberately generic rather than special-casing
each dimension: `types`/`ids`/`tags`/`realms`/`statuses` are all just
field lookups against `CanonEntity` (`entity.type`, `entity.id`,
`entity.get("tags")`, `entity.get("realm")`, `entity.get("status")`).
No new Canon schema is introduced -- a package selector reads exactly
the same fields every validator already reads.

v0.25.0 -- "Graph-Driven Compilation": `select()` takes a
`KnowledgeQuery` rather than a `Canon` directly, resolving candidates
via `KnowledgeQuery.non_relationships()` instead of
`Canon.non_relationships()`. `KnowledgeQuery` wraps the same `Canon`
underneath -- nothing about *which* entities get selected changes --
this only removes `PackageSelector`'s direct `Canon` dependency, so
every stage/selector that needs "give me the Canon's entities" goes
through the one stable query surface `numeria_forge.knowledge.query`
already exists to be, instead of two different code paths reaching
into `Canon` independently. See `docs/architecture/
ROADMAP_GAP_ANALYSIS.md`.

Matching rule: an entity is selected if it matches every *specified*
`include` dimension (dimensions left empty impose no constraint) and
matches *no* specified `exclude` dimension. An `include` with every
dimension empty matches nothing, not everything -- a package that
declares no inclusion criteria at all selects zero objects (a
`curriculum.empty-grade-band`-style WARNING at the planning layer, see
`planner.py`'s `PKG007`), rather than silently publishing the entire
Canon by default. This is the safer failure mode for a "select what
goes in this distribution package" feature.

Type matching is case-insensitive: the spec's own manifest example
selects `types: [character, concept]` (lowercase) against a real Canon
where `entity.type` is `"Character"`/`"Concept"` (TitleCase) -- rather
than silently matching nothing because of a casing mismatch, `types`
is compared case-insensitively, the same defensive stance
`RelationshipOntology`/`CanonValidator`s already take toward
Canon-authored strings.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.knowledge.query import KnowledgeQuery


@dataclass(frozen=True, slots=True)
class SelectorRule:
    """One side (include or exclude) of a `PackageSelector`."""

    types: tuple[str, ...] = ()
    ids: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    realms: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()

    def is_empty(self) -> bool:
        return not (self.types or self.ids or self.tags or self.realms or self.statuses)

    def matches(self, entity: CanonEntity) -> bool:
        """True if `entity` satisfies every dimension this rule
        specifies. An entirely empty rule (`is_empty()`) matches
        nothing, not everything -- otherwise an unset `exclude` (the
        common case: most packages exclude nothing) would match every
        entity and exclude the entire selection, since each
        individual dimension check below only returns False, never
        True, and an unconstrained rule would fall through to the
        default `return True` at the bottom. `PackageSelector.select`
        additionally special-cases an empty `include` to mean "select
        nothing" rather than relying on this method for that side --
        see its docstring.
        """

        if self.is_empty():
            return False

        if self.types and entity.type.lower() not in {t.lower() for t in self.types}:
            return False

        if self.ids and entity.id not in self.ids:
            return False

        if self.statuses:
            status = entity.get("status")
            if status is None or status not in self.statuses:
                return False

        if self.tags:
            entity_tags = set(entity.get("tags") or ())
            if not entity_tags & set(self.tags):
                return False

        if self.realms:
            if entity.get("realm") not in self.realms:
                return False

        return True


@dataclass(frozen=True, slots=True)
class PackageSelector:
    """`include`/`exclude` rules for one package."""

    include: SelectorRule = field(default_factory=SelectorRule)
    exclude: SelectorRule = field(default_factory=SelectorRule)

    def select(self, query: KnowledgeQuery) -> tuple[CanonEntity, ...]:
        """Every non-relationship Canon entity this selector matches,
        in a stable order (sorted by id -- Compiler Law #1).

        Scoped to non-relationship entities: relationships aren't
        independently "published" as artifacts anywhere else in
        Forge (`GenerateMissingAssetsStage`/`CompileLessonsStage`
        both operate on non-relationship entities / `by_type(...)`
        for real content types), so a package selecting "Canon
        objects" means the entities a human would recognize as
        content, not the graph edges between them.
        """

        if self.include.is_empty():
            return ()

        candidates = sorted(query.non_relationships(), key=lambda e: e.id)

        return tuple(
            entity
            for entity in candidates
            if self.include.matches(entity) and not self.exclude.matches(entity)
        )
