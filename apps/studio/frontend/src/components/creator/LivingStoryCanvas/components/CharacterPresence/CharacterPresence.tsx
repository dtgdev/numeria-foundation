import type { CharacterPresenceResult } from "../../livingCompanionProfile";

import "./CharacterPresence.css";

interface CharacterPresenceProps {
  heroName: string;
  presence: CharacterPresenceResult;
}

/** v4.9.0 -- "Living Story Companion" (Character Presence). Sits
 * beside `StoryContinuityPanel` in the left page -- both are
 * hero-context cards, this one specifically answers "what is the
 * hero doing right now, in the words already on the page?" rather
 * than continuity's "what Canon facts ground this chapter?". Every
 * line here is a real, computed presence check
 * (`computeCharacterPresence()`) against the manuscript's own text;
 * nothing is inferred about the hero's actual feelings. Renders
 * nothing without a resolved hero -- there is no honest "presence"
 * to show for no one. */
export default function CharacterPresence({
  heroName,
  presence,
}: CharacterPresenceProps) {
  if (!heroName) {
    return null;
  }

  return (
    <div className="character-presence">
      <h5 className="character-presence-title">{heroName}</h5>

      <p className="character-presence-mood">
        <span aria-hidden="true">{presence.emotionGlyph}</span>{" "}
        {presence.emotionLabel}
      </p>

      {presence.statusLines.length > 0 && (
        <ul className="character-presence-status">
          {presence.statusLines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}

      {presence.unusedElements.length > 0 && (
        <div className="character-presence-unused">
          <span className="character-presence-unused-label">Not yet used</span>
          <ul>
            {presence.unusedElements.map((element) => (
              <li key={element}>{element}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
