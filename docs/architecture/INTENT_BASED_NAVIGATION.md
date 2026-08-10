# Intent-Based Navigation (v7.11.0)

## The PRD that drove this release

A full formal PRD, verbatim title "v7.10.0 -- Intent-Based Navigation / Search Should Open Workspaces, Not Describe Them" (its own header collided with two releases already shipped this session -- Art Department and a same-day hotfix -- so this ships as v7.11.0 instead, per this project's standing practice of silently correcting version collisions and documenting the correction here). Its core line: "Searching is navigation. Searching is workflow. Searching is production... You never navigate Numeria. Numeria navigates you." The ask: typing a bare entity name ("Vector"), a department name ("Artwork"), or a production command ("Finish Vector") should open the right workspace directly, with the Producer narrating from the destination -- never a "here's what I found" card the creator still has to click through.

## What shipped

- **Bare entity names open the entity.** `intentResolver.ts`'s `parseIntent` now falls back to `ENTITY_LOOKUP` for any input that doesn't match a more specific pattern (filter, WHAT_TO_WORK_ON, BLOCKERS, department, publish, continue, "open .../show me ...", domain-qualified list) -- so "Vector", "Detective Derivative", "Lady Limit" all resolve without needing an "open" prefix first.
- **Real ambiguity detection.** `findEntitiesByNameAnyType` (new) returns every real Character/Book match instead of only the first, with exact-name matches winning outright over substring matches. Verified against real Canon data (not assumed): a bare "Vector" resolves to exactly the Character (its name is exactly "Vector"; the two Books titled "Vector: Finding the Way Home" only substring-match), while "Derivative" is a genuine collision -- Character "Detective Derivative" and the Book "The Adventures of Detective Derivative" both substring-match -- and correctly surfaces both as a disambiguation. "Reliable Bridge", "Limit", "Variable", "Captain Integral" were also traced against the real Canon and each resolves to exactly one real entity. See the Real-data trace section below for the actual script output.
- **Auto-navigation on a clear single match.** `FrontDoor.tsx`'s `runIntent`: an `ENTITY_LOOKUP` or `CONTINUE` intent that resolves to exactly one entity now calls the existing `goToTask(section, entityId)` directly (the same navigation Continue Creating/My Drafts already use) instead of rendering a Front Door result card. Computed and navigated before any Front Door state is set, so the page never flashes an intermediate "found a match" card on the way out.
- **One-step disambiguation, reusing existing UI.** Two or more matches fall through to the existing `composeDisambiguation` card (previously only reachable from the v7.8.0 domain-qualified name search); its chips already resolve through `open <name>` -> `ENTITY_LOOKUP`, which now exact-matches to one item and auto-navigates -- no new disambiguation-selection code needed.
- **Department navigation.** New `OPEN_DEPARTMENT` intent + `DEPARTMENT_ALIASES` map (built only from real `StudioRegistry.ts` ids/titles: Art Department, Animation Studio, World Forge, Canon Studio, Canon Graph, Book Studio, Hero Forge, Story Forge, Scene Planning, Mission Control, Production Center, My Drafts, Workspace, Explorer, Story Reel, Compiler, Diagnostics). Matched against the whole normalized input (both bare, "Artwork", and prefixed, "open Artwork"/"take me to Hero Forge") so it can't misfire inside an unrelated sentence. `FrontDoor.tsx` intercepts this intent before `resolveIntent` even runs and calls `navigate()` directly -- no entity data, no Producer conversation.
- **Production commands extended.** `CONTINUE`'s target-name extraction now also accepts "finish X" and "resume X" (PRD's own examples), reusing the exact same resolution as "continue X" -- not a new intent type.
- **Arrival narration -- already real, confirmed not rebuilt.** `TaskWorkspace.tsx`'s existing "Your Producer" strip renders `context.reason` from `resolveTaskContext(selectedEntity, ...)`, and `goToTask` calls `selectEntity(entityId)` before navigating -- so every auto-navigation above already lands on a workspace that narrates the *correct* entity's real next step, with zero new code. Confirmed by reading the current file state, not assumed.

## Declined (with reasons)

