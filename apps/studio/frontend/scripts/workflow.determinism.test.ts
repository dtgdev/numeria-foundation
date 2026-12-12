/** v4.29.0 -- deterministic regression tests for the Creative
 * Workflow Engine. Bundled with rolldown (the repo's own bundler)
 * and executed under plain node -- these run the REAL resolver code,
 * not a mirror. Identical Canon state must always produce identical
 * recommendations. Run: `scripts/run-workflow-tests.sh` (copies the
 * pure modules to a temp dir, rewrites specifiers to explicit .ts
 * paths, runs `node --experimental-strip-types`). */
import type { CanonEntity } from "../src/api";
import { resolveBookWorkflow } from "../src/workflow/bookWorkflow";
import { resolveHeroWorkflow } from "../src/workflow/heroWorkflow";
import { resolveArtworkStudioWorkflow } from "../src/workflow/artworkWorkflow";
import { resolveReelWorkflow } from "../src/workflow/reelWorkflow";
import { resolveDraftInventory } from "../src/workflow/draftInventory";
import {
  resolveBookGeography,
  resolveHeroHome,
  resolveLocationChronicle,
  resolveLocationProfile,
} from "../src/studios/WorldStudio/locationAtlas";
import {
  resolveSceneContext,
  resolveSceneFindings,
} from "../src/studios/StoryStudio/sceneContext";
import { resolveConceptCodex } from "../src/studios/UniverseExplorer/conceptCodex";
import { resolveWritingTarget } from "../src/workflow/writingTarget";
import {
  bookCandidates,
  duplicateIdPaths,
  linkedScenes,
  productionsByBookId,
  productionsForBook,
  resolveFeaturedAdventureChoice,
  sceneArtworkState,
  similarTitleWarnings,
  POSSIBLE_DUPLICATE_WARNING,
  DUPLICATE_ID_WARNING,
} from "../src/workflow/canonSafeSelection";
import type { CanonRelationship } from "../src/api";

let failures = 0;
function check(name: string, condition: boolean, detail?: string) {
  if (condition) {
    console.log(`  ok  ${name}`);
  } else {
    failures += 1;
    console.error(`FAIL  ${name}${detail ? ` -- ${detail}` : ""}`);
  }
}

function entity(
  id: string,
  type: string,
  data: Record<string, unknown> = {},
  name = id,
): CanonEntity {
  return { id, type, name, path: `knowledge/${type}/${id}.yaml`, data };
}

// ---------------------------------------------------------- fixtures
const hero = entity("NUM-CHR-000900", "Character", {}, "Testa");
const heroVoiced = entity(
  "NUM-CHR-000900",
  "Character",
  { voice: { signature_line: "Always test." } },
  "Testa",
);
const portraitArtwork = entity("NUM-ARTWORK-000900", "Artwork", {
  character: { id: "NUM-CHR-000900" },
  portrait_slot: true,
});
const publishedTake = entity("NUM-ARTTAKE-000900", "ArtworkTake", {
  artwork: { id: "NUM-ARTWORK-000900" },
  published: true,
});
const sceneWithHero = entity("NUM-SCN-000900", "Scene", {
  book: { id: "NUM-BOOK-000900" },
  participants: ["NUM-CHR-000900"],
  draft: "Once upon a test.",
});

// ---------------------------------------------------------- hero ladder
{
  const rec = resolveHeroWorkflow(hero, [hero]);
  check("hero: no portrait -> hero.portrait", rec.actionId === "hero.portrait", rec.actionId);
  check("hero: portrait deep-links Artwork Studio", rec.deepLink?.section === "artwork");

  const rec2 = resolveHeroWorkflow(hero, [hero, portraitArtwork, publishedTake]);
  check("hero: portrait, no story -> hero.first-story", rec2.actionId === "hero.first-story", rec2.actionId);
  check("hero: first-story deep-links Stories with hero", rec2.deepLink?.section === "stories" && rec2.deepLink.entityId === hero.id);

  const rec3 = resolveHeroWorkflow(heroVoiced, [heroVoiced, portraitArtwork, publishedTake, sceneWithHero]);
  check("hero: complete -> hero.next-story (complete)", rec3.actionId === "hero.next-story" && rec3.complete === true, rec3.actionId);
  check("hero: voice milestone done", rec3.milestones.some((m) => m.label === "Voice authored" && m.done));

  const a = JSON.stringify(resolveHeroWorkflow(hero, [hero, portraitArtwork, publishedTake]));
  const b = JSON.stringify(resolveHeroWorkflow(hero, [hero, portraitArtwork, publishedTake]));
  check("hero: identical state -> identical recommendation", a === b);
}

