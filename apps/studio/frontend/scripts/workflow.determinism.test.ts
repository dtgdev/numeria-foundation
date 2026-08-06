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

  const w = resolveBookWorkflow(book, [book, sceneUnwritten, sceneWritten]);
  check("book: unwritten chapter -> book.write", w.actionId === "book.write", w.actionId);

  const writtenBoth = entity("NUM-SCN-000901", "Scene", {
    book: { id: "NUM-BOOK-000900" },
    draft: "Now written.",
  }, "The Empty Chapter");
  const i = resolveBookWorkflow(book, [book, writtenBoth, sceneWritten, sceneArt]);
  check("book: written, slot unpublished -> book.illustrate", i.actionId === "book.illustrate", i.actionId);
  check("book: illustrate preselects the SceneArtwork", i.deepLink?.entityId === "NUM-SCNART-000901");

  const r = resolveBookWorkflow(book, [book, writtenBoth, sceneWritten, sceneArt, sceneArtTake]);
  check("book: all written, no pages -> book.read (complete)", r.actionId === "book.read" && r.complete === true, r.actionId);

  const pagedBook = entity("NUM-BOOK-000900", "Book", { title: "Test Book", page_ids: ["NUM-PAGE-1"] });
  const c = resolveBookWorkflow(pagedBook, [pagedBook, writtenBoth, sceneWritten, sceneArt, sceneArtTake]);
  check("book: page-composed -> book.compile", c.actionId === "book.compile", c.actionId);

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

if (failures > 0) {
  console.error(`\n${failures} failure(s)`);
  process.exit(1);
}
console.log("\nAll workflow determinism tests passed.");
