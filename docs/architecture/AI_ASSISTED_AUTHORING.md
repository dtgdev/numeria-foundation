# AI-Assisted Authoring (v0.31.0, Phase 3: AI-Assisted Authoring)

## What this is, and what it deliberately is not

`docs/architecture/AI_ARCHITECTURE.md` -- Numeria's founding AI vision
doc -- names five AI roles: AI Tutor, Story Guide, Creative Assistant,
Canon Reviewer, Curriculum Assistant. Before this version none of them
existed anywhere in the repo: no LLM SDK dependency, no API key
configuration, nothing. This version builds exactly one of the five --
**Creative Assistant** -- and stops there, matching this session's
one-phase-per-version discipline and the user's own four-phase
roadmap (Compiler Integration, Canon Authoring, AI-Assisted Authoring,
Visual Build Explorer).

Concretely: an AI draft generator for the four entity types v0.30.0
("Canon Authoring") already built real creator flows for -- Character,
Concept, Scene, Relationship. A person writes a brief ("a character
who explores fractions through baking"), the assistant drafts field
values grounded in the real Canon, and the draft lands in the *same*
creator dialog a person fills out by hand. Nothing about validation or
publishing changes: the AI never calls `validate_draft`/`publish`
itself, so every AI-drafted field still goes through v0.30.0's
real-time Canon validation and an explicit human Validate/Publish
click before anything reaches `knowledge/`. `AI_ARCHITECTURE.md`'s own
words -- "AI assists. Humans create. The Canon decides." -- describe
this literally, not aspirationally: there is no code path in this
version where an AI-drafted field skips a check a hand-typed one would
go through.

Canon Reviewer (contradiction/duplicate detection), Curriculum
Assistant (lesson plans, quizzes), AI Tutor, and Story Guide are all
explicitly out of scope for this version -- deferred to future
versions, not attempted here.

## Design

### Context assembly and structured drafting

`apps/studio/backend/app/services/ai_assist_service.py` is the whole
feature. For a given entity type, `_build_context()` gathers real
Canon entities relevant to that draft (existing Characters/Concepts
for tone when drafting a Character; existing Concepts for
`related_concepts` when drafting a Concept; existing Books/Characters/
Concepts for `book`/`participants`/`concepts` when drafting a Scene;
the two already-chosen endpoint entities when drafting a Relationship)
and formats them into the prompt as plain text, alongside returning
which real IDs are valid for each reference-type field.

The model is called through the Anthropic Python SDK's tool-use
(function-calling), not asked to emit JSON in prose: `_tool_schema()`
declares one tool per entity type whose `input_schema` mirrors the
real `CharacterDraft`/`ConceptDraft`/`SceneDraft`/`RelationshipDraft`
Pydantic models field-for-field, including their `minLength`/
`maxLength` constraints translated directly into JSON Schema. The call
uses `tool_choice` to force that specific tool, so the response is
always a structured object matching the real draft shape -- there's no
"the model didn't format its JSON right" failure mode to parse around.

Relationship's `type` field goes one step further: its JSON Schema
uses `enum` against the same fixed list of relationship types
`RelationshipCreatorDialog.tsx`'s dropdown already offers
(`RELATIONSHIP_TYPES`, mirrored in the service module). The model
cannot return a value outside that list even if it tried -- not "the
validator would catch it," but "the response format doesn't allow it."

### Two hallucination guardrails, not one

`AI_ARCHITECTURE.md`: "AI is not the source of truth. The Knowledge
Graph is." Two independent mechanisms enforce that here:

1. **Prompt instruction** -- the system prompt tells the model to only
   reference IDs from the "Relevant existing Canon entities" list it
   was given, never to invent one.
2. **Programmatic filtering** -- `_filter_known_references()` then
   checks every reference-type field the model actually returned
   (`Concept.related_concepts`, `Scene.book`/`participants`/
   `concepts`) against the real ID set `_build_context()` assembled,
   and silently drops anything that isn't real. The prompt instruction
   is a request; the filter is the actual guarantee. A test in
   `tests/test_ai_assist_bypass.py`-equivalent coverage (see
   "Tests and verification" below) proves this by injecting a
   deliberately fake ID and confirming it's dropped.

Beyond that, real-time Canon validation (v0.30.0's `validate_draft`)
still runs when the person clicks "Validate Draft" in the dialog, same
as any hand-typed draft -- a third, independent layer, already built,
untouched by this version.

### "AI may recommend. Humans approve."

`AiDraftRequest.partial` carries whatever the person has already typed
into the form, keyed the same as the real Draft models. Any field
present and non-empty in `partial` is sent to the model as "already
provided, keep unchanged" *and* is force-overwritten back onto the
model's output after the call returns (`generate_draft()`'s final
merge loop) -- regardless of what the model actually returned for that
field. A deliberate human choice can never be silently clobbered by a
model response, even if the model doesn't follow the prompt
instruction perfectly.

### Explainability

Every tool schema requires a `rationale` field (1-3 sentences); the
response also returns `context_entities` -- exactly which real Canon
entity IDs were shown to the model as grounding. The frontend surfaces
both after a draft is applied, so "why did the assistant draft this"
is always answerable, not just "here's some generated text."

### Configuration

`ANTHROPIC_API_KEY` (required) and `NUMERIA_AI_MODEL` (optional,
defaults to `claude-sonnet-4-5-20250929`) are read from the backend
process environment. `GET /api/ai/status` reports whether the key is
set without requiring a failed draft attempt first -- the frontend
calls it on mount and disables the "Draft with AI" button with a plain
explanation ("Set ANTHROPIC_API_KEY...") when it isn't, rather than
only surfacing the gap after a person tries and gets an error.
`anthropic` is imported lazily, only inside `generate_draft()` -- the
rest of Studio (including every other AI-unrelated endpoint) runs
identically whether or not the package is even installed.

**v4.0.4 -- local setup.** `app/main.py` loads
`apps/studio/backend/.env` (via `python-dotenv`, if present) before
anything else runs, so `ANTHROPIC_API_KEY` can be set once in a
gitignored file instead of re-exported in every shell that starts the
server. Copy `apps/studio/backend/.env.example` to
`apps/studio/backend/.env`, fill in the real key, then:

```
cd apps/studio/backend
.venv/bin/pip install -r requirements.txt   # picks up python-dotenv
.venv/bin/uvicorn app.main:app --reload --port 8001
```

A shell-exported `ANTHROPIC_API_KEY` still wins over `.env` if both are
set (python-dotenv's own default: never overwrite a real env var).
`GET /api/ai/status`'s `reachable` field (v4.0.3) tells the Studio
Co-Pilot panels apart -- "unreachable" (backend not running) versus
"unconfigured" (backend running, no key set) -- which is the fastest
way to tell whether `.env` was picked up: if the Studio UI still says
"Can't reach the AI backend," the server needs restarting, not the key
rechecking.

## New backend surface: `/api/ai/*`

- `GET /api/ai/status` -- `AiStatusResponse` (`configured`, `model`,
  `detail`).
- `POST /api/ai/draft` -- `AiDraftRequest` in (`entity_type`, `brief`,
  `partial`) / `AiDraftResponse` out (`draft`, `rationale`,
  `context_entities`). Maps `AiAssistUnavailableError` (no API key, or
  the `anthropic` package isn't installed) to 503; any other failure
  (a real API call that errors, e.g. auth/network/rate limit) to 502.
  A malformed `entity_type` is rejected before it ever reaches the
  service, by `AiDraftRequest`'s own `Literal["Character", "Concept",
  "Scene", "Relationship"]` type -- a 422 from FastAPI/Pydantic request
  validation.

## New frontend surface: `AiDraftPanel`

One shared component
(`src/components/creator/AiDraftPanel/AiDraftPanel.tsx`), dropped into
all four creator dialogs (`CharacterCreatorDialog`,
`ConceptCreatorDialog`, `SceneCreatorDialog`,
`RelationshipCreatorDialog`) rather than four bespoke ones -- a brief
textarea, a "Draft with AI" button, and (after a draft is applied) the
rationale and grounding-entity list. It checks `/api/ai/status` on
mount and disables itself with the plain "AI drafting is off" message
when unconfigured.

Each dialog passes its own current field values as `partial` (so
already-typed fields are locked, per the guarantee above) and supplies
an `onApply` callback that merges the returned `draft` fields into its
own React state -- including converting list fields (`personality`,
`real_world_examples`/`related_concepts`, `participants`/`concepts`)
back into the comma-separated text inputs those dialogs already use
for editing. `applyAiDraft()` in each dialog file does this merge
explicitly per field (matching this codebase's established convention
of small per-file helpers over a shared generic one -- see
`splitList()` already duplicated across `ConceptCreatorDialog.tsx`/
`SceneCreatorDialog.tsx`).

`RelationshipCreatorDialog` is the one dialog with a materially
different flow: its `source` is fixed by whatever was already selected
in Canon Explorer, and `target` is chosen from a real-entity search
grid -- there's no "draft everything from scratch" case. Its
`AiDraftPanel` is disabled until both are chosen
(`disabled={!sourceEntity || !targetId}`) and, once enabled, only ever
drafts `type` and `summary` -- `source`/`target` are sent as context
(so the model can ground its choice in the two real entities) but
`type` and `summary` are deliberately *not* included in the panel's
`partial`, so the model is free to propose them rather than being told
to "keep unchanged" the dropdown's non-empty default value.

## What's deferred

- **Canon Reviewer, Curriculum Assistant, AI Tutor, Story Guide** --
  the other four roles `AI_ARCHITECTURE.md` names. Each is a
  meaningfully different capability (contradiction detection across
  the whole graph; lesson-plan/quiz generation; a conversational
  tutoring surface; a reader-facing story companion) deserving its own
  scoped version, not squeezed into this one alongside Creative
  Assistant.
- **No multi-turn refinement.** Each "Draft with AI" click is one
  independent request with no memory of a previous draft in the same
  session -- there's no "make the mission more adventurous" follow-up
  turn. A real conversational loop is a larger UI and backend change.
- **No two-step approve/apply UI.** A generated draft fills the
  dialog's fields immediately rather than showing a diff the person
  explicitly accepts field-by-field. This is a considered scope
  choice, not an oversight: the person still must explicitly click
  Validate and Publish afterward, and can freely edit any AI-filled
  field before doing either -- but a more granular per-field
  accept/reject UI is a reasonable future enhancement.
- **No rate limiting, cost controls, or usage tracking.** Every
  `POST /api/ai/draft` makes one real API call with no caching,
  throttling, or budget awareness. Fine for a single local author;
  would need attention before any shared/hosted deployment.
- **No streaming.** The dialog shows a "Drafting..." button state for
  the duration of the (synchronous) request rather than streaming
  partial output.
- **Scene's flat-list reference-existence gap (from v0.30.0) is
  unaffected either way.** The AI's own `_filter_known_references`
  guardrail keeps AI-suggested `participants`/`concepts` honest against
  the real Canon regardless of that separate, already-documented gap
  in `IdOnlyReferenceValidator`.

## Tests and verification

- `apps/studio/backend/tests/test_ai_router.py` -- a real
  `fastapi.testclient.TestClient` suite. Runs with `ANTHROPIC_API_KEY`
  explicitly unset (via an autouse fixture, so a developer's own shell
  environment can't change what the suite proves): confirms
  `/api/ai/status` reports `configured: false` with a clear `detail`;
  confirms `/api/ai/draft` returns 503 (not 500) in that state;
  confirms a malformed `entity_type` is rejected with 422 before
  reaching the service; and -- since this environment can make no real
  Anthropic API call -- monkeypatches `ai_assist_service.generate_draft`
  with a canned `AiDraftResponse` to prove the router's request
  forwarding and response serialization are correct end to end, plus a
  matching test that a raised `RuntimeError` maps to 502.
- This session's sandbox has no network access, so the `anthropic`
  package could not be installed and no real model call could be
  exercised in-session (the same limitation this session has
  documented for `fastapi`/`pydantic`/`httpx` since v0.29.0). What
  *was* verified directly, via a standalone bypass script that loads
  the real `ai_assist_service.py` file with stubbed `app.services`/
  `app.models.ai` modules (avoiding the `pydantic` import chain
  entirely, matching v0.30.0's `canon_validation.py` bypass-testing
  approach): `_build_context()` for all four entity types against both
  synthetic stub entities and this monorepo's actual `knowledge/`
  Canon (36 real entities, including all 9 real Characters and all 8
  real Concepts); `_filter_known_references()` dropping a deliberately
  fake ID while keeping a real one, against real Concept IDs; every
  entity type's tool schema requiring `rationale`; Relationship's
  `type` schema being constrained to the exact real enum; `_is_present`
  correctly distinguishing empty from real values; and the
  already-provided-fields-always-win merge contract. Ten and five
  assertions respectively passed against synthetic and real-Canon data.
  Run `cd apps/studio/backend && .venv/bin/pip install -r
  requirements.txt && .venv/bin/pytest tests/` locally (with
  `ANTHROPIC_API_KEY` set, for a real end-to-end draft) to execute the
  full suite including a genuine model call.
- `packages/numeria-forge` is completely untouched by this version
  (confirmed via `git status`) -- no regression risk there, and no
  re-run was needed.
- Frontend: `tsc -b` passed with zero errors across every changed and
  new file (`api/ai.ts`, `AiDraftPanel.tsx`, and all four creator
  dialogs). `vite build`/`oxlint` remain unrunnable in this sandbox for
  the same `darwin-x64`-native-binary reason documented since
  v0.29.0.
