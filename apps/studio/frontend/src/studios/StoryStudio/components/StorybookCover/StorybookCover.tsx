import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../../api";

import { Badge, Button, GeometricAvatar } from "../../../../components/ui";
import { getEntityAccent } from "../../../../theme/characterAccent";
import { resolveHeroNarrative } from "../../../../theme/heroNarrative";

import type { StorybookCoverMeta } from "../../storyProfile";

import "./StorybookCover.css";

interface StorybookCoverProps {
  book: CanonEntity;
  summary: string;
  bookCharacters: CanonEntity[];
  meta: StorybookCoverMeta;
  /** `""` when no `CharacterDna` resolves for the featured hero yet
   * -- see `StoryStudio.tsx`'s own lightweight DNA fetch. Never a
   * fabricated glyph. */
  mathematicalSymbol: string;
  mathematicalDomain: string;
  onOpen: () => void;
}

/** v3.9.0 -- "Hero Storybook Entry" (Task 3, "Living Storybook
 * Cover"). The Story Studio's first screen for a selected Book, once
 * per session (see `storybookSession.ts`): an illustrated cover
 * rather than the working dashboard underneath it -- title, subtitle,
 * featured heroes, mathematical symbol, age group, reading time, and
 * learning theme, all real Canon fields (see `readStorybookCoverMeta()`
 * for exactly which ones and why). Elevates the existing Story
 * Library's own book/hero data rather than replacing it: everything
 * shown here already exists on the selected Book entity, this is a
 * different -- more cinematic -- presentation of it. Opening it
 * (Task 4's Hero Narration greeting plays right here) reveals the
 * real Story Forge dashboard `StoryStudio.tsx` already renders. */
export default function StorybookCover({
  book,
  summary,
  bookCharacters,
  meta,
  mathematicalSymbol,
  mathematicalDomain,
  onOpen,
}: StorybookCoverProps) {
  const featured = bookCharacters[0] ?? null;
  const accent = featured ? getEntityAccent(featured) : "#5b6bd6";
  const narrative = resolveHeroNarrative(mathematicalDomain);

  return (
    <section
      className="storybook-cover"
      style={{ "--character-accent": accent } as CSSProperties}
    >
      <div className="storybook-cover-page">
        <Badge tone="brand">Book</Badge>

        {mathematicalSymbol && (
          <span className="storybook-cover-symbol" aria-hidden="true">
            {mathematicalSymbol}
          </span>
        )}

        <h1 className="storybook-cover-title">{book.name}</h1>

        {summary && <p className="storybook-cover-subtitle">{summary}</p>}

        {bookCharacters.length > 0 && (
          <div className="storybook-cover-cast">
            {bookCharacters.map((character) => (
              <div className="storybook-cover-cast-member" key={character.id}>
                <GeometricAvatar size={48} accent={getEntityAccent(character)} />
                <span>{character.name}</span>
              </div>
            ))}
          </div>
        )}

        <dl className="storybook-cover-meta">
          {meta.ageGroupLabel && (
            <div className="storybook-cover-meta-item">
              <dt>Age Group</dt>
              <dd>{meta.ageGroupLabel}</dd>
            </div>
          )}

          {meta.readingTimeLabel && (
            <div className="storybook-cover-meta-item">
              <dt>Reading Time</dt>
              <dd>{meta.readingTimeLabel}</dd>
            </div>
          )}

          {meta.learningThemeLabel && (
            <div className="storybook-cover-meta-item">
              <dt>Learning Theme</dt>
              <dd>{meta.learningThemeLabel}</dd>
            </div>
          )}
        </dl>

        <Button className="storybook-cover-open" onClick={onOpen}>
          Open the Book
        </Button>

        <p className="storybook-cover-hint">{narrative.atmosphereDescription}</p>
      </div>
    </section>
  );
}