// ---------------------------------------------------------- book ladder
{
  const book = entity("NUM-BOOK-000900", "Book", { title: "Test Book" });
  const sceneUnwritten = entity("NUM-SCN-000901", "Scene", {
    book: { id: "NUM-BOOK-000900" },
  }, "The Empty Chapter");
  const sceneWritten = entity("NUM-SCN-000902", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Words exist here.",
  });
  const sceneArt = entity("NUM-SCNART-000901", "SceneArtwork", {
    scene: { id: "NUM-SCN-000901" },
  });
  const sceneArtTake = entity("NUM-ARTTAKE-000901", "ArtworkTake", {
    artwork: { id: "NUM-SCNART-000901" },
    published: true,
  });
  // v5.4.1 -- every chapter needs its own SceneArtwork slot (a
  // chapter with NO slot at all is "needs illustration", not "done
  // illustrating" -- see bookExperience.ts's artworkStatus fix).
  // NUM-SCN-000902 is a separate chapter from NUM-SCN-000901, so it
  // needs its own slot + published take before the book can be
  // considered fully illustrated.
  const sceneArt2 = entity("NUM-SCNART-000902", "SceneArtwork", {
    scene: { id: "NUM-SCN-000902" },
  });
  const sceneArtTake2 = entity("NUM-ARTTAKE-000903", "ArtworkTake", {
    artwork: { id: "NUM-SCNART-000902" },
    published: true,
  });

  const w = resolveBookWorkflow(book, [book, sceneUnwritten, sceneWritten]);
  check("book: unwritten chapter -> book.write", w.actionId === "book.write", w.actionId);

  const writtenBoth = entity("NUM-SCN-000901", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Now written.",
  }, "The Empty Chapter");
  const i = resolveBookWorkflow(book, [book, writtenBoth, sceneWritten, sceneArt]);
  check("book: written, slot unpublished -> book.illustrate", i.actionId === "book.illustrate", i.actionId);
  check("book: illustrate preselects the SceneArtwork", i.deepLink?.entityId === "NUM-SCNART-000901");

  // v5.4.0 -- "Book Creation Flow": with story + art complete but no
  // learning model authored yet, the ladder now recommends
  // completing learning before read/compile ever become reachable.
  const r = resolveBookWorkflow(book, [book, writtenBoth, sceneWritten, sceneArt, sceneArtTake, sceneArt2, sceneArtTake2]);
  check("book: written+illustrated, no learning -> book.learning", r.actionId === "book.learning", r.actionId);

  const writtenBothLearned = entity("NUM-SCN-000901", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Now written.",
    learning: { mathematical_focus: "Comparing rates of change." },
  }, "The Empty Chapter");
  const sceneWrittenLearned = entity("NUM-SCN-000902", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Words exist here.",
    learning: { mathematical_focus: "Noticing a pattern." },
  });
  const p = resolveBookWorkflow(book, [book, writtenBothLearned, sceneWrittenLearned, sceneArt, sceneArtTake, sceneArt2, sceneArtTake2]);
  check("book: story+art+learning all done -> book.publish (complete)", p.actionId === "book.publish" && p.complete === true, p.actionId);

  // A book whose Scene entities no longer resolve to any chapter
  // (e.g. a stale page_ids stub with no live chapters) still falls
  // through to the old compile fallback -- real defensive behavior,
  // not a case any live book actually reaches once it has chapters.
  const pagedBook = entity("NUM-BOOK-000900", "Book", { title: "Test Book", page_ids: ["NUM-PAGE-1"] });
  const c = resolveBookWorkflow(pagedBook, [pagedBook]);
  check("book: page_ids with zero live chapters -> book.compile", c.actionId === "book.compile", c.actionId);

  const d1 = JSON.stringify(resolveBookWorkflow(book, [book, sceneUnwritten, sceneWritten]));
  const d2 = JSON.stringify(resolveBookWorkflow(book, [book, sceneUnwritten, sceneWritten]));
  check("book: identical state -> identical recommendation", d1 === d2);
}

// ---------------------------------------------------------- artwork ladder
{
  const art1 = entity("NUM-ARTWORK-000901", "Artwork", {});
  const art2 = entity("NUM-ARTWORK-000902", "Artwork", {});
  const take1 = entity("NUM-ARTTAKE-000902", "ArtworkTake", {
    artwork: { id: "NUM-ARTWORK-000901" },
    published: true,
  });

  const p = resolveArtworkStudioWorkflow([art2, art1, take1]);
  check("artwork: unpublished record -> artwork.publish", p.actionId === "artwork.publish", p.actionId);
  check("artwork: focuses lowest unpublished id", p.deepLink?.entityId === "NUM-ARTWORK-000902");

  const take2 = entity("NUM-ARTTAKE-000903", "ArtworkTake", {
    artwork: { id: "NUM-ARTWORK-000902" },
    published: true,
  });
  const done = resolveArtworkStudioWorkflow([art1, art2, take1, take2]);
  check("artwork: all published -> artwork.animate (complete)", done.actionId === "artwork.animate" && done.complete === true, done.actionId);
  check("artwork: animate deep-links Animation Studio", done.deepLink?.section === "animation");

  const s1 = JSON.stringify(resolveArtworkStudioWorkflow([art2, art1, take1]));
  const s2 = JSON.stringify(resolveArtworkStudioWorkflow([art1, art2, take1]));
  check("artwork: order-independent determinism", s1 === s2);
}

