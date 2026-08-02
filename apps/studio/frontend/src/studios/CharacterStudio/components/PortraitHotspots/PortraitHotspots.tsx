import { useState } from "react";

import type { HeroMathematicalSignature } from "../../characterProfile";

import "./PortraitHotspots.css";

interface PortraitHotspotsProps {
  characterName: string;
  /** `null` while the caller's own DNA fetch is loading or when no
   * `CharacterDna` resolves for this Character yet -- see
   * `readHeroMathematicalSignature()` in characterProfile.ts. This
   * component renders nothing in that case, the same "no fabricated
   * placeholder" rule every other DNA-dependent surface in this
   * release follows. */
  signature: HeroMathematicalSignature | null;
}

type HotspotKey = "artifact" | "outfit" | "symbol" | "title" | "background";

interface Hotspot {
  key: HotspotKey;
  icon: string;
  label: string;
  value: string;
}

/** v3.7.1 -- "Hero Signature Portrait Experience" (Task 6, "Portrait
 * Story Hotspots"). Transforms the portrait into a small explorable
 * scene: a ring of hotspot markers around the frame, each opening a
 * Canon card with one real DNA field's text. The PRD's own example
 * hotspots (📖 Artifact, 🎒 Outfit, ⭐ Symbol, 👑 Title, 🌌
 * Background) map directly onto `HeroMathematicalSignature`'s fields
 * -- `mathematicalArtifact`, `signatureOutfit`, `mathematicalSymbol`/
 * `symbols`, `heroTitle`, and `galaxy`/`constellation` respectively --
 * so every hotspot here is real, resolved Character DNA, never
 * invented lore text. A hotspot only appears once its backing field
 * is actually non-empty; this Foundation has no per-image annotation
 * data (no pixel coordinates for "where the cape is in this specific
 * generated image"), so hotspots are laid out on a fixed, curated
 * ring around the frame rather than pinned to exact image regions --
 * a deliberate, honest simplification documented in this release's
 * "Declined, with reasons" section. */
export default function PortraitHotspots({ characterName, signature }: PortraitHotspotsProps) {
  const [openKey, setOpenKey] = useState<HotspotKey | null>(null);

  if (!signature) {
    return null;
  }

  const symbolValue =
    signature.mathematicalSymbol ||
    (signature.symbols.length > 0 ? signature.symbols.join(", ") : "");

  // v3.8.1 -- "Living Hero Browser Validation & Polish". `tsc -b
  // --force` (a stricter, fuller check than the `--noEmit -p .`
  // shorthand this session had been running -- it turns out that
  // shorthand pointed at the root tsconfig.json's empty `files: []`
  // project and silently checked nothing all along) surfaced a real,
  // latent type bug here: `const hotspots: Hotspot[] = [...].filter
  // (...)` only contextually types the *result* of `.filter()`, not
  // the array literal that precedes it, so each `key: "artifact"`
  // etc. widened to plain `string` instead of `HotspotKey` and never
  // matched `Hotspot`. Splitting the literal and the filter into two
  // statements gives the array literal its own direct contextual
  // type, which is all this needed.
  const allHotspots: Hotspot[] = [
    {
      key: "artifact",
      icon: "\u{1F4D6}",
      label: "Mathematical Artifact",
      value: signature.mathematicalArtifact,
    },
    {
      key: "outfit",
      icon: "\u{1F392}",
      label: "Outfit",
      value: signature.signatureOutfit,
    },
    {
      key: "symbol",
      icon: "⭐",
      label: "Symbol",
      value: symbolValue,
    },
    {
      key: "title",
      icon: "\u{1F451}",
      label: "Hero Title",
      value: signature.heroTitle,
    },
    {
      key: "background",
      icon: "\u{1F30C}",
      label: "Background",
      value: [signature.galaxy, signature.constellation].filter(Boolean).join(" -- "),
    },
  ];
  const hotspots = allHotspots.filter((hotspot) => hotspot.value);

  if (hotspots.length === 0) {
    return null;
  }

  const openHotspot = hotspots.find((hotspot) => hotspot.key === openKey) ?? null;

  return (
    <div className="hero-forge-hotspot-ring" aria-label={`${characterName} portrait story hotspots`}>
      {hotspots.map((hotspot, index) => {
        const angle = -90 + (360 / hotspots.length) * index;

        return (
          <button
            key={hotspot.key}
            type="button"
            className={`hero-forge-hotspot ${
              openKey === hotspot.key ? "hero-forge-hotspot-active" : ""
            }`}
            style={{ transform: `rotate(${angle}deg) translateY(-116px) rotate(${-angle}deg)` }}
            onClick={() => setOpenKey((current) => (current === hotspot.key ? null : hotspot.key))}
            aria-label={hotspot.label}
            title={hotspot.label}
          >
            <span aria-hidden="true">{hotspot.icon}</span>
          </button>
        );
      })}

      {openHotspot && (
        <div className="hero-forge-hotspot-card" role="dialog" aria-label={openHotspot.label}>
          <p className="hero-forge-hotspot-card-label">
            <span aria-hidden="true">{openHotspot.icon}</span> {openHotspot.label}
          </p>
          <p className="hero-forge-hotspot-card-value">{openHotspot.value}</p>
          <button
            type="button"
            className="hero-forge-hotspot-card-close"
            onClick={() => setOpenKey(null)}
          >
            Close
          </button>
        </div>
      )}
    </div>
  );
}
