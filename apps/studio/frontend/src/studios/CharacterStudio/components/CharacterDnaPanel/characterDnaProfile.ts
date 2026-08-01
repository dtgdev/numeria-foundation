import type {
  CharacterDnaDetail,
  CharacterDnaGovernedFields,
  CharacterDnaVocabulary,
} from "../../../../api/characterDna";

/** v2.8.0 -- "Character DNA Structured Authoring". Pure helpers for
 * `CharacterDnaPanel.tsx` -- summary-card copy, section-empty/
 * readiness-checklist thresholds, and the rule-based "Generate
 * Suggested DNA" fill. Nothing here calls the network or touches
 * React state; every function is a plain data transform, the same
 * "pure helper .ts file" convention `animationProfile.ts`/
 * `sceneStoryProfile.ts`/`dashboardProfile.ts` already established.
 *
 * Deliberately NOT a call to any generative model: this release's
 * "Generate Suggested DNA" is a small, deterministic keyword→preset
 * table (the same rule-based spirit as v1.20.0's Director's Notes),
 * not a live LLM call -- see docs/architecture/CHARACTER_DNA.md's
 * v2.8.0 "Declined, with reasons" section for why. It only ever fills
 * fields that are currently empty; anything the author has already
 * typed is left untouched.
 */

//: Used when `/api/character-dna/vocabulary` hasn't resolved yet (or
//: fails) -- keeps every ChipPicker/LevelSlider populated immediately
//: instead of rendering with zero options. Mirrors the real backend
//: option lists in numeria_forge.character_dna.vocabulary exactly;
//: if the two ever drift, the live vocabulary response always wins
//: (this is only a same-render-frame fallback).
export const FALLBACK_VOCABULARY: CharacterDnaVocabulary = {
  species: ["Human", "Spirit", "Mathematical Being", "Creature", "Machine", "Custom"],
  gender: ["Male", "Female", "Non-binary", "Unknown"],
  ethnicity: [
    "African",
    "East Asian",
    "European",
    "South Asian",
    "Middle Eastern",
    "Latino",
    "Mixed",
    "Custom",
  ],
  age_category: ["Child", "Teenager", "Young Adult", "Adult", "Middle Age", "Senior"],
  body_build: ["Slim", "Athletic", "Average", "Muscular", "Stocky", "Sturdy", "Lanky"],
  skin_tone: [
    "Very Light",
    "Light",
    "Light Medium",
    "Medium",
    "Medium Brown",
    "Dark Brown",
    "Deep Brown",
  ],
  eye_color: ["Brown", "Dark Brown", "Hazel", "Green", "Blue", "Gray", "Amber", "Black"],
  hair_color: [
    "Black",
    "Dark Brown",
    "Brown",
    "Auburn",
    "Blonde",
    "Red",
    "Gray",
    "White",
    "Silver",
    "Blue",
    "Purple",
  ],
  hair_style: [
    "Short",
    "Long",
    "Curly",
    "Wavy",
    "Straight",
    "Braided",
    "Locs",
    "Afro",
    "Bald",
    "Ponytail",
    "Bun",
  ],
  clothing_archetype: [
    "Traditional",
    "Explorer",
    "Royal",
    "Scientist",
    "Captain",
    "Detective",
    "Scholar",
    "Guide",
    "Warrior",
    "Inventor",
  ],
  leadership_style: ["Commander", "Mentor", "Explorer", "Detective", "Inventor", "Guardian", "Strategist"],
  speech_style: ["Calm", "Energetic", "Wise", "Humorous", "Formal", "Playful", "Direct", "Poetic"],
  humor_level: ["None", "Dry", "Playful", "Witty", "Boisterous", "Chaotic"],
};

function joined(values: string[], max = 3): string {
  const nonEmpty = values.map((v) => v.trim()).filter(Boolean);
  if (nonEmpty.length === 0) return "";
  if (nonEmpty.length <= max) return nonEmpty.join(", ");
  return `${nonEmpty.slice(0, max).join(", ")} +${nonEmpty.length - max} more`;
}

