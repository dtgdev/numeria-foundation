# v1.14.1 — Progressive Disclosure Context Panel

## What shipped

The permanently visible `StudioInspector` right rail (mounted on every Studio, every screen, always taking up a grid column) is gone. In its place, `ContextPanel` — a single component mounted once in `StudioShell.tsx`, right alongside `NavigatorRail` and `ContextBanner` — renders as a right-anchored overlay with three states:

- **Hidden** (default): a slim edge handle only.
- **Compact** (~320px): Status + Next Action, flat and non-collapsible.
- **Expanded** (~480px, 400px under 1120px): all seven shared sections, each independently collapsible, plus search-by-title filtering.

A fourth tier, **Developer Mode**, is a global (not per-Studio) checkbox in the panel footer. When on and the panel is Expanded, an extra "Developer" section appears with six sub-blocks: Canonical Data, Relationships, Entity IDs, Source Path, Diagnostics, Raw JSON. Off by default on every Studio, exactly as required.

## Shared Sections architecture

The spec's decisive constraint: "Every Studio uses the same section types. Only the data changes... No Studio invents custom layouts." Read literally, this collapses what could have been five bespoke per-Studio panel designs into one:

- **Status, Next Action, Related Assets, Metadata** — four new pure view-model builders in `shared/contextPanel/contextPanelProfile.ts`, deriving from data every Studio already loads centrally in `StudioApplication.tsx` (`selectedEntity`, `neighborData`, `productionFocus`).
- **Dependencies, Activity, Production** — not rebuilt. These reuse v1.14.0's `DependencyPanel`, `ActivityTimeline`, and `ProductionSidebar` verbatim, since those components are already self-contained and already scope themselves to whichever Book/Scene is active, regardless of which Studio the creator is viewing.

No new Canon entity types, no new relationships, no new backend endpoint — the same "no new endpoint, the graph already has it" discipline this project has followed since v0.25.

## Component list (as named in the spec)

- `ContextPanel.tsx` — orchestrator: panel state machine, keyboard shortcuts, localStorage persistence, header, search, Developer Mode toggle.
- `ContextPanelSection.tsx` — controlled collapsible section (chevron + title + body).
- `CompactContextView.tsx` — flat Status/Next Action blocks + `ProductionSidebar` + conditional `DependencyPanel`.
- `ExpandedContextView.tsx` — all seven sections as collapsible `ContextPanelSection`s with search filtering.
- `DeveloperContextView.tsx` — the six developer sub-blocks, gated behind Developer Mode + Expanded state.

## Interaction & persistence

- `]` toggles Hidden ↔ Compact. `Shift+]` expands the panel and expands every section. `Shift+[` collapses every section. All three are ignored while focus is inside an input/textarea/contenteditable.
- Panel state persists per Studio: `numeria-studio.contextPanel.<section>` in localStorage, one key per `StudioSection`, defaulting to `"hidden"`.
- Developer Mode persists globally: `numeria-studio.developerMode`, a single `"true"/"false"` key shared across all Studios.
- Both follow the established `try { localStorage... } catch {}` best-effort pattern used since v1.13.0.

## Layout mechanics

`StudioShell`'s CSS grid dropped from 4 tracks back to 3 (`sidebar / navigator-rail / canvas`) — the old fixed `--numeria-inspector-width` column is gone. `ContextPanel` is `position: fixed`, anchored to the right edge below the header, `z-index: 900`. This satisfies both halves of the spec at once: Hidden state reclaims 100% of the old inspector column for the canvas, and Compact/Expanded "slide over the workspace" rather than pushing it, since the panel is an overlay, not a grid track.

## Accessibility & motion

- `role="complementary" aria-label="Context Panel"` on the panel; each section toggle has `aria-expanded`.
- Screen-reader announcements via a visually-hidden `aria-live="polite"` region: "Context Panel Compact" / "Context Panel Expanded" / "Context Panel Collapsed" fire on every state change, including keyboard shortcuts.
- 250ms open animation (slide + fade), reduced-motion media query disables it entirely (chevron rotation too).
- Mobile (`max-width: 760px`): the panel becomes a bottom sheet (`max-height: 70vh`, slides up from the bottom) and the handle relocates to a floating pill in the corner. Tablet width (1120px) narrows Expanded from 480px to 400px; a true distinct "overlay" tablet treatment beyond that width narrowing was not built — flagged as deferred below.

## Verified

- `npx tsc -b --force`: clean.
- `StudioInspector.tsx`/`.css` deleted; confirmed via repo-wide grep zero remaining code references (three prose-only comment mentions left untouched, describing history accurately).
- `git status --short` (excluding pre-existing unrelated `knowledge/` residue) shows exactly the expected file list: new `components/contextPanel/`, new `shared/contextPanel/`, modified `StudioApplication.tsx`/`StudioShell.tsx`/`StudioShell.css`/`components/layout/index.ts`, deleted `StudioInspector.tsx`/`.css`.
- Hidden-by-default confirmed by construction: `readPanelState()` returns `"hidden"` for any section with no existing localStorage key, which is the state of every Studio on first visit.

## Explicitly deferred (honest gaps)

- **Per-section collapse-state persistence**: which sections are expanded/collapsed resets each session (only the overall panel state — hidden/compact/expanded — persists). The spec doesn't explicitly require section-level persistence, but a future pass could add it.
- **200ms close animation**: the 250ms open animation is implemented; because Hidden state unmounts the panel (returns the handle button instead), there's no exit transition to animate — closing is instant. A true exit animation would need to keep the panel mounted during a closing phase; not built this release.
- **True Tablet-specific overlay behavior**: the spec calls out Desktop/Tablet/Mobile as three distinct responsive treatments ("Desktop: slides over, Tablet: overlays, Mobile: bottom sheet"). What shipped is two breakpoints — a width-narrowing step at 1120px and a full bottom-sheet transformation at 760px — rather than a visually distinct tablet-specific overlay treatment.
- **Full request-level lazy loading**: Developer Mode's section computation is skipped unless Developer Mode is on AND the panel is Expanded (component-render-level gating). `entities`/`neighborData` themselves are already loaded by `useStudio()` for the whole app regardless of panel state — this release doesn't add new network-level lazy loading beyond what already existed.

## Backward compatibility

Presentation-only, as required. No Studio component, no production/Canon domain logic, no compiler stage, and no routing changed. `StudioShell`'s public props changed shape (`contextPanel: ReactNode` replaces the four `inspector*` props), but that's the only API surface touched, and it's internal to `apps/studio/frontend` — no external consumer of this shape exists.
