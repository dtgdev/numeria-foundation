"""`numeria_forge.agents.context` -- Agent Foundation (v7.2.0).

`ProductionContext` is the one shared object every specialist Agent
and the Producer itself read from -- the PRD's own "all agents share
the same production context" requirement (§6), satisfied by wrapping,
not replacing, the exact inputs `production.planner.plan_production()`
/ `production.jobs.create_job()` / `production.worker.
revalidate_and_run()` / `production.handlers.HandlerContext` already
each take today: one `KnowledgeQuery` (built fresh, once, per Producer
run -- never re-loaded mid-run, the same "a query is a point-in-time
snapshot" discipline `production.release.release_book()`'s own
docstring already states), the reels `compiled_root`, an optional
`music_root`, an optional `knowledge_root` (only required for
`artwork.generate`/`voice.generate`), and the operational
`var/production-jobs/` root `production.jobs.operational_root()`
already derives from a repository root.

This is deliberately a superset of `production.handlers.
HandlerContext`, not a parallel type: `HandlerContext` is scoped to
one handler's one execution; `ProductionContext` is scoped to one
Producer run across every Agent it might call during that run. Where
the two overlap (`query`/`compiled_root`/`music_root`/
`knowledge_root`), the fields are named and typed identically on
purpose, so `ProductionContext.handler_context()` below is a pure
field projection, never a re-derivation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from numeria_forge.knowledge.query import KnowledgeQuery
from numeria_forge.production.handlers import HandlerContext


@dataclass(frozen=True, slots=True)
class ProductionContext:
    """Shared, read-mostly context for one Producer run against one
    Production. Built once (`ProductionContext.build()`), passed by
    reference to every Agent the Producer calls during that run --
    never mutated, never rebuilt mid-run. A Producer that needs a
    truly fresh Canon read (e.g. after an Agent's execution wrote to
    Canon) builds a brand-new `ProductionContext`, the same way
    `worker.revalidate_and_run()` already insists its own `query` be
    built fresh immediately before every execution, never reused
    across one."""

    production_id: str
    query: KnowledgeQuery
    repository_root: Path
    compiled_root: Path
    music_root: Path | None = None
    knowledge_root: Path | None = None
    #: Who is driving this Producer run -- threaded straight through
    #: to `production.jobs.create_job(approved_by=...)` and
    #: `production.release.release_book(released_by=...)`, the same
    #: "approval is recorded, not gated" convention
    #: `production.approvals` already established (see that module's
    #: own docstring). `"agent-foundation"` by default for developer/
    #: test-mode runs (PRD §28's own explicit allowance); a real
    #: caller (CLI `--as`, a future Studio session) should always
    #: pass a real acting identity instead.
    acting_as: str = "agent-foundation"

    @property
    def operational_root(self) -> Path:
        from numeria_forge.production.jobs import operational_root

        return operational_root(self.repository_root)

    def handler_context(self) -> HandlerContext:
        """Project this shared context down to the narrower
        `HandlerContext` shape `production.handlers` functions
        require -- a pure field selection, not a re-derivation. See
        this module's own docstring for why the field names already
        line up."""

        return HandlerContext(
            query=self.query,
            compiled_root=self.compiled_root,
            music_root=self.music_root,
            knowledge_root=self.knowledge_root,
        )

    @classmethod
    def build(
        cls,
        production_id: str,
        *,
        query: KnowledgeQuery,
        repository_root: Path,
        compiled_root: Path,
        music_root: Path | None = None,
        knowledge_root: Path | None = None,
        acting_as: str = "agent-foundation",
    ) -> "ProductionContext":
        return cls(
            production_id=production_id,
            query=query,
            repository_root=repository_root,
            compiled_root=compiled_root,
            music_root=music_root,
            knowledge_root=knowledge_root,
            acting_as=acting_as,
        )
