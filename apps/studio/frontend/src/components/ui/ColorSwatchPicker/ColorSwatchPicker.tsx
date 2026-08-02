import { useState, type KeyboardEvent } from "react";

import "./ColorSwatchPicker.css";

export interface ColorSwatchOption {
  label: string;
  hex: string;
}

export interface ColorSwatchPickerProps {
  /** The curated palette to render as clickable swatches -- callers
   * own their own vocabulary (Hero Wardrobe colors, a future Style
   * Bible palette, …); this component has no built-in opinion about
   * what colors exist. */
  palette: ColorSwatchOption[];
  values: string[];
  onChange: (values: string[]) => void;
  customPlaceholder?: string;
}

/**
 * v3.6.0 -- "Hero Wardrobe". Click-to-toggle color swatches instead
 * of a "type and press Enter" text field -- multi-select, with a
 * "+ Custom" escape hatch for any color not in the curated palette.
 * Still stores exactly `string[]` (a swatch click writes its own
 * `label`, e.g. "RoyalBlue" -- a valid CSS color keyword the
 * browser resolves natively, the same trick `TagChipList`'s
 * `colorSwatch` dot already relies on), so every backend field this
 * replaces (`clothing.primary_colors`/`secondary_colors`) keeps its
 * existing shape untouched.
 */
export default function ColorSwatchPicker({
  palette,
  values,
  onChange,
  customPlaceholder = "e.g. Emerald, #2f855a",
}: ColorSwatchPickerProps) {
  const [customOpen, setCustomOpen] = useState(false);
  const [customDraft, setCustomDraft] = useState("");

  function toggle(label: string) {
    if (values.includes(label)) onChange(values.filter((v) => v !== label));
    else onChange([...values, label]);
  }

  function remove(value: string) {
    onChange(values.filter((v) => v !== value));
  }

  function commitCustom() {
    const trimmed = customDraft.trim();
    if (trimmed && !values.includes(trimmed)) onChange([...values, trimmed]);
    setCustomDraft("");
  }

  function handleCustomKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      commitCustom();
    }
  }

  const customValues = values.filter((v) => !palette.some((option) => option.label === v));

  return (
    <div className="color-swatch-picker">
      <div className="color-swatch-picker-row">
        {palette.map((option) => {
          const selected = values.includes(option.label);
          return (
            <button
              key={option.label}
              type="button"
              title={option.label}
              aria-pressed={selected}
              className={`color-swatch-picker-swatch${selected ? " color-swatch-picker-swatch-selected" : ""}`}
              style={{ backgroundColor: option.hex }}
              onClick={() => toggle(option.label)}
            >
              {selected && (
                <span className="color-swatch-picker-check" aria-hidden="true">
                  ✓
                </span>
              )}
            </button>
          );
        })}
        <button
          type="button"
          className={`color-swatch-picker-custom${customOpen ? " color-swatch-picker-custom-open" : ""}`}
          onClick={() => setCustomOpen((open) => !open)}
        >
          + Custom
        </button>
      </div>

      {customOpen && (
        <div className="color-swatch-picker-custom-row">
          <input
            className="color-swatch-picker-custom-input"
            value={customDraft}
            placeholder={customPlaceholder}
            onChange={(event) => setCustomDraft(event.target.value)}
            onKeyDown={handleCustomKeyDown}
            onBlur={commitCustom}
            autoFocus
          />
        </div>
      )}

      {(values.length > 0 || customValues.length > 0) && (
        <div className="color-swatch-picker-selected">
          {values.map((value) => (
            <span key={value} className="color-swatch-picker-tag">
              <span className="color-swatch-picker-tag-dot" style={{ backgroundColor: value }} aria-hidden="true" />
              {value}
              <button type="button" aria-label={`Remove ${value}`} onClick={() => remove(value)}>
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
