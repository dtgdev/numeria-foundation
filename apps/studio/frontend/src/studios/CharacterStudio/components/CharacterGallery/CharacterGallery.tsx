import { useMemo, useState } from "react";

import type { CharacterArtworkSummary } from "../../characterProfile";
import { ARTWORK_CATEGORY_LABELS, labelForArtworkCategory } from "../../characterProfile";

import "./CharacterGallery.css";

interface CharacterGalleryProps {
  characterName: string;
  artworks: CharacterArtworkSummary[];
  onClose: () => void;
}

/** v3.7.1 -- "Hero Signature Portrait Experience" (Task 9, "Character
 * Gallery"). "The complete visual archive for each hero" -- built
 * entirely from this Character's real `getCharacterArtworks()` list,
 * grouped by the same governed `ArtworkCategory` vocabulary
 * `ArtworkGenerationPanel.tsx` already uses (`signature_portrait`,
 * `turnaround`, `expression`, `pose`, `palette`, `costume`, `prop`).
 * Every category the spec names by example maps onto a real one here
 * -- Full-Body Turnaround, Expression Sheet, Artifact Close-Up
 * (`prop`), Animation Poses (`pose`), Costume Details -- except
 * "Book cover appearances", "Story illustrations", and "Behind-the-
 * scenes concept art", which have no governed Artwork category or
 * character-owned relationship in this Foundation and are declined
 * for this pass rather than fabricated as empty sections (see this
 * release's docs). Records with no `imagePath` yet (draft/in-
 * progress takes) still appear, as a named placeholder tile -- an
 * honest reflection of production status, not hidden. */
export default function CharacterGallery({ characterName, artworks, onClose }: CharacterGalleryProps) {
  const grouped = useMemo(() => {
    const byCategory = new Map<string, CharacterArtworkSummary[]>();

    for (const artwork of artworks) {
      const list = byCategory.get(artwork.category) ?? [];
      list.push(artwork);
      byCategory.set(artwork.category, list);
    }

    const orderedCategories = [
      "signature_portrait",
      "turnaround",
      "expression",
      "costume",
      "prop",
      "pose",
      "palette",
    ];

    const knownFirst = orderedCategories.filter((category) => byCategory.has(category));
    const rest = Array.from(byCategory.keys())
      .filter((category) => !orderedCategories.includes(category))
      .sort();

    return [...knownFirst, ...rest].map((category) => ({
      category,
      label: ARTWORK_CATEGORY_LABELS[category] ?? labelForArtworkCategory(category),
      items: byCategory.get(category) ?? [],
    }));
  }, [artworks]);

  const [activeImage, setActiveImage] = useState<string | null>(null);

  return (
    <div className="hero-gallery-overlay" role="dialog" aria-label={`${characterName} visual archive`}>
      <div className="hero-gallery-backdrop" onClick={onClose} />

      <div className="hero-gallery-panel">
        <div className="hero-gallery-header">
          <div>
            <p className="hero-gallery-eyebrow">Character Gallery</p>
            <h3>{characterName}'s Visual Archive</h3>
          </div>

          <button type="button" className="hero-gallery-close" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="hero-gallery-sections">
          {grouped.map((section) => (
            <section key={section.category} className="hero-gallery-section">
              <p className="hero-gallery-section-label">{section.label}</p>

              <div className="hero-gallery-strip">
                {section.items.map((item) => (
                  <button
                    key={item.entity.id}
                    type="button"
                    className="hero-gallery-tile"
                    onClick={() => item.imagePath && setActiveImage(item.imagePath)}
                    disabled={!item.imagePath}
                  >
                    {item.imagePath ? (
                      <img src={item.imagePath} alt={`${characterName} ${section.label}`} />
                    ) : (
                      <span className="hero-gallery-tile-pending">
                        {item.approvalStatus === "approved" ? "Approved -- art pending" : "In production"}
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>

      {activeImage && (
        <div className="hero-gallery-lightbox" onClick={() => setActiveImage(null)}>
          <img src={activeImage} alt={`${characterName} full view`} />
        </div>
      )}
    </div>
  );
}