- **"Books" / "Characters" as department-navigation targets.** The PRD's own Department Navigation examples list these, but a bare "characters"/"books" query already has a real, deliberately-designed conversational treatment (v7.8.0 "Producer Conversation": real aggregate counts + segment chips, staying on the Front Door) that a prior release shipped specifically because a flat navigation answer to those same words felt wrong to this product's Producer voice. This PRD's own Information Intent examples ("Show unfinished books") independently agree these stay conversational. `DEPARTMENT_ALIASES` deliberately excludes bare "characters"/"books"/"stories".
- **"Voice" / "Voice Department".** No dedicated Voice Studio section exists in the real `StudioRegistry.ts` -- voice authoring lives inside Character Studio's own tabs. Mapping "Voice" to an existing section would send the creator to the wrong workspace; inventing a new one would fabricate a destination. Declined this release, consistent with this project's "never fabricate a target" rule.
- **Auto-navigating "Publish X".** `PUBLISH_READINESS` is deliberately excluded from the auto-navigate check even when it resolves to one item, because doing so would skip the real `getReleaseReadiness()` enrichment call (unchanged since v7.3.0) that answers the actual question asked -- "is this ready to publish" is a real answer this intent still owes the creator on the Front Door, not a workspace hop. There is also no single deterministic "Publishing Task" workspace to send it to; Book Studio hosts Prepare-to-Publish internally.
- **"Illustrate Chapter 4"-style compound commands.** Targeting a specific chapter/scene by number isn't a name-addressable lookup in the current architecture (Scenes aren't matched by `findEntitiesByNameAnyType`). Declined this release as a real gap for future Scene-name search work, not implemented as a guess.

## Real-data trace

Ran the exact-match-then-substring algorithm against every real Character `name` and Book `title` in this Canon:

```
Vector           -> [Character: Vector]
Derivative       -> [Character: Detective Derivative, Book: The Adventures of Detective Derivative]
Limit            -> [Character: Lady Limit]
Reliable Bridge  -> [Book: The Mystery of the Reliable Bridge]
Variable         -> [Character: Variable]
Captain Integral -> [Character: Captain Integral]
asdkfj123        -> [] (honest "nothing found", not a fabricated match)
```

This confirms the PRD's own flagship examples ("Vector" opens directly, ambiguous names get one clarification step) against real data, and additionally surfaces one real collision ("Derivative") the PRD didn't name but this Canon actually has.

## Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean, no errors. `TaskWorkspace.tsx`'s arrival-narration path traced by reading current file state (`context.reason` from `resolveTaskContext`, fed by `selectedEntity`, which `goToTask` sets before navigating) -- confirmed already correct, not modified. Department alias map cross-checked against `StudioRegistry.ts`'s real `id` list -- every value used is a real, already-registered `StudioSection`.

## Files changed

- `apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts` (`OPEN_DEPARTMENT` intent, `DEPARTMENT_ALIASES` + `detectDepartment`, bare-name `ENTITY_LOOKUP` fallback, `findEntitiesByNameAnyType`, `finish`/`resume` continue-target patterns, multi-match `ENTITY_LOOKUP` resolution)
- `apps/studio/frontend/src/intelligence/FrontDoor/producerConversation.ts` (disambiguation card wired to multi-match `ENTITY_LOOKUP`, not just domain-qualified LIST)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (`runIntent` intercepts `OPEN_DEPARTMENT` for direct navigation; auto-navigates `ENTITY_LOOKUP`/`CONTINUE` single matches via `goToTask`)
- `docs/architecture/INTENT_BASED_NAVIGATION.md` (new, this file)

## v7.11.1 -- "Selection Continuity" (patch)

A real bug report surfaced the day this shipped: a creator searched "Delta" at the Front Door, correctly auto-navigated to `/task/stories` with the header reading "Write Delta's next story" (v7.11.0 working exactly as designed) -- but the Story Mission Control content rendered immediately below still showed "FEATURED HERO: Vector," an unrelated Character. Root cause: `StoryMissionControl.tsx` computed its Featured Hero banner purely from `resolveFeaturedHeroOfTheDay()` (a day-rotated algorithmic pick meant for organic browsing) and had no awareness of `useStudio().selectedEntity` -- the same global selection `goToTask()` sets and `TaskWorkspace`'s header already reads from. Two different heroes could legitimately appear on the same screen.

Fix: `StoryMissionControl` now also reads `selectedEntity` from `useStudio()`. A new `requestedHero` (the selected Character directly, or the first credited Character of a selected Book) wins outright over the algorithmic pick for the Featured Hero banner, and pre-fills `selectedHeroId` so the hero grid, ribbon, and "Build with AI" default all agree with it too -- not the banner alone. The banner's kicker relabels to "Continuing With" (vs. "Featured Hero") when showing a real requested hero, so it doesn't misrepresent an intentional selection as a random daily pick. When there's no real selection (organic browsing, department nav, etc.), behavior is unchanged -- `resolveFeaturedHeroOfTheDay()` still runs exactly as before.