// ---------------------------------------------------------- reel ladder
{
  const reel = entity("NUM-REEL-000900", "Reel", { book: { id: "NUM-BOOK-000900" } }, "Test Reel");

  const noDirection = resolveReelWorkflow(reel, [reel]);
  check("reel: no AnimationDirection -> reel.animate", noDirection.actionId === "reel.animate", noDirection.actionId);
  check("reel: animate deep-links to this exact reel", noDirection.deepLink?.section === "animation" && noDirection.deepLink?.entityId === "NUM-REEL-000900");
  check("reel: incomplete state is not marked complete", noDirection.complete !== true);

  const direction = entity("NUM-ANIMDIR-000900", "AnimationDirection", { reel: { id: "NUM-REEL-000900" } });
  const otherReelDirection = entity("NUM-ANIMDIR-000901", "AnimationDirection", { reel: { id: "NUM-REEL-000999" } });
  const withDirection = resolveReelWorkflow(reel, [reel, direction, otherReelDirection]);
  check("reel: AnimationDirection exists -> complete", withDirection.complete === true, withDirection.actionId);
  check("reel: ignores AnimationDirections belonging to a different reel", withDirection.milestones[0]?.detail === "1 direction(s)", withDirection.milestones[0]?.detail);
  check("reel: complete state still deep-links (one-click, not a dead end)", withDirection.deepLink?.section === "animation" && withDirection.deepLink?.entityId === "NUM-REEL-000900");

  const s1 = JSON.stringify(resolveReelWorkflow(reel, [reel, direction, otherReelDirection]));
  const s2 = JSON.stringify(resolveReelWorkflow(reel, [otherReelDirection, direction, reel]));
  check("reel: order-independent determinism", s1 === s2);
}

// ------------------------------------------------- draft inventory
{
  const book = entity("NUM-BOOK-000900", "Book", {
    title: "Test Book",
    primary_characters: ["NUM-CHR-000900"],
  });
  const scene = entity("NUM-SCN-000903", "Scene", {
    book: { id: "NUM-BOOK-000900" },
  });
  const bareHero = entity("NUM-CHR-000900", "Character", {}, "Testa");
  const voiceLine = entity("NUM-VOICE-000900", "VoiceLine", {
    character: { id: "NUM-CHR-000900" },
  });
  const draftTake = entity("NUM-TAKE-000900", "VoiceTake", {
    voice_line: { id: "NUM-VOICE-000900" },
    approval_status: "draft",
  });
  const orphanTake = entity("NUM-TAKE-000901", "VoiceTake", {
    approval_status: "draft",
  });
  const artNoTake = entity("NUM-ARTWORK-000903", "Artwork", {
    character: { id: "NUM-CHR-000900" },
  });

  const all = [book, scene, bareHero, voiceLine, draftTake, orphanTake, artNoTake];
  const inv = resolveDraftInventory(all);

  check("inventory: unfinished book listed as book.write stage",
    inv.some((i) => i.kind === "book" && i.entity.id === book.id && !i.complete));
  check("inventory: incomplete hero listed",
    inv.some((i) => i.kind === "hero" && i.entity.id === bareHero.id));
  check("inventory: unpublished artwork listed",
    inv.some((i) => i.kind === "artwork" && i.entity.id === artNoTake.id));
  check("inventory: draft voice take resolves through its character",
    inv.some((i) => i.kind === "voice" && i.subtitle === "Testa"));
  check("inventory: unresolvable voice take skipped (no dead-end button)",
    !inv.some((i) => i.entity.id === orphanTake.id));
  check("inventory: kind order books -> heroes -> artwork -> voice",
    JSON.stringify(inv.map((i) => i.kind)) ===
      JSON.stringify(["book", "hero", "artwork", "voice"]));
  check("inventory: identical state -> identical inventory",
    JSON.stringify(resolveDraftInventory(all)) ===
      JSON.stringify(resolveDraftInventory(all)));

  // The gap that motivated this release: a fully published book must
  // still be discoverable (complete=true), never hidden. v5.4.0 --
  // "complete" now means story+art+learning are all done (the ladder
  // recommends Prepare to Publish), so this fixture needs a learning
  // model too, or it would (correctly) resolve to book.learning
  // instead. v5.4.1 -- it also needs a real SceneArtwork slot with a
  // published take: a chapter with no slot at all is "needs
  // illustration", not "done illustrating" (see bookExperience.ts's
  // artworkStatus fix), so a truly complete/discoverable book must
  // carry real illustration, not merely skip it.
  const doneScene = entity("NUM-SCN-000903", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Written.",
    learning: { mathematical_focus: "Noticing a pattern." },
  });
  const doneSceneArt = entity("NUM-SCNART-000903", "SceneArtwork", {
    scene: { id: "NUM-SCN-000903" },
  });
  const doneSceneArtTake = entity("NUM-ARTTAKE-000904", "ArtworkTake", {
    artwork: { id: "NUM-SCNART-000903" },
    published: true,
  });
  const inv2 = resolveDraftInventory([book, doneScene, bareHero, doneSceneArt, doneSceneArtTake]);
  check("inventory: complete book stays discoverable (complete=true)",
    inv2.some((i) => i.kind === "book" && i.complete === true));
}

