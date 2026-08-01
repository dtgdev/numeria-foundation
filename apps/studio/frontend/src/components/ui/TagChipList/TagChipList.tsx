import { useState, type KeyboardEvent } from "react";

import "./TagChipList.css";

export interface TagChipListProps {
  values: string[];
  onChange: (values: string[]) => void;
  placeholder?: string;
  /** Renders a small color dot before each tag, using the tag's own
   * text as a CSS `background-color` -- the browser resolves any
   * valid CSS color keyword or hex value natively; an unrecognized
   * value just renders as a transparent dot, never an error. Used
   * for Primary/Secondary Colors so the "wardrobe" fields get a
   * lightweight visual preview without a full color picker. */
  colorSwatch?: boolean;
}

/**
 * v2.8.0 -- "Character DNA Structured Authoring". Replaces the old
 * "one item per line" textarea for every repeatable list field
 * (accessories, symbols, jewelry, weapons, colors, strengths,
 * weaknesses, distinctive features) with an actual tag editor --
 * type a value, press Enter or "," to commit it as a chip, click "×"
 * or press Backspace on an empty draft to remove the last one. Still
 * stores exactly `string[]`, so every field this touches keeps its
 * existing backend shape untouched.
 */
export default function TagChipList({
  values,
  onChange,
  placeholder = "Type and press Enter…",
  colorSwatch = false,
}: TagChipListProps) {
  const [draft, setDraft] = useState("");

  function commit() {
    const trimmed = draft.trim();
    if (!trimmed) return;
    if (!values.includes(trimmed)) onChange([...values, trimmed]);
    setDraft("");
  }

  function remove(index: number) {
    onChange(values.filter((_, i) => i !== index));
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      commit();
    } else if (event.key === "Backspace" && draft === "" && values.length > 0) {
      remove(values.length - 1);
    }
  }

  return (
    <div className="tag-chip-list">
      <div className="tag-chip-list-tags">
        {values.map((value, index) => (
          <span key={`${value}-${index}`} className="tag-chip-list-tag">
            {colorSwatch && (
              <span className="tag-chip-list-swatch" style={{ backgroundColor: value }} aria-hidden="true" />
            )}
            {value}
            <button
              type="button"
              className="tag-chip-list-remove"
              aria-label={`Remove ${value}`}
              onClick={() => remove(index)}
            >
              ×
            </button>
          </span>
        ))}
        <input
          className="tag-chip-list-input"
          value={draft}
          placeholder={values.length === 0 ? placeholder : ""}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={commit}
        />
      </div>
    </div>
  );
}
