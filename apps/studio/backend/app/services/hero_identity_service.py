"""Hero Identity Studio (v4.39.0).

One identity, edited in one place. This service is the ONLY write
path for a Character's governed identity fields: title, role,
species, age_range (governed vocabulary), galaxy (validated against
real Galaxy entities), and presence.motto. Derived identity facts --
the hero's concept (REPRESENTED_BY), home (Location residency),
status -- are displayed by the Studio but never duplicated onto the
Character; they are edited at their single sources.

Deterministic validation gates every write; failures return
diagnostics and write nothing; a write touches only the named field.
No downstream regeneration ever happens here -- identity edits are
Canon edits, full stop.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.core import repository_root
from app.models.hero_identity import (
    HeroIdentityApplyResponse,
    HeroIdentityVocabularyResponse,
)

# Governed Age Range vocabulary (PRD v4.39.0, verbatim). Mirrored by
# characterProfile.ts AGE_RANGES and HeroIdentityValidator -- the
# backend endpoint /vocabulary is the source the editor renders.
AGE_RANGES = (
    "Toddler (2–4)",
    "Young Child (5–7)",
    "Child (8–10)",
    "Preteen (11–12)",
    "Teen (13–17)",
    "Young Adult",
    "Adult",
    "Senior",
)

MAX_TEXT_LENGTH = 300


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


class HeroIdentityService:
    def _knowledge_root(self) -> Path:
        return repository_root() / "knowledge"

    def _character_path(self, character_id: str) -> Path:
        for path in (self._knowledge_root() / "characters").glob(
            "*/entity.yaml"
        ):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and data.get("id") == character_id
            ):
                return path
        raise FileNotFoundError(
            f"Character '{character_id}' not found."
        )

    def _galaxy_slugs(self) -> list[str]:
        """Real Galaxy entities' slugs (the vocabulary the Character
        `galaxy` field already uses, e.g. 'linear-algebra')."""
        slugs = []
        for path in sorted(
            (self._knowledge_root() / "galaxies").glob("NUM-GLX-*")
        ):
            # Directory naming: NUM-GLX-000006-linear-algebra
            parts = path.name.split("-", 3)
            if len(parts) == 4:
                slugs.append(parts[3])
        return slugs

    def vocabulary(self) -> HeroIdentityVocabularyResponse:
        return HeroIdentityVocabularyResponse(
            age_ranges=list(AGE_RANGES),
            galaxies=self._galaxy_slugs(),
        )

    def _validate(self, field: str, value: Any) -> list[str]:
        diagnostics: list[str] = []
        if field == "age_range":
            if _text(value) not in AGE_RANGES:
                diagnostics.append(
                    f"age_range '{value}' is not in the governed "
                    f"vocabulary {list(AGE_RANGES)}."
                )
        elif field == "galaxy":
            slugs = self._galaxy_slugs()
            if _text(value) not in slugs:
                diagnostics.append(
                    f"galaxy '{value}' is not a real Galaxy "
                    f"({slugs})."
                )
        elif field in ("title", "role", "species", "presence.motto"):
            text = _text(value)
            if not text:
                diagnostics.append(
                    f"{field} must be a non-empty string."
                )
            elif len(text) > MAX_TEXT_LENGTH:
                diagnostics.append(
                    f"{field} must stay under {MAX_TEXT_LENGTH} "
                    "characters."
                )
        else:
            diagnostics.append(f"Unknown identity field '{field}'.")
        return diagnostics

    def apply(
        self, character_id: str, field: str, value: Any
    ) -> HeroIdentityApplyResponse:
        diagnostics = self._validate(field, value)
        if diagnostics:
            return HeroIdentityApplyResponse(
                character_id=character_id,
                field=field,  # type: ignore[arg-type]
                applied=False,
                diagnostics=diagnostics,
            )

        path = self._character_path(character_id)
        data = yaml.safe_load(path.read_text(encoding="utf-8"))

        if field == "presence.motto":
            presence = data.get("presence")
            if not isinstance(presence, dict):
                presence = {}
                data["presence"] = presence
            presence["motto"] = _text(value)
        else:
            data[field] = _text(value)

        path.write_text(
            yaml.dump(
                data, sort_keys=False, allow_unicode=True, width=88
            ),
            encoding="utf-8",
        )

        # v4.39.1: invalidate the cached Canon graph so the refreshed
        # Studio immediately sees the identity write (same contract as
        # creator_service / story_architect_service).
        from app.services import graph_service

        graph_service.refresh()

        return HeroIdentityApplyResponse(
            character_id=character_id,
            field=field,  # type: ignore[arg-type]
            applied=True,
            diagnostics=[],
        )


hero_identity_service = HeroIdentityService()