/** Compact "who is this hero, canonically" line items for the Canon
 * Identity summary card. */
export function summarizeIdentity(fields: CharacterDnaGovernedFields): string[] {
  const { identity } = fields;
  const lines: string[] = [];
  if (identity.canonical_name) lines.push(identity.canonical_name);
  if (identity.role) lines.push(identity.role);
  if (identity.mathematical_domain) lines.push(identity.mathematical_domain);
  if (identity.archetype) lines.push(identity.archetype);
  if (identity.galaxy || identity.constellation) {
    lines.push([identity.galaxy, identity.constellation].filter(Boolean).join(" • "));
  }
  return lines;
}

export function summarizeBiological(fields: CharacterDnaGovernedFields): string[] {
  const b = fields.biological_visual;
  const lines: string[] = [];
  const demographics = [b.species, b.gender, b.ethnicity, b.age_category].filter(Boolean);
  if (demographics.length) lines.push(demographics.join(" • "));
  const hair = [b.hair_color, b.hair_style].filter(Boolean).join(" ");
  if (hair) lines.push(`${hair} hair`.trim());
  if (b.eye_color) lines.push(`${b.eye_color} eyes`);
  if (b.body_build) lines.push(`${b.body_build} build`);
  if (b.skin_tone) lines.push(`${b.skin_tone} skin tone`);
  if (b.distinctive_features.length) lines.push(joined(b.distinctive_features));
  return lines;
}

export function summarizeClothing(fields: CharacterDnaGovernedFields): string[] {
  const c = fields.clothing;
  const lines: string[] = [];
  if (c.signature_outfit) lines.push(c.signature_outfit);
  const colors = joined([...c.primary_colors, ...c.secondary_colors]);
  if (colors) lines.push(colors);
  if (c.accessories.length || c.jewelry.length || c.symbols.length) {
    lines.push(joined([...c.accessories, ...c.jewelry, ...c.symbols]));
  }
  if (c.weapons.length) lines.push(joined(c.weapons));
  return lines;
}

export function summarizePersonality(fields: CharacterDnaGovernedFields): string[] {
  const p = fields.personality;
  const lines: string[] = [];
  const voice = [p.leadership_style, p.speech_style].filter(Boolean).join(" • ");
  if (voice) lines.push(voice);
  if (p.humor) lines.push(`Humor: ${p.humor}`);
  if (p.core_personality) {
    lines.push(p.core_personality.length > 90 ? `${p.core_personality.slice(0, 90)}…` : p.core_personality);
  }
  if (p.strengths.length) lines.push(`Strengths: ${joined(p.strengths)}`);
  return lines;
}

/** Whether every section is still essentially untouched -- the
 * heuristic that decides whether a freshly-created DNA record should
 * default into Guided Setup instead of the card grid. */
export function isRecordEmpty(fields: CharacterDnaGovernedFields): boolean {
  return (
    !fields.identity.role.trim() &&
    !fields.biological_visual.species.trim() &&
    !fields.clothing.signature_outfit.trim() &&
    !fields.personality.core_personality.trim()
  );
}

export type ChecklistState = "ready" | "in-progress" | "empty";

export function checklistState(pct: number): ChecklistState {
  if (pct >= 80) return "ready";
  if (pct > 0) return "in-progress";
  return "empty";
}

export function checklistLabel(state: ChecklistState): string {
  if (state === "ready") return "Ready";
  if (state === "in-progress") return "In progress";
  return "Not started";
}

/** The four section readiness checks + Governance, in the order the
 * v2.8.0 checklist mock shows them -- sourced entirely from the real
 * `DnaReadinessModel` already returned by the backend readiness
 * engine (`dna.readiness.*_pct`), never a second score computed here. */
