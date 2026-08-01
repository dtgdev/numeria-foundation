import { useState } from "react";

import TextInput from "../TextInput/TextInput";

import "./ChipPicker.css";

export interface ChipPickerProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  /** Disables every chip and the custom text fallback -- used for
   * Task-3-style locked governed fields, where the value must still
   * be readable but never editable. */
  disabled?: boolean;
  /** Placeholder for the "Custom…" text fallback. */
  customPlaceholder?: string;
}

/**
 * v2.8.0 -- "Character DNA Structured Authoring". A single-select
 * chip row with a built-in "Custom…" escape hatch: replaces a plain
 * text box for governed-but-not-strictly-enforced fields (Body
 * Build, Eye Color, Hair Color, …) so authoring is "pick one" instead
 * of "type something." Never rejects an existing value that isn't in
 * `options` -- if `value` doesn't match any option, the picker simply
 * renders in "Custom" mode with that exact value preserved in the
 * text field, so a pre-v2.8.0 freeform value (or a deliberately
 * bespoke one) always round-trips losslessly. The stored value is
 * always a plain string -- selecting a chip writes that chip's own
 * label, selecting Custom writes whatever the text field holds -- so
 * no backend schema changes anywhere this component is used.
 */
export default function ChipPicker({
  options,
  value,
  onChange,
  disabled = false,
  customPlaceholder = "Describe it…",
}: ChipPickerProps) {
  const matchesOption = value !== "" && options.includes(value);
  const [customMode, setCustomMode] = useState(value !== "" && !matchesOption);

  const showCustomField = customMode || (value !== "" && !matchesOption);

  return (
    <div className="chip-picker">
      <div className="chip-picker-row" role="radiogroup">
        {options.map((option) => {
          const selected = !showCustomField && value === option;
          return (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={selected}
              disabled={disabled}
              className={`chip-picker-chip${selected ? " chip-picker-chip-selected" : ""}`}
              onClick={() => {
                setCustomMode(false);
                onChange(option);
              }}
            >
              {option}
            </button>
          );
        })}
        <button
          type="button"
          role="radio"
          aria-checked={showCustomField}
          disabled={disabled}
          className={`chip-picker-chip chip-picker-chip-custom${
            showCustomField ? " chip-picker-chip-selected" : ""
          }`}
          onClick={() => setCustomMode(true)}
        >
          Custom…
        </button>
      </div>
      {showCustomField && (
        <TextInput
          value={value}
          placeholder={customPlaceholder}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </div>
  );
}