// ------------------------------------------- v4.34.0 Living World
{
  const place = entity("NUM-LOC-000900", "Location", {
    guardian: "NUM-CHR-000900",
    primary_resident: ["NUM-CHR-000900", "NUM-CHR-000901"],
    subtitle: "Where tests are run",
    story_hook: "Every claim is checked here.",
    educational_meaning: "The home of verification.",
    primary_concepts: ["Verification"],
    landmark: { name: "The Proof Gate", meaning: "Nothing passes unproven." },
    atmosphere: { mood: ["Curiosity"], lighting: "Lamplight", sounds: ["Ticking"] },
    history: { founding: "Built to test.", legend: "Never wrong." },
    presence: { greeting: "Show your work." },
    related_locations: ["NUM-LOC-000901"],
    first_appearance: { book: 9 },
  }, "Testing Grounds");
  const neighbor = entity("NUM-LOC-000901", "Location", {}, "Next Door");
  const resident = entity("NUM-CHR-000901", "Character", {}, "Second");
  const testBook = entity(
    "NUM-BOOK-000900",
    "Book",
    { book_number: 9 },
    "Test Book",
  );
  const sceneAt = entity("NUM-SCN-000910", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    location: { id: "NUM-LOC-000900" },
  });
  const sceneElsewhere = entity("NUM-SCN-000911", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    location: { id: "NUM-LOC-000901" },
  });
  const world = [place, neighbor, resident, hero, testBook, sceneAt, sceneElsewhere];

  const profile = resolveLocationProfile(place);
  check("atlas: profile parses governed identity",
    profile?.landmarkName === "The Proof Gate" &&
      profile?.greeting === "Show your work." &&
      profile?.moods.length === 1);
  check("atlas: non-Location resolves to null profile",
    resolveLocationProfile(hero) === null);

  const chronicle = resolveLocationChronicle(place, world);
  check("atlas: chronicle derives residents guardian-first",
    chronicle.residents.length === 2 &&
      chronicle.residents[0].id === "NUM-CHR-000900");
  check("atlas: chronicle finds scenes + books set here",
    chronicle.scenesHere.length === 1 &&
      chronicle.booksHere.length === 1 &&
      chronicle.connected.length === 1);

  check("atlas: hero home resolves from residency",
    resolveHeroHome(hero, world)?.id === "NUM-LOC-000900");
  check("atlas: unhoused hero has no home",
    resolveHeroHome(resident, [neighbor]) === null);

  const geo = resolveBookGeography(testBook, world);
  check("atlas: book geography begins at first chapter's setting",
    geo.begins?.id === "NUM-LOC-000900" && geo.visited.length === 2);
  check("atlas: identical state -> identical geography",
    JSON.stringify(geo.visited.map((v) => v.id)) ===
      JSON.stringify(
        resolveBookGeography(testBook, world).visited.map((v) => v.id),
      ));
}

// -------------------------------------- v4.35.0 Scene Context
{
  const sceneBook = entity("NUM-BOOK-000950", "Book", { book_number: 9 });
  const participant = entity("NUM-CHR-000950", "Character", {}, "Testa");
  const setting = entity("NUM-LOC-000950", "Location", {}, "Test Grounds");
  const complete = entity("NUM-SCN-000950", "Scene", {
    book: { id: "NUM-BOOK-000950" },
    participants: ["NUM-CHR-000950"],
    location: { id: "NUM-LOC-000950" },
    atmosphere: { time_of_day: "Morning", weather: "Clear", mood: ["Curiosity"] },
    learning: {
      learning_objective: "Do the thing.",
      mathematical_focus: "Things",
      misconception: "Things are scary.",
    },
  });
  const bare = entity("NUM-SCN-000951", "Scene", {
    book: { id: "NUM-BOOK-000950" },
  });
  const world = [sceneBook, participant, setting, complete, bare];

  const context = resolveSceneContext(complete, world);
  check("scene: context resolves participants + location + siblings",
    context.characters.length === 1 &&
      context.location?.id === "NUM-LOC-000950" &&
      context.siblings.length === 2 &&
      context.siblings[0].id === "NUM-SCN-000950");
  check("scene: complete scene -> zero findings",
    resolveSceneFindings(complete).length === 0);
  const findings = resolveSceneFindings(bare);
  check("scene: bare scene -> all five field findings",
    findings.length === 5 &&
      findings.every((finding) => finding.authorable) &&
      findings.some((f) => f.field === "learning.learning_objective") &&
      findings.some((f) => f.field === "location"));
  check("scene: identical state -> identical findings",
    JSON.stringify(resolveSceneFindings(bare)) ===
      JSON.stringify(resolveSceneFindings(bare)));
}