export function sectionChecklist(dna: CharacterDnaDetail): { label: string; state: ChecklistState }[] {
  return [
    { label: "Canon Identity", state: checklistState(dna.readiness.identity_pct) },
    { label: "Biology & Visual", state: checklistState(dna.readiness.appearance_pct) },
    { label: "Clothing", state: checklistState(dna.readiness.clothing_pct) },
    { label: "Personality", state: checklistState(dna.readiness.personality_pct) },
    {
      label: "Governance",
      state: dna.status === "CANON" ? "ready" : dna.revision > 1 || dna.identity_locked ? "in-progress" : "empty",
    },
  ];
}

interface SuggestionPreset {
  archetype: string;
  // v2.8.1 -- "Character DNA Canon-Seeded Identity". Extends the
  // keyword->preset table to Canon Identity's own two most
  // archetype-flavored fields, matching the pattern real authored
  // DNA already uses (e.g. Detective Derivative's own "The
  // Detective's Lens" constellation).
  constellation: string;
  core_mission: string;
  clothing_archetype: string;
  leadership_style: string;
  speech_style: string;
  humor: string;
  core_personality: string;
  motivation: string;
  fear: string;
  greatest_goal: string;
}

const KEYWORD_PRESETS: { keywords: string[]; preset: SuggestionPreset }[] = [
  {
    keywords: ["detective", "investigat", "mystery"],
    preset: {
      archetype: "Detective",
      constellation: "The Detective's Lens",
      core_mission: "Help learners uncover the truth hidden inside every changing quantity.",
      clothing_archetype: "Detective",
      leadership_style: "Detective",
      speech_style: "Calm",
      humor: "Dry",
      core_personality: "Sharp-eyed and methodical, always three steps ahead of the mystery.",
      motivation: "Uncovering the pattern hiding in plain sight.",
      fear: "Missing the one clue that mattered.",
      greatest_goal: "Solve the unsolvable problem.",
    },
  },
  {
    keywords: ["captain", "guard", "protector", "commander"],
    preset: {
      archetype: "Captain",
      constellation: "The Captain's Watch",
      core_mission: "Guide learners safely through every step of a hard problem.",
      clothing_archetype: "Captain",
      leadership_style: "Commander",
      speech_style: "Formal",
      humor: "Dry",
      core_personality: "Steady under pressure, always puts the crew first.",
      motivation: "Keeping everyone safe on the journey ahead.",
      fear: "Losing someone on their watch.",
      greatest_goal: "Bring the whole crew home.",
    },
  },
  {
    keywords: ["guide", "mentor", "teacher", "sage"],
    preset: {
      archetype: "Guide",
      constellation: "The Guide's Beacon",
      core_mission: "Light the way from confusion to a first real understanding.",
      clothing_archetype: "Guide",
      leadership_style: "Mentor",
      speech_style: "Wise",
      humor: "Playful",
      core_personality: "Patient and encouraging, delights in a student's first breakthrough.",
      motivation: "Watching understanding click into place.",
      fear: "A student giving up just before the answer arrives.",
      greatest_goal: "Make the hardest ideas feel welcoming.",
    },
  },
  {
    keywords: ["scientist", "scholar", "professor", "researcher"],
    preset: {
      archetype: "Scholar",
      constellation: "The Scholar's Theorem",
      core_mission: "Chase every question until the elegant explanation reveals itself.",
      clothing_archetype: "Scientist",
      leadership_style: "Strategist",
      speech_style: "Formal",
      humor: "Witty",
      core_personality: "Endlessly curious, treats every question as a doorway to another one.",
      motivation: "Proving the elegant explanation is the true one.",
      fear: "An idea they can never fully verify.",
      greatest_goal: "Publish the proof that changes everything.",
    },
  },
  {
    keywords: ["explorer", "adventurer", "wanderer"],
    preset: {
      archetype: "Explorer",
      constellation: "The Explorer's Compass",
      core_mission: "Chart a path through territory no learner has explored yet.",
      clothing_archetype: "Explorer",
      leadership_style: "Explorer",
      speech_style: "Energetic",
      humor: "Playful",
      core_personality: "Restless and bold, happiest one step past the map's edge.",
      motivation: "Finding what nobody has charted yet.",
      fear: "A frontier that turns out to be a dead end.",
      greatest_goal: "Chart the territory no one else dared enter.",
    },
  },
  {
    keywords: ["royal", "queen", "king", "prince", "princess"],
    preset: {
      archetype: "Royal",
      constellation: "The Crown's Reach",
      core_mission: "Protect the order and elegance hidden inside every rule.",
      clothing_archetype: "Royal",
      leadership_style: "Commander",
      speech_style: "Formal",
      humor: "Dry",
      core_personality: "Regal and composed, carries the weight of the realm gracefully.",
      motivation: "Protecting the order they were entrusted with.",
      fear: "Failing the legacy they inherited.",
      greatest_goal: "Leave the realm stronger than they found it.",
    },
  },
  {
    keywords: ["warrior", "fighter", "knight", "guardian"],
    preset: {
      archetype: "Warrior",
      constellation: "The Warrior's Shield",
      core_mission: "Stand between learners and the problems that intimidate them most.",
      clothing_archetype: "Warrior",
      leadership_style: "Guardian",
      speech_style: "Direct",
      humor: "Boisterous",
      core_personality: "Fierce and loyal, trains harder than anyone expects them to.",
      motivation: "Standing between danger and the people who can't fight it.",
      fear: "Arriving one moment too late.",
      greatest_goal: "Win the fight so no one else has to.",
    },
  },
  {
    keywords: ["inventor", "engineer", "builder", "tinker"],
    preset: {
      archetype: "Inventor",
      constellation: "The Inventor's Spark",
      core_mission: "Build the tool that makes an impossible problem suddenly solvable.",
      clothing_archetype: "Inventor",
      leadership_style: "Inventor",
      speech_style: "Energetic",
      humor: "Chaotic",
      core_personality: "Tinkers constantly, sees every problem as an unfinished machine.",
      motivation: "Building the thing everyone said was impossible.",
      fear: "A brilliant idea that never leaves the workshop.",
      greatest_goal: "Ship the invention that changes how everyone works.",
    },
  },
];

