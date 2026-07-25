# Production Planning Expansion (v0.49.0)

v0.48.0 registered the Production Planning Canon (Shot, Page, Sequence, Asset)
and proved the whole pipeline against one scene. This release finishes the
proof of concept into full coverage -- all 18 real scenes now have Shots,
Pages, and a Sequence -- and, per the brief, uses the resulting real
variation to recommend what Build Explorer's production-planning UI should
actually look like, before any of it gets built.

## The classification

Every scene was read in full (`summary`, `emotional_beat`, `visual_action`,
`video_adaptation`, `animation_cues`) and sorted into one of five categories:

| Category | Scenes | What defines it |
| --- | --- | --- |
| dialogue-heavy | 1, 7, 15 | A new guide character explains something at length; the camera mostly holds and listens. |
| action-heavy | 8, 12, 13, 17 | Physical motion carries the demonstration -- a jittery cart, a shrinking-step walk, a freeze-frame run, planks hammering onto a hull. |
| concept-demonstration | 3, 4, 5, 6, 11, 16 | The scene's whole job is showing a math idea happen, step by step, in front of the reader. |
| transition | 10 | Connective tissue -- closing one mystery, bridging to the next, no new idea taught. |
| emotional-anchor | 2, 9, 14, 18 | The scene's job is a feeling (wonder, relief, reflection, closure), not a demonstration. |

This distribution is itself informative: concept-demonstration dominates
(6 of 18, expected -- half the books exist to teach something) while
transition is nearly absent (1 of 18 -- most scenes do double duty as
demonstration *and* connective tissue, so "pure" transition is rare). That
skew is real signal, not a modeling gap; see "What the shape says about
Studio" below.

## The density rubric

| Category | Shots | Pages | Sequences |
| --- | --- | --- | --- |
| dialogue-heavy | 4 | 2 | 1 |
| action-heavy | 5 | 2 | 1 |
| concept-demonstration | 4 | 3 | 1 |
| transition | 3 | 1 | 1 |
| emotional-anchor | 4 | 2 | 1 |

Every scene gets exactly one Sequence -- grouping is a per-scene concern,
not something that scales with content density. Page count is the one
lever that varies by *demonstration* need rather than *pacing*:
concept-demonstration scenes get an extra page because a step-by-step idea
genuinely needs more panels to land on the page the way it lands on screen;
transition scenes get only one because there's nothing new to illustrate.

**Content, not invention.** Every Shot's `motion` and every Page's
`illustration_prompt` is derived from that scene's own already-authored
`video_adaptation` beats and `animation_cues` -- nothing here is fabricated
prose. Beats are parsed directly off their timecodes for shot ordering and
`duration_seconds`; when a category's shot target exceeds the beat count,
additional Shots are drawn from that scene's own `animation_cues` (each
cue used at most once, so no Shot duplicates another's content).

**Honest shortfall.** Three scenes -- *The First Clue of Change* (concept-
demonstration), *The Single Perfect Touch*, and *Building the Whole Fleet*
(both action-heavy) -- landed one Shot short of their category's target.
Their `animation_cues` were already fully consumed enriching earlier Shots'
terse `video_adaptation` fragments, leaving nothing left to draw an extra
insert shot from. Rather than pad the gap with an invented beat, the
generator left them short -- 68 Shots exist for 71 targeted, all genuinely
traceable to real prose. Filling that last shot per scene, if wanted, is a
small follow-up that needs a person, not a script: judging what's actually
missing from the coverage rather than synthesizing filler.

## What got built

- **68 new Shots** (72 total with v0.48.0's proof of concept), each with
  `camera_framing` classified from its source text (Wide establishing shot,
  Close-up, Freeze-frame, Split-screen, Rack focus, Time-lapse, ...),
  `duration_seconds` from its video_adaptation timecode, a category-tuned
  `transition`, and `dialogue_reference` set only where the source text
  actually describes a line, explanation, or voiceover.
- **39 new Pages** (41 total), each with `illustration_prompt` drawn from
  the scene's `visual_action`, alternating layout (`Full-page splash`,
  `2-panel spread`, `3-panel vertical sequence`) and matching `panel_count`.
- **17 new Sequences** (18 total), each with `pacing` set from its
  category's tone, `transitions` naming the category's dominant edit, and
  `emotional_arc` carrying the scene's own `emotional_beat` forward.
