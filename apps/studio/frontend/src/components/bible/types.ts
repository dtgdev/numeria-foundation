/** Shared shapes every "Bible" Studio (Artwork Style, and -- from
 * v1.2.0 -- Character Appearance) renders through, per the product
 * feedback that these pages should "eventually look identical": one
 * Metadata panel, one domain-specific Governed Fields form (each
 * Bible type keeps its own -- the fields themselves are the one
 * thing that's genuinely different type-to-type), one Resolved
 * Specification panel, one Diagnostics panel, one Usage panel. A
 * History panel is deliberately NOT part of this shared set yet --
 * unlike VoiceTake/ArtworkTake, no Bible type has a version-history
 * mechanism (a `supersedes` chain or equivalent) to render, and
 * faking one here would be worse than not having the section. */

import type { BadgeTone } from "../ui";

export interface BibleListItem {
  id: string;
  name: string;
  status: string;
  isDefault?: boolean;
  /** e.g. a StyleBible's `style_family`, or a CharacterAppearance's
   * owning Character name -- one short line of extra context in the
   * rail, domain-specific in content but not in position. */
  subtitle?: string | null;
}

export interface BibleMetadataRow {
  label: string;
  value: string;
}

export interface BibleResolvedField {
  label: string;
  value: string;
}

export interface BibleUsageItem {
  id: string;
  label: string;
  status?: string;
  statusTone?: BadgeTone;
}
