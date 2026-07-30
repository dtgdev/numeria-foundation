"""The stable query API over a :class:`CanonicalKnowledgeModel`.

Everything here is a thin, read-only wrapper around
`numeria_forge.semantics.SemanticGraph` and `numeria_forge.domain.canon.Canon`
-- no new storage, no second copy of entity content. The point of this
module is not new data, it's a *stable surface*: the compiler, Numeria
Studio, AI generators, and anything else that needs to ask "what does
this entity connect to" should go through `KnowledgeQuery` rather than
walking `SemanticGraph`/`Canon` directly, so that surface can stay
stable even if the underlying graph representation changes later.

Traversal order is deterministic (neighbors visited in sorted id
order at each BFS level), matching Compiler Law #1
(`governance/COMPILER_LAWS.md`) -- anything built on top of this API
(e.g. assembling AI context, or a Studio graph view) inherits that
determinism for free.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from numeria_forge.domain.canon.canon import Canon
from numeria_forge.domain.canon.entity import CanonEntity
from numeria_forge.semantics.graph import SemanticGraph
from numeria_forge.semantics.ontology import RelationshipOntology
from numeria_forge.semantics.topo_sort import TopologicalSortError, topological_sort

Direction = str  # "outgoing" | "incoming"


@dataclass(frozen=True, slots=True)
class ImpactAnalysis:
    """What would be directly or transitively affected if one entity
    changed or were removed (v0.26.0 -- "Unified Semantic API"). A
    thin, formatted view over `KnowledgeQuery.ancestors()` -- not a
    new traversal, just `ancestors()`'s result grouped by entity type,
    since "how many Lessons does this touch vs. how many Concepts"
    is the question `impact_analysis` exists to answer quickly.
    """

    entity_id: str
    affected: tuple[CanonEntity, ...]
    affected_by_type: dict[str, tuple[CanonEntity, ...]]

    @property
    def affected_count(self) -> int:
        return len(self.affected)


@dataclass(frozen=True, slots=True)
class ProjectComposition:
    """What a Project *intentionally* uses (v0.80.0 -- "Project
    References"), the stricter counterpart to `in_project()`'s "what a
    Project can *see*". Three distinct, non-overlapping sets:

    - `local` -- entities created specifically inside this Project
      (carry `project: {id: this_project_id}`). Same set `in_project()`
      already includes.
    - `referenced` -- global entities this Project explicitly declares
      via a `PROJECT_REFERENCES` edge. Deliberate, not automatic --
      unlike `in_project()`, a global Character isn't part of this set
      just by existing.
    - `dependencies` -- entities a `referenced` entity structurally
      requires (e.g. a referenced Book's own BookPages, or the Scenes
      those pages compose), discovered by walking only
      `production`/`publishing`-category edges outward from each
      `referenced` entity. Not separately declared -- resolved
      automatically so referencing a Book doesn't also require
      hand-listing every page it's made of.

    `all` is every entity across the three sets, deduplicated. This is
    the "referenced Canon" the brief distinguishes from `in_project()`'s
    "visible Canon" -- visible = available to discover; referenced =
    intentionally part of this Project.
    """

    project_id: str
    local: tuple[CanonEntity, ...]
    referenced: tuple[CanonEntity, ...]
    dependencies: tuple[CanonEntity, ...]

    @property
    def all(self) -> tuple[CanonEntity, ...]:
        seen: dict[str, CanonEntity] = {}

        for group in (self.local, self.referenced, self.dependencies):
            for entity in group:
                seen[entity.id] = entity

        return tuple(sorted(seen.values(), key=lambda entity: entity.id))


@dataclass(frozen=True, slots=True)
class KnowledgeQuery:
    """Query operations over one loaded Canon + its semantic graph."""

    canon: Canon
    graph: SemanticGraph
    ontology: RelationshipOntology

    def get(self, entity_id: str) -> CanonEntity | None:
        """The full entity behind a graph node id, or None if unknown."""

        return self.canon.entities.get(entity_id)

    def entities_of_type(self, entity_type: str) -> tuple[CanonEntity, ...]:
        return self.canon.by_type(entity_type)

    def non_relationships(self) -> tuple[CanonEntity, ...]:
        """Every non-relationship entity in the Canon (v0.25.0 --
        "Graph-Driven Compilation"). A thin passthrough to
        `Canon.non_relationships()`, exactly like `entities_of_type`
        is a thin passthrough to `Canon.by_type()` -- the point isn't
        new data, it's making `KnowledgeQuery` the one place any
        compiler stage or package selector reaches for "give me every
        canonical entity," instead of some code going through
        `KnowledgeQuery` and other code holding onto a `Canon`
        reference directly. See `docs/architecture/
        ROADMAP_GAP_ANALYSIS.md`'s v0.25 section for why this existed
        as a gap: `PackageSelector`/`GenerateMissingAssetsStage`
        previously called `canon.non_relationships()` directly.
        """

        return self.canon.non_relationships()

    def workspaces(self) -> tuple[CanonEntity, ...]:
        """Every Workspace entity in the Canon (v0.78.0 -- "Workspace
        Foundation"). A thin passthrough to `entities_of_type`, kept as
        its own named method for the same reason `non_relationships`
        is: callers reaching for "every Workspace" get one obvious
        place to ask, instead of reimplementing
        `entities_of_type("Workspace")` at every call site.
        """

        return self.entities_of_type("Workspace")

    def projects(self) -> tuple[CanonEntity, ...]:
        """Every Project entity in the Canon (v0.78.0), regardless of
        which Workspace it belongs to. See `projects_in_workspace` to
        scope to one Workspace.
        """

        return self.entities_of_type("Project")

    def projects_in_workspace(
        self, workspace_id: str
    ) -> tuple[CanonEntity, ...]:
        """Every Project whose `workspace.id` points at `workspace_id`
        (v0.78.0), sorted by id -- matches this module's existing
        deterministic-traversal convention (see this module's
        docstring).
        """

        return tuple(
            sorted(
                (
                    project
                    for project in self.projects()
                    if self._pointer_id(project.get("workspace"))
                    == workspace_id
                ),
                key=lambda entity: entity.id,
            )
        )

    def in_project(self, project_id: str) -> tuple[CanonEntity, ...]:
        """Every non-relationship entity *visible* to one Project
        (v0.78.0 -- "Workspace Foundation"): global Canon (any entity
        with no `project` field at all -- the state of every entity
        that existed before v0.78.0, and the default for anything
        authored after it) plus entities explicitly scoped to this
        Project via an opt-in `project: {id: ...}` field.

        This is the "global vs. project-local Canon" resolution rule
        from `docs/architecture/WORKSPACE_FOUNDATION.md`: a Project
        never needs its own copy of the shared Numeria characters,
        concepts, books, etc. -- it sees them automatically -- and can
        additionally hold entities nothing else can see by tagging
        them with its own id. Deliberately scoped to non-relationship
        entities only; relationship-entity scoping (does a
        project-local relationship between two global entities make
        sense, and if so what does it mean) is left for the future
        Project References work this release explicitly defers to,
        rather than guessed at here. Deterministic, sorted by id,
        matching this module's existing convention.

        Not wired into `FoundationCompiler`'s default compile pipeline
        as of v0.78.0 -- every existing compile still sees the full,
        unscoped Canon exactly as before this method existed. This is
        a query primitive for callers (a future Studio project view,
        `forge project` CLI commands, or a later compiler stage) to
        opt into, not a behavior change applied automatically to
        anything that already exists.
        """

        return tuple(
            sorted(
                (
                    entity
                    for entity in self.non_relationships()
                    if self._project_scope_id(entity) in (None, project_id)
                ),
                key=lambda entity: entity.id,
            )
        )

    #: `production`/`publishing` are the two ontology categories that
    #: describe compositional ownership (a Book HAS_BOOK_PAGE, a
    #: BookPage COMPOSES_SCENE, ...) rather than descriptive
    #: connection (a Character's FRIEND_OF, a Concept's REQUIRES) --
    #: see `RelationshipOntology.category_type_names`'s docstring for
    #: why `for_project()` walks only these two.
    _DEPENDENCY_CATEGORIES = ("production", "publishing")

    def for_project(self, project_id: str) -> ProjectComposition:
        """What Project `project_id` *intentionally* uses (v0.80.0 --
        "Project References"): its local entities, plus whatever it
        explicitly references via `PROJECT_REFERENCES` edges, plus
        each reference's structural dependencies. See
        `ProjectComposition`'s docstring for the full three-set
        breakdown and how this differs from `in_project()`.

        Deliberately does not replace or narrow `in_project()` --
        that method's broad "everything visible" answer is unchanged
        and still what every existing caller (Studio's Workspace/
        Project summaries, any future compiler consumer) gets unless
        it deliberately opts into this stricter view instead, per the
        brief's "preserve the existing broad `in_project()` behavior
        until consumers deliberately adopt the stricter, reference-
        aware query."

        Returns local/referenced/dependencies as empty tuples (not an
        error) if `project_id` doesn't resolve to a real Project or
        has no references yet -- consistent with this module's
        existing "return the empty case rather than raise" convention
        (e.g. `dependents()` with no acyclic types declared).
        """

        local = tuple(
            sorted(
                (
                    entity
                    for entity in self.non_relationships()
                    if self._project_scope_id(entity) == project_id
                ),
                key=lambda entity: entity.id,
            )
        )

        referenced = self.related(
            project_id, "PROJECT_REFERENCES", direction="outgoing"
        )

        excluded_ids = {entity.id for entity in local} | {
            entity.id for entity in referenced
        }

        dependency_types = self.ontology.category_type_names(
            *self._DEPENDENCY_CATEGORIES
        )

        dependency_ids: set[str] = set()

        for entity in referenced:
            for dependency in self.descendants(entity.id, types=dependency_types):
                if dependency.id not in excluded_ids:
                    dependency_ids.add(dependency.id)

        dependencies = tuple(
            sorted(
                (
                    entity
                    for entity in (
                        self.get(dependency_id)
                        for dependency_id in dependency_ids
                    )
                    if entity is not None
                ),
                key=lambda entity: entity.id,
            )
        )

        return ProjectComposition(
            project_id=project_id,
            local=local,
            referenced=referenced,
            dependencies=dependencies,
        )

    def related(
        self,
        entity_id: str,
        relationship_type: str,
        *,
        direction: Direction = "outgoing",
    ) -> tuple[CanonEntity, ...]:
        """Entities directly connected to ``entity_id`` by one
        relationship type, in a given direction. E.g.
        ``related("NUM-LESSON-000001", "TEACHES_CONCEPT")`` -- the
        Concepts a Lesson teaches; ``related(concept_id,
        "TEACHES_CONCEPT", direction="incoming")`` -- the Lessons that
        teach a Concept.
        """

        edges = self._edges(entity_id, (relationship_type,), direction)
        neighbor_ids = sorted(self._neighbor_id(edge, direction) for edge in edges)

        return tuple(
            entity
            for entity in (self.get(neighbor_id) for neighbor_id in neighbor_ids)
            if entity is not None
        )

    def scenes_for_character(self, character_id: str) -> tuple[CanonEntity, ...]:
        """Every Scene a Character canonically appears in, ordered by
        canonical story order -- a Scene's own Book `book_number`
        first, then the Scene's numeric id suffix as a stable
        tiebreaker within one Book (v1.7.0 -- "Canon-Governed
        Character-Scene Selection"). Reads the existing
        `FEATURES_CHARACTER` relationship (Scene -> Character,
        registered in the ontology since v0.19.0, and byte-for-byte
        consistent with every real Scene's own `participants` field --
        see `docs/architecture/CHARACTER_SCENE_SELECTION.md`) rather
        than introducing a second, duplicate relationship type or
        inferring participation from a Scene's name/summary/prompt --
        exactly the "resolve participation through explicit Canon
        relationships, never text inference" guarantee this method
        exists to provide.

        The one query both the Artwork Studio's Character-Artwork
        Scene picker and `artwork.pipeline.generate_take()`'s own
        enforcement call, so Studio, CLI, and any direct API caller
        can never disagree about which Scenes a Character belongs to.

        Returns an empty tuple if `character_id` is unknown or has no
        `FEATURES_CHARACTER` relationship pointing at it -- an empty
        result is a legitimate answer (a Character not yet placed in
        any Scene), never an error.
        """

        scenes = self.related(
            character_id, "FEATURES_CHARACTER", direction="incoming"
        )

        def _sort_key(scene: CanonEntity) -> tuple[int, int]:
            book_id = self._pointer_id(scene.get("book"))
            book = self.canon.entities.get(book_id) if book_id else None
            book_number = book.get("book_number") if book is not None else None
            book_number = book_number if isinstance(book_number, int) else 0

            suffix = scene.id.rsplit("-", 1)[-1]
            scene_number = int(suffix) if suffix.isdigit() else 0

            return (book_number, scene_number)

        return tuple(sorted(scenes, key=_sort_key))

    def traverse(
        self,
        start_id: str,
        *,
        types: Iterable[str] | None = None,
        direction: Direction = "outgoing",
        max_depth: int | None = None,
    ) -> tuple[str, ...]:
        """Breadth-first walk from ``start_id`` over the given
        relationship types (or every type, if omitted), returning the
        entity ids visited in traversal order (nearest first). The
        starting node itself is not included. Safe against cycles --
        already-visited nodes are never re-queued -- regardless of
        whether the relationship types involved are declared
        `acyclic` in the ontology, so this never hangs even on a
        malformed Canon.
        """

        if start_id not in self.graph.nodes:
            return ()

        visited = {start_id}
        order: list[str] = []
        frontier = [start_id]
        depth = 0

        while frontier and (max_depth is None or depth < max_depth):
            next_frontier: list[str] = []

            for node_id in frontier:
                edges = self._edges(node_id, types, direction)
                neighbor_ids = sorted(
                    {self._neighbor_id(edge, direction) for edge in edges}
                )

                for neighbor_id in neighbor_ids:
                    if neighbor_id in visited:
                        continue

                    visited.add(neighbor_id)
                    order.append(neighbor_id)
                    next_frontier.append(neighbor_id)

            frontier = next_frontier
            depth += 1

        return tuple(order)

    def orphaned_entities(self) -> tuple[CanonEntity, ...]:
        """Every entity touched by zero relationships, in either
        direction (v0.17.0 semantic integrity check). Not necessarily
        wrong -- a brand-new Concept with no relationships authored
        yet is orphaned by definition -- but worth surfacing. See
        `OrphanedEntityValidator` (numeria_forge.semantics) for an
        opt-in `forge validate` check built on this same method, and
        `CompilationReport`'s graph statistics for the count on every
        `forge compile` run.
        """

        ids = self.graph.orphaned_node_ids()

        return tuple(
            entity
            for entity in (self.get(entity_id) for entity_id in ids)
            if entity is not None
        )

    def learning_path(self, entity_id: str) -> tuple[CanonEntity, ...]:
        """The ordered sequence of entities to learn, prerequisites
        first, ending with ``entity_id`` itself (v0.18.0 -- "Learning
        Graph"). Where `prerequisites_of` gives the unordered
        transitive closure ("everything needed before X"), this gives
        the specific sequence to learn them in.

        A thin wrapper over `_ordered_path` scoped to `traversal:
        "learning"` (today: just `REQUIRES`) -- see `_ordered_path`
        for the algorithm and `_ordered_path`'s and
        `RelationshipOntology.acyclic_type_names`'s docstrings for why
        this is scoped by traversal rather than using every
        `acyclic`-declared type combined (v0.19.0 added a second
        acyclic, ordered relationship type, `FOLLOWS_SCENE`, for
        `.story_path` -- without this scoping the two would be
        combined into one meaningless topological order).
        """

        return self._ordered_path(entity_id, traversal="learning")

    def story_path(self, scene_id: str) -> tuple[CanonEntity, ...]:
        """The ordered reading sequence of Scenes, earliest first,
        ending with ``scene_id`` itself (v0.19.0 -- "Views over One
        Canon"). The narrative counterpart of `.learning_path`: same
        algorithm, scoped to `traversal: "story"` (today: just
        `FOLLOWS_SCENE`) instead of `"learning"`. Not a second graph
        engine -- `FOLLOWS_SCENE` is walked through the same
        `SemanticGraph` every other relationship type is, just via a
        different named, ontology-declared view. See
        `docs/architecture/CANONICAL_KNOWLEDGE_MODEL.md`.

        Returns an empty tuple if ``scene_id`` is unknown, if no
        relationship type is declared `acyclic` with `traversal:
        "story"` (nothing to order), or if the Scene graph actually
        contains a cycle.
        """

        return self._ordered_path(scene_id, traversal="story")

    def prerequisites_of(self, entity_id: str) -> tuple[CanonEntity, ...]:
        """Every entity ``entity_id`` transitively requires, nearest
        first -- "everything needed before X". Driven entirely by
        whichever relationship types the ontology marks `acyclic:
        true` *and* `traversal: "learning"` (`REQUIRES`, as of
        v0.15.0/v0.16.0); if none are declared, this returns an empty
        tuple rather than guessing.
        """

        return self._predecessors(entity_id, traversal="learning")

    def dependents(self, entity_id: str) -> tuple[CanonEntity, ...]:
        """Every entity that transitively requires ``entity_id``,
        nearest first -- the mirror of `prerequisites_of` (v0.26.0 --
        "Unified Semantic API"). Where `prerequisites_of(X)` answers
        "everything X needs", `dependents(X)` answers "everything
        that needs X" -- e.g. `dependents("CON-FUNCTION")` returns
        every Concept that transitively `REQUIRES` Function, including
        ones that require it indirectly through a chain of other
        Concepts. Scoped the same way `prerequisites_of` is: driven by
        whichever relationship types the ontology marks `acyclic:
        true` *and* `traversal: "learning"`; returns an empty tuple if
        none are declared.
        """

        acyclic_types = self.ontology.acyclic_type_names(traversal="learning")

        if not acyclic_types:
            return ()

        ids = self.traverse(entity_id, types=acyclic_types, direction="incoming")

        return tuple(
            entity
            for entity in (self.get(entity_id) for entity_id in ids)
            if entity is not None
        )

    def descendants(
        self,
        entity_id: str,
        *,
        types: Iterable[str] | None = None,
        max_depth: int | None = None,
    ) -> tuple[CanonEntity, ...]:
        """Every entity transitively reachable from ``entity_id`` by
        following outgoing edges -- "everything this entity points
        at, directly or indirectly" (v0.26.0). Unlike
        `prerequisites_of`, not scoped to any particular traversal or
        acyclic-ness: a named, self-documenting wrapper over
        `.traverse(direction="outgoing")` for callers who want "walk
        forward from X" in domain terms rather than needing to know
        `traverse`'s `direction` parameter. Defaults to every
        relationship type; pass `types` to narrow it, exactly like
        `.traverse`.
        """

        ids = self.traverse(
            entity_id, types=types, direction="outgoing", max_depth=max_depth
        )

        return tuple(
            entity
            for entity in (self.get(entity_id) for entity_id in ids)
            if entity is not None
        )

    def ancestors(
        self,
        entity_id: str,
        *,
        types: Iterable[str] | None = None,
        max_depth: int | None = None,
    ) -> tuple[CanonEntity, ...]:
        """Every entity that transitively points at ``entity_id`` --
        "everything that points at this entity, directly or
        indirectly" (v0.26.0). The mirror of `descendants`: a named
        wrapper over `.traverse(direction="incoming")`. Defaults to
        every relationship type; pass `types` to narrow it. This is
        the general-purpose counterpart to `dependents` (which is
        scoped to just the "learning"/`REQUIRES` traversal) -- e.g.
        `ancestors("CON-DERIVATIVE")` also picks up the Lesson that
        `TEACHES_CONCEPT` it, which `dependents` would not.
        """

        ids = self.traverse(
            entity_id, types=types, direction="incoming", max_depth=max_depth
        )

        return tuple(
            entity
            for entity in (self.get(entity_id) for entity_id in ids)
            if entity is not None
        )

    def impact_analysis(self, entity_id: str) -> ImpactAnalysis:
        """What would be directly or transitively affected if
        ``entity_id`` changed or were removed (v0.26.0). Built
        entirely on `ancestors(entity_id)` -- every entity connected
        to `entity_id` by any relationship type, in either direction
        of authorship (i.e. anything with an edge *pointing at*
        `entity_id`) -- grouped by `CanonEntity.type` so a caller can
        see "3 Lessons, 1 Curriculum" at a glance instead of having to
        count a flat list themselves.
        """

        affected = self.ancestors(entity_id)

        by_type: dict[str, list[CanonEntity]] = {}
        for entity in affected:
            by_type.setdefault(entity.type, []).append(entity)

        return ImpactAnalysis(
            entity_id=entity_id,
            affected=affected,
            affected_by_type={
                entity_type: tuple(entities)
                for entity_type, entities in sorted(by_type.items())
            },
        )

    def _predecessors(
        self, entity_id: str, *, traversal: str
    ) -> tuple[CanonEntity, ...]:
        """Everything `entity_id` transitively points at via
        outgoing, acyclic, `traversal`-scoped relationship types,
        nearest first. The shared implementation behind
        `prerequisites_of` (`traversal="learning"`); `.story_path`
        uses this internally too, to find every scene a given scene
        transitively follows.
        """

        acyclic_types = self.ontology.acyclic_type_names(traversal=traversal)

        if not acyclic_types:
            return ()

        ids = self.traverse(entity_id, types=acyclic_types, direction="outgoing")

        return tuple(
            entity
            for entity in (self.get(entity_id) for entity_id in ids)
            if entity is not None
        )

    def _ordered_path(
        self, entity_id: str, *, traversal: str
    ) -> tuple[CanonEntity, ...]:
        """The shared algorithm behind `.learning_path` and
        `.story_path`: a `traversal`-scoped topological order,
        reversed into "earliest first" order (see `.learning_path`'s
        original docstring for why the reversal is needed), then
        filtered down to just `entity_id`'s own transitive
        predecessors plus itself, preserving their relative order.
        """

        if entity_id not in self.graph.nodes:
            return ()

        acyclic_types = self.ontology.acyclic_type_names(traversal=traversal)

        if not acyclic_types:
            entity = self.get(entity_id)
            return (entity,) if entity is not None else ()

        relevant_ids = {entity_id} | {
            predecessor.id
            for predecessor in self._predecessors(entity_id, traversal=traversal)
        }

        try:
            whole_graph_order = topological_sort(self.graph, types=acyclic_types)
        except TopologicalSortError:
            return ()

        ordered = tuple(reversed(whole_graph_order))
        filtered_ids = (node_id for node_id in ordered if node_id in relevant_ids)

        return tuple(
            entity
            for entity in (self.get(node_id) for node_id in filtered_ids)
            if entity is not None
        )

    def _edges(self, node_id, types, direction):
        if direction == "outgoing":
            return self.graph.outgoing(node_id, types=types)

        if direction == "incoming":
            return self.graph.incoming(node_id, types=types)

        raise ValueError(
            f"direction must be 'outgoing' or 'incoming', got {direction!r}"
        )

    @staticmethod
    def _neighbor_id(edge, direction):
        return edge.target_id if direction == "outgoing" else edge.source_id

    @staticmethod
    def _pointer_id(value: object) -> str | None:
        """The `id` out of a `{id: ...}`-shaped pointer field (v0.78.0
        -- "Workspace Foundation"), or None if `value` isn't shaped
        like one. Shared by `projects_in_workspace` and
        `_project_scope_id` below; deliberately permissive (just
        checks for a string `id` key, not a matching `type`) since
        this Canon's pointer convention is inconsistent about whether
        `type` is present (compare Reel's `book: {id: ...}` with
        relationship `source`/`target`'s `{id, type}`).
        """

        if isinstance(value, dict):
            pointer_id = value.get("id")
            if isinstance(pointer_id, str):
                return pointer_id

        return None

    @classmethod
    def _project_scope_id(cls, entity: CanonEntity) -> str | None:
        """The Project id `entity` is scoped to via its optional
        `project: {id: ...}` field (v0.78.0), or None if it carries no
        such field -- i.e. it's global Canon, visible everywhere."""

        return cls._pointer_id(entity.get("project"))