// ------------------------------------------ v4.37.0 Concept Codex
{
  const concept = entity("NUM-CON-000960", "Concept", {
    title: "Testing Together",
    kid_friendly_definition: "Checking beats guessing.",
    common_misconceptions: ["Tests are optional."],
  }, "Verification");
  const codexBook = entity("NUM-BOOK-000960", "Book", {
    target_age: { min: 6, max: 9 },
  });
  const codexHero = entity("NUM-CHR-000960", "Character", {}, "Testa");
  const codexPlace = entity("NUM-LOC-000960", "Location", {}, "Proof Gate");
  const teaching = entity("NUM-SCN-000960", "Scene", {
    book: { id: "NUM-BOOK-000960" },
    participants: ["NUM-CHR-000960"],
    location: { id: "NUM-LOC-000960" },
    concepts: ["NUM-CON-000960"],
    learning: {
      misconception: "Passing once means passing forever.",
      discovery_moment: "Rerunning finds regressions.",
      vocabulary: [{ term: "assert", definition: "A checked claim." }],
    },
  });
  const other = entity("NUM-SCN-000961", "Scene", {
    book: { id: "NUM-BOOK-000960" },
    concepts: ["NUM-CON-000961"],
  });
  const world = [concept, codexBook, codexHero, codexPlace, teaching, other];

  const codex = resolveConceptCodex(concept, world);
  check("codex: assembles scenes/books/heroes/places from the graph",
    codex !== null &&
      codex.scenes.length === 1 &&
      codex.books.length === 1 &&
      codex.heroes[0]?.name === "Testa" &&
      codex.places[0]?.name === "Proof Gate");
  check("codex: merges concept + scene misconceptions, keeps vocab",
    codex !== null &&
      codex.misconceptions.length === 2 &&
      codex.vocabulary[0]?.term === "assert" &&
      codex.discoveries.length === 1 &&
      codex.gradeBands[0] === "Ages 6–9");
  check("codex: non-concept -> null",
    resolveConceptCodex(codexHero, world) === null);
  check("codex: identical state -> identical codex",
    JSON.stringify(resolveConceptCodex(concept, world)) ===
      JSON.stringify(resolveConceptCodex(concept, world)));
}

// -------------------------------- v4.38.0 Contextual Writing
{
  const wBook = entity("NUM-BOOK-000970", "Book", {});
  const ch = (n: number, draft?: string) =>
    entity(`NUM-SCN-00097${n}`, "Scene", {
      book: { id: "NUM-BOOK-000970" },
      ...(draft ? { draft } : {}),
    });

  // Existing Book + first Scene unwritten -> Chapter 1 editor.
  const fresh = [wBook, ch(1), ch(2), ch(3)];
  const t1 = resolveWritingTarget(wBook, fresh);
  check("writing: unwritten book -> Chapter 1, mode write",
    t1.mode === "write" && t1.chapterNumber === 1 &&
      t1.sceneId === "NUM-SCN-000971");

  // Chapter 1 written + Chapter 2 unwritten -> Chapter 2 editor.
  const partial = [wBook, ch(1, "Prose."), ch(2), ch(3)];
  const t2 = resolveWritingTarget(wBook, partial);
  check("writing: chapter 1 written -> Chapter 2 editor",
    t2.mode === "write" && t2.chapterNumber === 2);

  // Explicit deep link -> requested Scene, even if written.
  const t3 = resolveWritingTarget(wBook, partial, {
    requestedSceneId: "NUM-SCN-000971",
  });
  check("writing: explicit deep link wins",
    t3.sceneId === "NUM-SCN-000971" && t3.mode === "write");

  // Persisted destination resumes -- unless that chapter is done.
  const t4 = resolveWritingTarget(wBook, partial, {
    persistedSceneId: "NUM-SCN-000973",
  });
  check("writing: persisted unwritten destination resumes",
    t4.sceneId === "NUM-SCN-000973");
  const t4b = resolveWritingTarget(wBook, partial, {
    persistedSceneId: "NUM-SCN-000971",
  });
  check("writing: persisted-but-finished chapter advances instead",
    t4b.sceneId === "NUM-SCN-000972");

  // Every chapter written -> review the final chapter (forward,
  // never back to planning).
  const done = [wBook, ch(1, "A."), ch(2, "B."), ch(3, "C.")];
  const t5 = resolveWritingTarget(wBook, done);
  check("writing: complete book -> review final chapter",
    t5.mode === "review" && t5.chapterNumber === 3);

  // No Scenes -> structural-revision state, never Story Vision.
  const t6 = resolveWritingTarget(wBook, [wBook]);
  check("writing: no chapters -> revise-structure (never Story Vision)",
    t6.mode === "revise-structure" && t6.sceneId === null);

  // The invariant: continuation on an existing book is NEVER a
  // creation mode -- the resolver's mode vocabulary cannot express
  // "story vision" at all, and every branch lands write/review/
  // revise-structure.
  const modes = [t1, t2, t3, t4, t4b, t5, t6].map((t) => t.mode);
  check("writing: Continue Writing can never mean Story Vision",
    modes.every((mode) =>
      ["write", "review", "revise-structure"].includes(mode)));

  check("writing: identical state -> identical target",
    JSON.stringify(resolveWritingTarget(wBook, partial)) ===
      JSON.stringify(resolveWritingTarget(wBook, partial)));
}


