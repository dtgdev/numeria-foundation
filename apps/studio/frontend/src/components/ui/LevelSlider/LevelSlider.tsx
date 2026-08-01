import { useState } from "react";

import TextInput from "../TextInput/TextInput";

import "./LevelSlider.css";

export interface LevelSliderProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}

/**
 * v2.8.0 -- "Character DNA Structured Authoring". An ordered-scale
 * control (currently only used for Personality DNA's `humor` field)
 * -- renders as a range input snapped to `options`' index positions
 * with the option labels as tick marks below, per the v2.8.0
 * feedback's own "None ─────●──────── Playful" mockup. Same
 * "Custom…" escape hatch as `ChipPicker`: if the current value isn't
 * one of `options` (including every pre-v2.8.0 freeform value), it
 * renders in Custom mode with that exact text preserved instead of
 * silently snapping to the nearest scale position.
 */
export default function LevelSlider({ options, value, onChange, disabled = false }: LevelSliderProps) {
  const matchedIndex = options.indexOf(value);
  const matches = matchedIndex !== -1;
  const [customMode, setCustomMode] = useState(value !== "" && !matches);
  const showCustom = customMode || (value !== "" && !matches);

  if (showCustom) {
    return (
      <div className="level-slider level-slider-custom">
        <TextInput value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)} />
        <button
          type="button"
          className="level-slider-use-scale"
          disabled={disabled}
          onClick={() => {
            setCustomMode(false);
            onChange(options[0] ?? "");
          }}
        >
          Use scale instead
        </button>
      </div>
    );
  }

  const index = matches ? matchedIndex : 0;

  return (
    <div className="level-slider">
      <input
        type="range"
        min={0}
        max={Math.max(0, options.length - 1)}
        value={index}
        disabled={disabled}
        onChange={(event) => onChange(options[Number(event.target.value)] ?? "")}
        className="level-slider-input"
      />
      <div className="level-slider-ticks">
        {options.map((option, i) => (
          <span key={option} className={`level-slider-tick${i === index ? " level-slider-tick-active" : ""}`}>
            {option}
          </span>
        ))}
      </div>
      <button type="button" className="level-slider-custom-toggle" disabled={disabled} onClick={() => setCustomMode(true)}>
        Custom…
      </button>
    </div>
  );
}
