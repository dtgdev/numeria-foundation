import { useState } from "react";

import { TextInput } from "../../../../components/ui";

import { archetypeIcon } from "./characterDnaProfile";

import "./WardrobeArchetypePicker.css";

export interface WardrobeArchetypePickerProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}

/**
 * v3.6.0 -- "Hero Wardrobe". Real feedback: Signature Outfit should
 * feel like "let's dress your hero," not a database field -- a
 * vertical radio list with an icon per archetype, not a horizontal
 * chip row. Same single-select-plus-custom-fallback contract as
 * `ChipPicker` (still writes a plain string, still round-trips a
 * pre-existing custom value losslessly) -- this is a different
 * layout for the exact same `clothing.signature_outfit` field, not a
 * new one.
 */
export default function WardrobeArchetypePicker({
  options,
  value,
  onChange,
  disabled = false,
}: WardrobeArchetypePickerProps) {
  const matchesOption = value !== "" && options.includes(value);
  const [customMode, setCustomMode] = useState(value !== "" && !matchesOption);
  const showCustomField = customMode || (value !== "" && !matchesOption);

  return (
    <div className="wardrobe-archetype-picker" role="radiogroup" aria-label="Signature Outfit">
      {options.map((option) => {
        const selected = !showCustomField && value === option;
        return (
          <button
            key={option}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={disabled}
            className={`wardrobe-archetype-option${selected ? " wardrobe-archetype-option-selected" : ""}`}
            onClick={() => {
              setCustomMode(false);
              onChange(option);
            }}
          >
            <span className="wardrobe-archetype-bullet" aria-hidden="true">
              {selected ? "●" : "○"}
            </span>
            <span className="wardrobe-archetype-icon" aria-hidden="true">
              {archetypeIcon(option)}
            </span>
            <span className="wardrobe-archetype-label">{option}</span>
          </button>
        );
      })}
      <button
        type="button"
        role="radio"
        aria-checked={showCustomField}
        disabled={disabled}
        className={`wardrobe-archetype-option${showCustomField ? " wardrobe-archetype-option-selected" : ""}`}
        onClick={() => setCustomMode(true)}
      >
        <span className="wardrobe-archetype-bullet" aria-hidden="true">
          {showCustomField ? "●" : "○"}
        </span>
        <span className="wardrobe-archetype-icon" aria-hidden="true">
          👕
        </span>
        <span className="wardrobe-archetype-label">Custom…</span>
      </button>
      {showCustomField && (
        <div className="wardrobe-archetype-custom-field">
          <TextInput
            value={value}
            placeholder="Describe the outfit…"
            disabled={disabled}
            onChange={(event) => onChange(event.target.value)}
          />
        </div>
      )}
    </div>
  );
}
