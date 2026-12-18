"""Canon ID parsing shared by the allocator, ledger and validator.

A Canon ID has the form ``<namespace>-<number>`` where the namespace is
``NUM-<LETTERS>`` (for example ``NUM-CHR``) and the number is six digits
(``NUM-CHR-000019``). The namespace for an entity type comes from
``numeria_forge.domain.canon.prefixes``; relationships use ``NUM-REL``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from numeria_forge.domain.canon.prefixes import PREFIX_BY_TYPE, RELATIONSHIP_PREFIX

ID_PATTERN = re.compile(r"^([A-Z]+-[A-Z]+)-(\d{6})$")
NAMESPACE_PATTERN = re.compile(r"^[A-Z]+-[A-Z]+$")
DEFAULT_ID_PREFIX = "NUM"
NUMBER_WIDTH = 6
MAX_NUMBER = 10**NUMBER_WIDTH - 1


@dataclass(frozen=True, order=True)
class CanonId:
    namespace: str
    number: int

    def __str__(self) -> str:
        return format_id(self.namespace, self.number)


def parse_id(value: object) -> CanonId | None:
    """Return the parsed ID, or ``None`` if ``value`` is not a well-formed Canon ID."""

    if not isinstance(value, str):
        return None
    match = ID_PATTERN.match(value)
    if match is None:
        return None
    return CanonId(match.group(1), int(match.group(2)))


def format_id(namespace: str, number: int) -> str:
    if not NAMESPACE_PATTERN.match(namespace):
        raise ValueError(f"Not a Canon ID namespace: {namespace!r}")
    if not 0 < number <= MAX_NUMBER:
        raise ValueError(f"ID number out of range for {namespace}: {number}")
    return f"{namespace}-{number:0{NUMBER_WIDTH}d}"


def namespace_for_type(entity_type: str, id_prefix: str = DEFAULT_ID_PREFIX) -> str:
    """The namespace for an entity type, or ``NUM-REL`` for ``"Relationship"``.

    ``id_prefix`` replaces the leading ``NUM`` (synthetic test Canon uses
    ``FIX``, so a Character gets ``FIX-CHR-...`` instead of ``NUM-CHR-...``).
    """

    if entity_type == "Relationship":
        namespace = RELATIONSHIP_PREFIX
    else:
        try:
            namespace = PREFIX_BY_TYPE[entity_type]
        except KeyError as error:
            raise ValueError(f"No ID namespace is registered for type {entity_type!r}") from error
    if id_prefix != DEFAULT_ID_PREFIX:
        namespace = id_prefix + namespace[len(DEFAULT_ID_PREFIX):]
    return namespace


def id_prefix_of_directory(name: str) -> str | None:
    """The ``NUM-XXX-000000`` prefix of a ``<id>-<slug>`` record folder name, if any."""

    match = re.match(r"^([A-Z]+-[A-Z]+-\d{6})(?:-|$)", name)
    return match.group(1) if match else None