This is the same "visual context and conversation must always agree" principle v7.11.0 shipped, applied one level deeper than that release reached (the TaskWorkspace header, but not everything a workspace itself renders below it).

Verified: `npx tsc -b --force` in `apps/studio/frontend` clean, no errors. No behavior change confirmed for the organic-browsing path (no `selectedEntity`, or a non-Character/non-Book selection) -- `requestedHero` resolves to `null` and `featuredHeroEntity` falls through to the original `resolveFeaturedHeroOfTheDay()` result unchanged.

Files changed: `apps/studio/frontend/src/studios/StoryStudio/components/StoryMissionControl/StoryMissionControl.tsx`.

## v7.12.0 -- "Gallery Navigation"

Direct product feedback on v7.8.0's own "Producer Conversation": typing "Show me all characters" got real aggregate statistics ("19 characters. 6 are production-ready. 13 are still in development. 9 have no portrait yet.") -- technically honest, but not what the phrase means. "Show me all characters" is a request to open a Character Gallery, the same way a bare "Vector" opens Vector, not a request for a report. The generalized rule: a singular entity name opens that entity; a plural/collection phrase opens the corresponding gallery; an action opens the task; a question gets a conversational answer. This release implements the plural half of that rule for the two domains this Canon has a real gallery for.

### What shipped

- **`isBareCollectionQuery()`** (`intentResolver.ts`, new): true for a real `LIST` intent with no name search and no filter phrase at all -- "characters", "show me all books", "list every character". Verified against the real compiled resolver (see Real-data trace below): "unfinished characters", "characters missing artwork", "Limit character", and every other narrower phrasing all correctly evaluate to `false` and keep the exact v7.8.0 conversational treatment, unchanged.
- **Character Gallery.** A bare Character collection query now calls a new one-shot `requestGalleryEntry()` (`StudioContext.tsx`) and navigates straight to `/characters`, before `resolveIntent`/`producerConversation.ts` ever run -- no intermediate stats paragraph. `CharacterStudio.tsx` consumes that signal on mount and switches `libraryView` to `"studio"`, landing directly on the real "Hall of Heroes" Library grid (v1.27.0's already-shipped artwork-first card grid with search, role filter, readiness filter, and published filter) instead of the default Universe starfield. That grid's own header already reads `"{total} Heroes -- {ready} Ready -- {inProgress} In Progress -- {draft} Draft"` -- a live, always-correct restatement of the exact numbers the old conversational paragraph used to compute separately, so "the Producer still introduces it" (the PRD's own ask) without a second, potentially-drifting narration surface.
- **Book Gallery.** A bare Book collection query navigates to `/books` (Book Studio). Book Studio doesn't have a Character-Library-style filterable grid (see Declined below), so this is the real destination it already has: every book's own bookshelf strip at the top of the page, now labeled with a real one-line count ("3 Books in your library.") above it -- the same honest, always-agreeing pattern as the Character Library header, sized to this Canon's real book count (always small, per `producerConversation.ts`'s own long-standing comment on `composeBookCollection`).
- **`producerConversation.ts` cleanup.** The bare, unfiltered, unnamed branch of `composeProducerConversation`'s `LIST` handling (which used to call `composeCharacterCollection`/`composeBookCollection` directly) is now unreachable from a fresh query -- `FrontDoor.tsx` intercepts that shape before this function is ever invoked -- so it's replaced with an explicit `return null` and a comment explaining why, rather than left as silently dead code. `composeCharacterCollection`/`composeBookCollection` themselves are unchanged and still real: `composeNoNameMatch`'s fallback (a name search that matched nothing) still legitimately calls them.

### Declined (with reasons)

- **Artwork Gallery / Animation Gallery.** `intentResolver.ts`'s `DiscoveryDomain` type is only ever `"CHARACTER" | "BOOK"` -- there is no `LIST` intent, no filter vocabulary, and no aggregate resolver for Artwork or Animation collections at all. More importantly, neither Studio is architected as a flat browsable entity collection today: Art Department (`artwork` section) is a Character-scoped generation workspace (queue/preview/production centered on one Character's takes at a time), and Animation Studio is a Scene/Reel-direction workspace, not a list of "Animation" entities with their own gallery cards. Building a real Artwork/Animation Gallery would mean designing that browsable-collection surface from scratch -- genuine, larger, undone work, not a routing tweak this release can honestly claim. `isBareCollectionQuery`'s own docstring documents this explicitly so a future release doesn't have to re-discover it.
- **A true filterable Book Gallery grid matching Character Library.** The user's own mockup shows status filter chips (Ready/In Progress/Missing Portrait/...) for both domains symmetrically. Character Studio already had that grid built (v1.27.0); Book Studio has never had an equivalent -- it's built around one selected book's full immersive dashboard with a bookshelf tab strip to switch between books, not a card grid. Given this Canon's real book count is always small (a handful, per existing code comments), navigating to the real bookshelf-plus-hero view is an honest, real destination for this release; a dedicated filterable grid for Books is real, larger, future work, not fabricated here.
- **Carrying a filter phrase into the destination gallery's own filter state** (e.g. "characters missing artwork" pre-filtering Character Library's readiness chips). Character Library's Studio View already has readiness/published filters that closely mirror this resolver's own filter vocabulary, so this is a real, plausible future enhancement -- but wiring intent filters through to a specific Studio's local filter state this release would be new state-plumbing risk beyond this PRD's core ask ("bare collection query opens a gallery"). Filtered queries keep the unchanged v7.8.0 Front Door conversational treatment this release.