const DEFAULT_PRESET: SuggestionPreset = {
  archetype: "Guide",
  constellation: "The Guide's Beacon",
  core_mission: "Help others see the beauty hiding inside the math.",
  clothing_archetype: "Scholar",
  leadership_style: "Mentor",
  speech_style: "Wise",
  humor: "Playful",
  core_personality: "Warm and curious, brings quiet confidence to every mathematical challenge.",
  motivation: "Helping others see the beauty hiding inside the math.",
  fear: "Being misunderstood before the idea has a chance to land.",
  greatest_goal: "Become the reason someone falls in love with mathematics.",
};

function presetFor(fields: CharacterDnaGovernedFields): SuggestionPreset {
  const haystack = [
    fields.identity.role,
    fields.identity.archetype,
    fields.identity.mathematical_domain,
    fields.identity.core_mission,
  ]
    .join(" ")
    .toLowerCase();
  for (const { keywords, preset } of KEYWORD_PRESETS) {
    if (keywords.some((keyword) => haystack.includes(keyword))) return preset;
  }
  return DEFAULT_PRESET;
}

function fillIfEmpty(current: string, suggestion: string): string {
  return current.trim() ? current : suggestion;
}

//: v2.8.1. A short, conventional notation per curriculum domain --
//: the same domains `universeProfile.ts`'s own GALAXY_LABELS covers,
//: plus a few more Canon Expansion already authored content for.
//: Deliberately a small, honest list: an unrecognized domain simply
//: contributes no mathematical_symbol suggestion at all, rather than
//: guessing at notation for a domain this table doesn't know.
const DOMAIN_SYMBOLS: Record<string, string> = {
  calculus: "d/dx",
  algebra: "x",
  geometry: "∠",
  trigonometry: "sin θ",
  statistics: "σ",
  probability: "P(A)",
  "linear algebra": "[M]",
  "number theory": "ℕ",
  logic: "∀",
  "differential equations": "dy/dx",
  fractions: "a/b",
  decimals: "0.1",
  arithmetic: "+",
};