// ============================================================
// Canon-Safe Story Workspace Entry (requirements rev 3, plan rev 4).
// Synthetic FIX- fixtures only -- no live Canon records.
{
  const fixBook = (id: string, title: string, status = "CANON", extra: Record<string, unknown> = {}) =>
    ({ ...entity(id, "Book", { title, status, ...extra }, title), path: `knowledge/books/${id}/entity.yaml` });
  const dupBook = (id: string, title: string, folder: string) =>
    ({ ...entity(id, "Book", { title, status: "CANON" }, title), path: `knowledge/books/${folder}/entity.yaml` });
  const rel = (
    id: string,
    type: string,
    source: string,
    target: string,
    data: Record<string, unknown> = {},
  ): CanonRelationship => ({ id, type, source, target, path: `knowledge/relationships/${id}/entity.yaml`, data });
  const ids = (list: { id: string }[]) => list.map((x) => x.id).join(",");

  // ---------------------------------------------------------- F1/F2
  const fixHero = entity("FIX-CHR-000001", "Character", {}, "Testa");
  const f1a = fixBook("FIX-BOOK-000011", "Shared Path", "CANON", { primary_characters: ["FIX-CHR-000001"] });
  const f1b = fixBook("FIX-BOOK-000012", "Shared Path", "CANON", { primary_characters: ["FIX-CHR-000001"] });
  const f1Scenes = [
    entity("FIX-SCN-000011", "Scene", { book: { id: "FIX-BOOK-000011" } }, "A1"),
    entity("FIX-SCN-000012", "Scene", { book: { id: "FIX-BOOK-000011" } }, "A2"),
    entity("FIX-SCN-000021", "Scene", { book: { id: "FIX-BOOK-000012" } }, "B1"),
  ];
  const f1Prod = entity("FIX-PROD-000011", "Production", { book: { id: "FIX-BOOK-000011" } });
  const f1Entities = [fixHero, f1a, f1b, ...f1Scenes, f1Prod];
  const f1Rels = [
    rel("FIX-REL-000012", "PART_OF_BOOK", "FIX-SCN-000012", "FIX-BOOK-000011", { relationship_properties: { chapter: 2, scene_number: 1 } }),
    rel("FIX-REL-000011", "PART_OF_BOOK", "FIX-SCN-000011", "FIX-BOOK-000011", { relationship_properties: { chapter: 1, scene_number: 1 } }),
    rel("FIX-REL-000021", "PART_OF_BOOK", "FIX-SCN-000021", "FIX-BOOK-000012", { relationship_properties: { chapter: 1, scene_number: 1 } }),
  ];

  const byTitle = bookCandidates("shared path", f1Entities);
  check("F1/AC2: shared title -> both books, separate, selectable",
    ids(byTitle.selectable) === "FIX-BOOK-000011,FIX-BOOK-000012" && byTitle.ambiguous.length === 0);
  check("F1/AC10: both carry the review warning, neither hidden",
    byTitle.selectable.every((c) => c.warnings.some((w) => w.startsWith(POSSIBLE_DUPLICATE_WARNING))));
  const byCharacter = bookCandidates("Testa", f1Entities);
  check("F2/AC3: character-name query still returns both books",
    ids(byCharacter.selectable) === "FIX-BOOK-000011,FIX-BOOK-000012");
  const reversed = bookCandidates("shared path", [...f1Entities].reverse());
  check("F1: input order never changes candidates or order",
    JSON.stringify(ids(reversed.selectable)) === JSON.stringify(ids(byTitle.selectable)));
  const warnings = similarTitleWarnings([f1a, f1b]);
  check("F1/AC10: similar-title warning lists both IDs and evidence",
    warnings.length === 1 && warnings[0].bookIds.join(",") === "FIX-BOOK-000011,FIX-BOOK-000012" &&
      warnings[0].evidence.includes("FIX-BOOK-000011"));

  // AC7: Production per book, never borrowed.
  check("F1/AC7: book with Production shows it",
    productionsForBook("FIX-BOOK-000011", f1Entities).productionIds.join(",") === "FIX-PROD-000011");
  const noProd = productionsForBook("FIX-BOOK-000012", f1Entities);
  check("F1/AC7: same-title book without one shows 'No Production' (not borrowed)",
    noProd.productionIds.length === 0 && noProd.label === "No Production linked to this book.");
  const twoProds = productionsByBookId([...f1Entities, entity("FIX-PROD-000012", "Production", { book: { id: "FIX-BOOK-000011" } })]);
  check("AC7: two Productions for one book are both kept (no last-one-wins)",
    (twoProds.get("FIX-BOOK-000011") ?? []).join(",") === "FIX-PROD-000011,FIX-PROD-000012");

  // D1: scenes from PART_OF_BOOK only, ordered by chapter/scene_number.
  const scenesA = linkedScenes("FIX-BOOK-000011", f1Entities, f1Rels, null);
  check("D1: linked scenes ordered by chapter, from PART_OF_BOOK",
    scenesA.state === "ok" && scenesA.scenes.map((s) => s.sceneId).join(",") === "FIX-SCN-000011,FIX-SCN-000012");
  check("AC13: no disagreement warnings for consistent fixture", scenesA.warnings.length === 0);

  // ------------------------------------------------------------- F3
  const f3Hero = entity("FIX-CHR-000003", "Character", {}, "Tieo");
  const f3Portrait = entity("FIX-ARTWORK-000003", "Artwork", { character: { id: "FIX-CHR-000003" }, portrait_slot: true });
  const f3Take = entity("FIX-ARTTAKE-000003", "ArtworkTake", { artwork: { id: "FIX-ARTWORK-000003" }, published: true });
  const f3BookA = fixBook("FIX-BOOK-000031", "Tie Alpha", "CANON", { primary_characters: ["FIX-CHR-000003"] });
  const f3BookB = fixBook("FIX-BOOK-000032", "Tie Beta", "CANON", { primary_characters: ["FIX-CHR-000003"] });
  const f3 = [f3Hero, f3Portrait, f3Take, f3BookA, f3BookB];
  const tieRec = resolveHeroWorkflow(f3Hero, f3);
  check("F3/AC4: tied books -> explicit choice, no chapter, no single book",
    tieRec.actionId === "hero.choose-book" &&
      (tieRec.choices ?? []).map((c) => c.id).join(",") === "FIX-BOOK-000031,FIX-BOOK-000032" &&
      !tieRec.title.includes("Chapter"));
  const tieRev = resolveHeroWorkflow(f3Hero, [...f3].reverse());
  check("F3/AC4: tie result independent of input order",
    JSON.stringify(tieRev) === JSON.stringify(tieRec));

  // ------------------------------------------------------------- F5
  const f5 = [
    entity("FIX-SCN-000051", "Scene", {}, "No slot"),
    entity("FIX-SCN-000052", "Scene", {}, "Empty slot"),
    entity("FIX-SCENEART-000052", "SceneArtwork", { scene: { id: "FIX-SCN-000052" } }),
    entity("FIX-SCN-000053", "Scene", {}, "Two slots"),
    entity("FIX-SCENEART-000531", "SceneArtwork", { scene: { id: "FIX-SCN-000053" } }),
    entity("FIX-SCENEART-000532", "SceneArtwork", { scene: { id: "FIX-SCN-000053" } }),
    entity("FIX-SCN-000054", "Scene", {}, "Published"),
    entity("FIX-SCENEART-000054", "SceneArtwork", { scene: { id: "FIX-SCN-000054" } }),
    entity("FIX-ARTTAKE-000054", "ArtworkTake", { artwork: { id: "FIX-SCENEART-000054" }, published: true }),
  ];
  const f5Before = JSON.stringify(f5);
  check("F5/AC6: no SceneArtwork -> 'No artwork slot'",
    sceneArtworkState("FIX-SCN-000051", f5).kind === "no-slot" &&
      sceneArtworkState("FIX-SCN-000051", f5).label === "No artwork slot");
  check("F5: slot with zero takes is not 'No artwork slot'",
    sceneArtworkState("FIX-SCN-000052", f5).kind === "slot-empty");
  check("F5: two slots -> integrity state, never last-wins",
    sceneArtworkState("FIX-SCN-000053", f5).kind === "integrity" &&
      sceneArtworkState("FIX-SCN-000053", f5).sceneArtworkId === null);
  check("F5: published take -> published or approved",
    sceneArtworkState("FIX-SCN-000054", f5).kind === "published");
  check("F5/AC6: nothing created as a side effect", JSON.stringify(f5) === f5Before);

  // ------------------------------------------------------- F6 / AC8
  const unreadableRel = {
    load_issues: [{ path: "knowledge/relationships/FIX-REL-000099/entity.yaml", category: "unreadable", message: "EDEADLK" }],
    duplicate_ids: [], id_path_mismatches: [], duplicate_relationships: [], multiple_productions: [],
  };
  check("F6/AC8: unreadable relationship file -> Unavailable, not Empty",
    linkedScenes("FIX-BOOK-000012", f1Entities, [], unreadableRel).state === "unavailable");
  check("AC8: relationships failed to load -> Unavailable",
    linkedScenes("FIX-BOOK-000011", f1Entities, null, null).state === "unavailable");
  check("AC8 control: nothing unreadable + no edges -> Empty",
    linkedScenes("FIX-BOOK-000012", f1Entities, [], null).state === "empty");
  const unreadableArt = { ...unreadableRel, load_issues: [{ path: "knowledge/scene-artwork/FIX-SCENEART-000099/entity.yaml", category: "unreadable", message: "EDEADLK" }] };
  check("F6/AC8: unreadable artwork file -> artwork 'unavailable', not 'No artwork slot'",
    sceneArtworkState("FIX-SCN-000051", f5, unreadableArt).kind === "unavailable");

  // ------------------------------------------------------- F7 / F8
  const f7 = linkedScenes("FIX-BOOK-000011", f1Entities, [...f1Rels, rel("FIX-REL-000013", "PART_OF_BOOK", "FIX-SCN-000999", "FIX-BOOK-000011", { relationship_properties: { chapter: 3 } })], null);
  check("F7/AC13: PART_OF_BOOK to a missing scene -> Broken, not dropped",
    f7.scenes.some((s) => s.sceneId === "FIX-SCN-000999" && s.state === "broken-missing"));
  const f8Entities = [...f1Entities, entity("FIX-SCN-000081", "Scene", { book: { id: "FIX-BOOK-000012" } }, "Mislinked")];
  const f8 = linkedScenes("FIX-BOOK-000011", f8Entities, [...f1Rels, rel("FIX-REL-000081", "PART_OF_BOOK", "FIX-SCN-000081", "FIX-BOOK-000011", { relationship_properties: { chapter: 4 } })], null);
  check("F8/D1: data.book disagreement -> warning, PART_OF_BOOK still wins",
    f8.scenes.some((s) => s.sceneId === "FIX-SCN-000081") &&
      f8.warnings.some((w) => w.sceneId === "FIX-SCN-000081"));
  check("F8: nothing rewritten", f8Entities.find((e) => e.id === "FIX-SCN-000081")?.data.book !== undefined &&
    (f8Entities.find((e) => e.id === "FIX-SCN-000081")!.data.book as { id: string }).id === "FIX-BOOK-000012");

  // ------------------------------------------------------------- F9
  const b901 = fixBook("FIX-BOOK-000901", "Unrelated Tale");
  const b902 = fixBook("FIX-BOOK-000902", "Star Path");
  const b903 = fixBook("FIX-BOOK-000903", "Star Path");
  const b905 = fixBook("FIX-BOOK-000905", "Draft Idea", "DRAFT");
  const b904a = dupBook("FIX-BOOK-000904", "Twin Record", "FIX-BOOK-000904-a");
  const b904b = dupBook("FIX-BOOK-000904", "Twin Record", "FIX-BOOK-000904-b");

  const f9a = resolveFeaturedAdventureChoice([b901, b902, b903, b905]);
  check("F9a: several unique CANON books -> choose, exactly 901/902/903",
    f9a.kind === "choose" &&
      f9a.candidates.map((c) => c.id).sort().join(",") === "FIX-BOOK-000901,FIX-BOOK-000902,FIX-BOOK-000903" &&
      f9a.ambiguous.length === 0);
  check("F9a: non-CANON 905 excluded",
    f9a.kind === "choose" && !f9a.candidates.some((c) => c.id === "FIX-BOOK-000905"));
  check("F9a: same-title books both warned, 901 not",
    f9a.kind === "choose" &&
      f9a.candidates.filter((c) => c.warnings.length > 0).map((c) => c.id).join(",") === "FIX-BOOK-000902,FIX-BOOK-000903");
  check("F9a: never featured by highest (903) or lowest (901) ID",
    f9a.kind !== "featured");

  const f9b = resolveFeaturedAdventureChoice([b901, b905]);
  check("F9b: exactly one qualifies -> featured 901, no warning",
    f9b.kind === "featured" && f9b.book.id === "FIX-BOOK-000901" && f9b.warnings.length === 0);

  const f9c = resolveFeaturedAdventureChoice([b901, b904a, b904b]);
  check("F9c: duplicate ID beside a unique book -> choose with 901 only",
    f9c.kind === "choose" && ids(f9c.candidates) === "FIX-BOOK-000901");
  check("F9c: 904 is an ambiguous integrity row with both paths, never a candidate",
    f9c.kind === "choose" && f9c.ambiguous.length === 1 && f9c.ambiguous[0].id === "FIX-BOOK-000904" &&
      f9c.ambiguous[0].paths.length === 2 && f9c.ambiguous[0].warning === DUPLICATE_ID_WARNING);
  check("F9c: never featured 901 silently", f9c.kind !== "featured");

  const f9d = resolveFeaturedAdventureChoice([b904a, b904b, b905]);
  check("F9d: only a duplicate ID qualifies -> integrity, nothing selectable",
    f9d.kind === "integrity" && f9d.ambiguous.length === 1 && f9d.ambiguous[0].paths.length === 2);

  const f9eA = JSON.stringify(resolveFeaturedAdventureChoice([b901, b902, b903, b905]));
  const f9eB = JSON.stringify(resolveFeaturedAdventureChoice([b905, b903, b902, b901]));
  check("F9e: stable, input-order independent", f9eA === f9eB);
  check("F9e: display order is title then ID",
    f9a.kind === "choose" && f9a.candidates.map((c) => c.title).join("|") === "Star Path|Star Path|Unrelated Tale");

  const f9fInput = [b901, b902, b903, b905];
  const f9fBefore = JSON.stringify(f9fInput);
  const chosen = f9a.kind === "choose" ? f9a.candidates.find((c) => c.id === "FIX-BOOK-000902") : undefined;
  check("F9f: explicit choice yields exactly FIX-BOOK-000902", chosen?.id === "FIX-BOOK-000902");
  check("F9f: resolver still asks afterwards (nothing saved as featured)",
    resolveFeaturedAdventureChoice(f9fInput).kind === "choose" && JSON.stringify(f9fInput) === f9fBefore);

  check("F9g: nothing qualifies -> none", resolveFeaturedAdventureChoice([b905]).kind === "none");

  // Lists (bookshelf, Dashboard, galaxy grid) render a duplicate ID once,
  // as an integrity tile, from duplicateIdPaths.
  const dupMap = duplicateIdPaths([b901, b902, b904a, b904b], "Book");
  check("AC9: duplicateIdPaths lists only the duplicated ID, with both paths",
    [...dupMap.keys()].join(",") === "FIX-BOOK-000904" && (dupMap.get("FIX-BOOK-000904") ?? []).length === 2);

  // Duplicate IDs in book search are integrity rows, never selectable.
  const dupSearch = bookCandidates("twin", [b904a, b904b]);
  check("AC9: duplicate-ID book in search -> ambiguous row only",
    dupSearch.selectable.length === 0 && dupSearch.ambiguous.length === 1 && dupSearch.ambiguous[0].paths.length === 2);
}

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log("\nAll workflow determinism tests passed.");