### Real-data trace

Ran the real compiled `intentResolver.ts` (via `tsc` to a scratch CommonJS build, then `node -e`) against the exact phrasings this release's acceptance criteria care about:

```
"characters"                    -> LIST/CHARACTER, no filters, no name -> bareCollection: true
"Characters"                    -> LIST/CHARACTER, no filters, no name -> bareCollection: true
"show me all characters"        -> LIST/CHARACTER, no filters, no name -> bareCollection: true
"list every character"          -> LIST/CHARACTER, no filters, no name -> bareCollection: true
"books"                         -> LIST/BOOK,      no filters, no name -> bareCollection: true
"show me all books"             -> LIST/BOOK,      no filters, no name -> bareCollection: true
"unfinished characters"         -> LIST/CHARACTER, filters={unfinished}      -> bareCollection: false
"characters missing artwork"    -> LIST/CHARACTER, filters={missingArtwork}  -> bareCollection: false
"characters missing voice"      -> LIST/CHARACTER, filters={missingVoice}    -> bareCollection: false
"published books"               -> LIST/BOOK,      filters={published}      -> bareCollection: false
"Limit character"               -> LIST/CHARACTER, nameQuery="limit"        -> bareCollection: false
"Vector"                        -> ENTITY_LOOKUP (unaffected)
"open Artwork"                  -> OPEN_DEPARTMENT (unaffected)
```

Confirms the exact shape distinction this release depends on: only a truly bare, unfiltered, unnamed collection phrase becomes navigation; everything narrower keeps its existing v7.8.0 conversational behavior, and every other intent type (entity lookup, department navigation) is untouched.

### Verification

`npx tsc -b --force` in `apps/studio/frontend`: clean, no errors. `isBareCollectionQuery` real-data trace above run against the actual compiled resolver, not a re-implementation. `CharacterStudio.tsx`'s `galleryEntryRequested` consumption traced by reading current file state (sets `libraryView` to `"studio"` and calls `consumeGalleryEntry()` in one effect, so the signal never re-fires on a later unrelated re-render). `BookStudio.tsx`'s new count caption reads `books.length`, the same array the existing bookshelf strip already maps over -- no new data source.

### Files changed

- `apps/studio/frontend/src/intelligence/FrontDoor/intentResolver.ts` (`isBareCollectionQuery`, new)
- `apps/studio/frontend/src/intelligence/FrontDoor/FrontDoor.tsx` (`runIntent` intercepts bare collection queries for direct gallery navigation)
- `apps/studio/frontend/src/intelligence/FrontDoor/producerConversation.ts` (dead bare-collection branch replaced with explicit `return null` + explanation)
- `apps/studio/frontend/src/state/StudioContext.tsx` (`galleryEntryRequested`/`requestGalleryEntry`/`consumeGalleryEntry`, new one-shot cross-route signal)
- `apps/studio/frontend/src/studios/CharacterStudio/CharacterStudio.tsx` (consumes the gallery-entry signal to open Studio View's Library grid on arrival)
- `apps/studio/frontend/src/studios/BookStudio/BookStudio.tsx` + `BookStudio.css` (real book-count caption above the bookshelf strip)