- **9 new reusable Assets** (12 total): three per-book backdrops (The
  Bridgeworks, The Horizon Overlook, Integral's Harbor -- Book 1 reuses
  v0.48.0's Observatory backdrop) plus six recurring effect/sound assets
  (Book of Change Ink Reveal, Motion Contrast Effect, Landmark Paradox
  Glow, Freeze-Frame Line Reveal, Accumulation Rhythm Cue, Golden Coin
  Reveal) assigned wherever a scene's own text names that visual motif.
- **320 new relationship entities** (578 total in `knowledge/relationships/`
  after this release) wiring every Shot/Page/Sequence/Asset to its Scene,
  focus Character, containing Sequence, and used Assets.

## What the real variation actually looks like

Measured against the real, compiled Canon (`FoundationCompiler` output,
not the generator's targets):

| Metric | Value |
| --- | --- |
| Shots per Scene | min 3, max 5, avg 4.0 |
| Pages per Scene | min 1, max 3, avg 2.28 |
| Shots per Sequence | min 3, max 5, avg 4.0 (identical to Shots/Scene -- every Shot belongs to exactly one Sequence) |
| Shots with a resolved focus Character | 59 / 72 (the other 13 are establishing/wide/ensemble shots, deliberately unfocused) |
| Asset reuse | 12 Assets, 65 USES_ASSET edges total -- heaviest reuse: the Observatory backdrop (13 uses), Book of Change Ink Reveal (10 uses), the three other backdrops (8 uses each) |

By category (avg Shots / avg Pages per scene): dialogue-heavy 4.00 / 2.00,
action-heavy 4.50 / 2.00, concept-demonstration 3.83 / 3.00 (the shortfall
scene pulls this slightly under its 4-shot target), transition 3.00 / 1.00,
emotional-anchor 4.00 / 2.00.

## What the shape says about Studio

This is the actual deliverable the user asked for: enough real variation to
know which UI pattern fits which view, rather than guessing ahead of data.

- **Shots want a timeline or storyboard grid, not a table.** Every Shot
  carries `shot_number` (strict order within its Scene), `duration_seconds`,
  and `camera_framing` -- exactly the fields a horizontal, duration-
  proportional timeline needs, and the 3-5-shot range per Scene is short
  enough that a storyboard grid (one thumbnail card per Shot, left to
  right) reads just as well. A flat table of Shots would bury the one
  thing that matters most about them -- their order and pacing -- as just
  another column.
- **Pages want a page-spread reader, not a table or timeline.** `page_number`
  and `panel_count` are about layout and reading order, not time --
  a book-style spread view (pages side by side, panel subdivisions drawn
  in) is the direct visual analog of what a Page *is*, the same way the
  Shot timeline is the direct analog of a Shot.
- **Sequences don't need their own top-level view.** Every Sequence exists
  to group exactly one Scene's Shots (1:1 with Scene, avg 4 Shots each) --
  it's the *container* for the Shot timeline, not a separate browsing
  surface. Fold it into the Shot timeline view as the timeline's header
  (pacing/transitions/emotional_arc as timeline metadata), not a fifth tab.
- **Assets want a table, plus a lightweight reuse indicator.** Twelve
  Assets with real fan-out (one used 13 times, several used 8+ times) is
  exactly what a sortable/filterable table is for -- filter by
  `asset_type`, sort by usage count. A full dependency-graph visualization
  for 12 nodes would be overbuilt; what's actually useful is a "used by N
  Shots/Pages" count per row (Build Explorer already resolves this via
  `used_by` -- see `production_element`'s Asset branch in
  `generate_missing_assets.py`) that expands to the list on demand, not a
  force-directed graph nobody asked to navigate.
- **Scenes want the entry-point table.** A one-row-per-Scene overview
  (category badge, Shot count, Page count, completeness) is the natural
  landing view -- it generalizes the existing `ScenesTab`'s "X/7 fields
  authored" badge pattern to production-planning coverage, and is the
  right place to *filter by category* (see "closer and closer" jumping out
  as 5 shots vs. "the pattern holds" at 3 -- exactly the kind of thing a
  sortable overview table surfaces and a flat list doesn't).
- **A true dependency graph is real, but secondary and scoped narrow.**
  The one relationship in this data that genuinely benefits from graph
  visualization -- rather than being adequately served by a table or
  timeline -- is Asset reuse *across scenes* (a backdrop asset spanning
  four scenes in the same book). That's a legitimate future addition, but
  it's a small, Asset-scoped graph (12 nodes), not a general-purpose canon
  graph -- `Build Explorer` already has a broader dependency-graph view for
  the whole Canon (v0.30.0), and this would be a filtered lens on that,
  not new graph infrastructure.

In short: **Scene table -> (Shot timeline/storyboard + Page spread reader)
per scene -> Asset table with reuse counts**, with a narrow Asset-reuse
graph as a later, optional addition. Four view types from the user's list
of five turn out to earn their place; a general-purpose dependency graph
does not, for content this size -- that's a genuine finding this round's
real variation made possible, not something guessable from the v0.48.0
proof of concept alone.

## Verification

- Real `FoundationCompiler().compile()` against a full scratch copy: 0
  errors, 72 warnings (identical to the v0.48.0 baseline -- no new
  validation issues from 17 scenes' worth of content).
- `build/production/` contains 143 `PRODUCTION_ELEMENT.md` files (72 Shots
  + 41 Pages + 18 Sequences + 12 Assets) and 143 matching `README.md`
  files.
- Determinism: two full compiles produce byte-identical output across all
  507 non-report files.
- The opt-in `ProductionPlanningValidator` returns 0 diagnostics against
  the fully expanded Canon -- every Shot/Page has its `HAS_SHOT`/`HAS_PAGE`
  relationship, every Sequence groups at least one Shot.
- Full package regression: 661 tests passing (unchanged from v0.48.0 --
  this release is pure content, no code changes).
- No duplicate IDs across any of the 578 relationship entities or 143 new
  Shot/Page/Sequence/Asset entities (checked directly against the loaded
  Canon, not just the generator's own bookkeeping).

## What's deferred

- The one-shot shortfall on 3 scenes (see above) -- fillable later by a
  person, not a script.
- Actually building the Scene-table / Shot-timeline / Page-spread / Asset-
  table Studio UI this analysis recommends -- this release is content plus
  the design recommendation, not the implementation. Matches the
  "capability and data first, Studio wiring later" split v0.45.0, v0.47.0,
  and v0.48.0 all used.
- The narrow Asset-reuse graph view -- real, but correctly scoped as a
  later, optional addition rather than this round's headline UI.
