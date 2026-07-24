"""Duplicate concept detection (v0.33.0 -- "Validation Hardening").

Deliberately deterministic, with no embedding/LLM dependency. A
compiler validator that ran non-deterministically (or depended on a
network call to an external model) would conflict with Compiler Law
#1 (v0.14.0) -- the same reason "parallel compilation" was deferred to
its own carefully-scoped version rather than folded in here. "Semantic
near-duplicate detection" is scoped down to what a deterministic,
dependency-free heuristic can honestly claim:

1. **Exact identity duplication** (ERROR): two Concept entities sharing
   the same name, once whitespace/case-normalized. A real, mechanical
   duplicate -- the same concept authored twice under two different
   IDs.
2. **Near-duplicate content** (WARNING): two Concepts whose combined
   `summary` + `kid_friendly_definition` text has a Jaccard
   word-overlap similarity at or above a conservative threshold. Pure
   token-set overlap, not semantic understanding -- it will not catch
   two differently-worded concepts that mean the same thing, but it
   will catch genuine copy-paste-and-lightly-edit duplication, which is
   the realistic failure mode for a hand-authored Canon. The threshold
   (0.6) was chosen and checked against every real pair of the eight
   real Concepts to confirm it produces zero false positives on
   legitimate, topically-adjacent-but-distinct concepts (e.g. Limit and
   Tangent, both about local/instantaneous behavior, score well below
   threshold).

`NUM-CON-000001` (found during design to be missing `summary`/
`kid_friendly_definition` entirely, its content instead resembling a
copy-paste of a Character entity) is not flagged by either check here:
it doesn't share a normalized name with any other Concept, and with no
`summary`/`kid_friendly_definition` text at all it trivially scores
zero similarity against everything. That entity's structural
peculiarity is real but is a required-field/schema-conformance concern
(and per `EntitySchemaValidator`'s own `REQUIRED_FIELDS_BY_TYPE`,
`summary` isn't actually required for `Concept` today, so it isn't a
schema violation either) -- distinct from "is this a duplicate of
another concept," which is what this validator answers. See
`docs/architecture/VALIDATION_HARDENING.md` for the deferred follow-on.
"""

from __future__ import annotations

import re

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult

_SIMILARITY_THRESHOLD = 0.6
_WORD_PATTERN = re.compile(r"[a-z0-9]+")


def _normalized_name(name: object) -> str | None:
    if not isinstance(name, str):
        return None

    collapsed = " ".join(name.split()).strip().lower()
    return collapsed or None


def _token_set(*texts: object) -> frozenset[str]:
    words: set[str] = set()

    for text in texts:
        if isinstance(text, str):
            words.update(_WORD_PATTERN.findall(text.lower()))

    return frozenset(words)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0

    intersection = len(a & b)
    union = len(a | b)

    return intersection / union if union else 0.0


class DuplicateConceptValidator(CanonValidator):
    """Flag Concepts that are exact-name duplicates, or whose
    descriptive text is a near-duplicate of another Concept's."""

    #: v0.35.0 -- "Diagnostics": exact-name duplication (ERROR) and
    #: near-duplicate text (WARNING) are different findings with
    #: different severities -- each gets its own code.
    _EXACT_NAME_DUPLICATE = "canon.duplicate-concept.exact-name-duplicate"
    _NEAR_DUPLICATE_TEXT = "canon.duplicate-concept.near-duplicate-text"

    @property
    def name(self) -> str:
        return "canon.duplicate-concept"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        concepts = canon.by_type("Concept")
        diagnostics: list[Diagnostic] = []

        seen_by_name: dict[str, str] = {}
        seen_pairs: set[frozenset[str]] = set()

        for concept in concepts:
            normalized = _normalized_name(concept.get("name"))

            if normalized is None:
                continue

            existing_id = seen_by_name.get(normalized)

            if existing_id is not None:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code=self._EXACT_NAME_DUPLICATE,
                        message=(
                            f"Concept '{concept.id}' has the same name "
                            f"as Concept '{existing_id}' "
                            f"('{concept.get('name')}') -- likely a "
                            "duplicate"
                        ),
                        location=concept.source_path,
                    )
                )
            else:
                seen_by_name[normalized] = concept.id

        tokens_by_id = {
            concept.id: _token_set(
                concept.get("summary"), concept.get("kid_friendly_definition")
            )
            for concept in concepts
        }

        for i, left in enumerate(concepts):
            for right in concepts[i + 1 :]:
                pair = frozenset((left.id, right.id))

                if pair in seen_pairs:
                    continue

                similarity = _jaccard(tokens_by_id[left.id], tokens_by_id[right.id])

                if similarity >= _SIMILARITY_THRESHOLD:
                    seen_pairs.add(pair)
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.WARNING,
                            code=self._NEAR_DUPLICATE_TEXT,
                            message=(
                                f"Concept '{left.id}' and Concept "
                                f"'{right.id}' have highly overlapping "
                                f"descriptive text ({similarity:.0%} "
                                "word overlap) -- possible near-duplicate"
                            ),
                            location=left.source_path,
                        )
                    )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