function symbolForDomain(domain: string): string {
  return DOMAIN_SYMBOLS[domain.trim().toLowerCase()] ?? "";
}

/** Fills every currently-empty field this release turned into a
 * structured picker (plus a handful of the most load-bearing
 * biological defaults) using a small deterministic keyword→preset
 * table read off whatever Canon Identity text the author has already
 * typed. Never overwrites a field the author already filled in --
 * "the author becomes an editor, not a typist," never a silent
 * overwrite. */
export function suggestCharacterDnaFields(
  fields: CharacterDnaGovernedFields,
): CharacterDnaGovernedFields {
  const preset = presetFor(fields);
  const domain = fields.identity.mathematical_domain.trim();
  const gallaxySuggestion = domain ? `${domain} Galaxy` : "";
  return {
    ...fields,
    identity: {
      ...fields.identity,
      archetype: fillIfEmpty(fields.identity.archetype, preset.archetype),
      // v2.8.1 -- "Character DNA Canon-Seeded Identity". galaxy
      // follows the exact "<Domain> Galaxy" convention every real
      // authored DNA record already uses; constellation/core_mission
      // come from the same keyword->preset table as everything else;
      // mathematical_symbol only fills for a domain this module
      // recognizes (see DOMAIN_SYMBOLS) -- never a guess otherwise.
      galaxy: gallaxySuggestion ? fillIfEmpty(fields.identity.galaxy, gallaxySuggestion) : fields.identity.galaxy,
      constellation: fillIfEmpty(fields.identity.constellation, preset.constellation),
      core_mission: fillIfEmpty(fields.identity.core_mission, preset.core_mission),
      mathematical_symbol: domain
        ? fillIfEmpty(fields.identity.mathematical_symbol, symbolForDomain(domain))
        : fields.identity.mathematical_symbol,
    },
    biological_visual: {
      ...fields.biological_visual,
      species: fillIfEmpty(fields.biological_visual.species, "Mathematical Being"),
      gender: fillIfEmpty(fields.biological_visual.gender, "Non-binary"),
      age_category: fillIfEmpty(fields.biological_visual.age_category, "Adult"),
      body_build: fillIfEmpty(fields.biological_visual.body_build, "Average"),
      skin_tone: fillIfEmpty(fields.biological_visual.skin_tone, "Medium"),
      hair_color: fillIfEmpty(fields.biological_visual.hair_color, "Black"),
      hair_style: fillIfEmpty(fields.biological_visual.hair_style, "Short"),
      eye_color: fillIfEmpty(fields.biological_visual.eye_color, "Brown"),
    },
    clothing: {
      ...fields.clothing,
      signature_outfit: fillIfEmpty(fields.clothing.signature_outfit, preset.clothing_archetype),
    },
    personality: {
      ...fields.personality,
      leadership_style: fillIfEmpty(fields.personality.leadership_style, preset.leadership_style),
      speech_style: fillIfEmpty(fields.personality.speech_style, preset.speech_style),
      humor: fillIfEmpty(fields.personality.humor, preset.humor),
      core_personality: fillIfEmpty(fields.personality.core_personality, preset.core_personality),
      motivation: fillIfEmpty(fields.personality.motivation, preset.motivation),
      fear: fillIfEmpty(fields.personality.fear, preset.fear),
      greatest_goal: fillIfEmpty(fields.personality.greatest_goal, preset.greatest_goal),
    },
  };
}
