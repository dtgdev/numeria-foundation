"""`numeria_forge.agents.specialists.voice` -- Agent Foundation
(v7.2.0). `VoiceDirectorAgent` mirrors `ArtDirectorAgent` exactly, one
medium over: `run_voice_workflow` (recommended-only) and
`voice.generate` (real, job-backed, calling `production.handlers.
_voice_generate_handler()` -> `voice.pipeline.generate_take()`, the
same pipeline `forge voice generate` already uses)."""

from __future__ import annotations

from dataclasses import replace

from numeria_forge.agents.context import ProductionContext
from numeria_forge.agents.contract import Agent
from numeria_forge.agents.result import AgentResult, ResultCategory, human_decision_required
from numeria_forge.agents.task import AgentTask
from numeria_forge.agents.specialists._execution import run_job_task


class VoiceDirectorAgent(Agent):
    id = "voice-director"
    name = "Voice Director"
    domain = "voice"
    capabilities = ("run_voice_workflow", "voice.generate")

    def execute(self, task: AgentTask, context: ProductionContext) -> AgentResult:
        if task.action_id == "run_voice_workflow":
            from numeria_forge.production.planner import plan_production

            plan = plan_production(
                task.production_id,
                query=context.query,
                compiled_root=context.compiled_root,
                music_root=context.music_root,
            )
            reason = next(
                (a.reason for a in plan.recommended_actions if a.action_id == task.action_id),
                "The narration voice workflow has not been run for this Production.",
            )
            return human_decision_required(self.domain, task.action_id, reason)

        prepared = self._with_target(task, context)
        result = run_job_task(self.domain, prepared, context)
        return self._flag_pending_review(result, prepared, context)

    def _with_target(self, task: AgentTask, context: ProductionContext) -> AgentTask:
        if task.parameters and task.parameters.get("voice_line_id"):
            return task
        from numeria_forge.production.parameters import list_eligible_targets

        targets = list_eligible_targets("voice.generate", task.production_id, context.query)
        if not targets:
            return task
        return replace(task, parameters={"voice_line_id": targets[0].id})

    def _flag_pending_review(
        self, result: AgentResult, task: AgentTask, context: ProductionContext
    ) -> AgentResult:
        if result.category != ResultCategory.COMPLETED:
            return result
        voice_line_id = (task.parameters or {}).get("voice_line_id")
        if not voice_line_id:
            return result

        takes = context.query.related(voice_line_id, "HAS_VOICE_TAKE", direction="outgoing")
        pending = [t for t in takes if not t.get("published")]
        if len(pending) <= 1:
            return result

        options = tuple(str(t.id) for t in pending)
        return replace(
            result,
            requires_human_decision=True,
            decision_prompt=(
                f"'{voice_line_id}' now has {len(pending)} un-approved draft takes -- "
                "which sounds more right, and should become canon?"
            ),
            decision_options=options,
        )
