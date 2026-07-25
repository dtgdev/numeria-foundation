from __future__ import annotations

from pathlib import Path

from numeria_forge.diagnostics import Severity
from numeria_forge.domain.canon import Canon
from numeria_forge.domain.canon.validation.voice import (
    INCOMPLETE_VOICE_BLOCK_CODE,
    LINE_AMBIGUOUS_CODE,
    LINE_APPROVAL_CODE,
    VoiceValidator,
)

from .conftest import context_for, make_entity


def _character(
    canon: Canon,
    character_id: str = "NUM-CHR-000001",
    **extra,
) -> None:
    canon.entities[character_id] = make_entity(
        character_id,
        "Character",
        f"knowledge/characters/{character_id}/entity.yaml",
        name="Detective Derivative",
        **extra,
    )


def _has_voice_line_relationship(
    canon: Canon,
    rel_id: str,
    character_id: str,
    voice_line_id: str,
) -> None:
    canon.entities[rel_id] = make_entity(
        rel_id,
        "HAS_VOICE_LINE",
        f"knowledge/relationships/{rel_id}/entity.yaml",
        source={"id": character_id, "type": "Character", "name": "A Character"},
        target={"id": voice_line_id, "type": "VoiceLine", "name": "A Voice Line"},
    )


def test_voice_line_with_relationship_produces_no_diagnostics(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-VOICE-000001"] = make_entity(
        "NUM-VOICE-000001",
        "VoiceLine",
        "knowledge/voice/NUM-VOICE-000001/entity.yaml",
        name="Signature Line",
        character={"id": "NUM-CHR-000001"},
        approval_status="draft",
    )
    _has_voice_line_relationship(
        canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-VOICE-000001"
    )

    result = VoiceValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_voice_line_without_relationship_is_flagged_orphaned(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-VOICE-000001"] = make_entity(
        "NUM-VOICE-000001",
        "VoiceLine",
        "knowledge/voice/NUM-VOICE-000001/entity.yaml",
        name="Signature Line",
        character={"id": "NUM-CHR-000001"},
        approval_status="draft",
    )

    result = VoiceValidator().validate(context_for(canon))

    assert not result.success
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0].severity is Severity.WARNING
    assert result.diagnostics[0].code == VoiceValidator().name


def test_unapproved_line_slot_is_flagged(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)
    canon.entities["NUM-VOICE-000001"] = make_entity(
        "NUM-VOICE-000001",
        "VoiceLine",
        "knowledge/voice/NUM-VOICE-000001/entity.yaml",
        name="Signature Line",
        character={"id": "NUM-CHR-000001"},
        approval_status="draft",
        line_slot=True,
    )
    _has_voice_line_relationship(
        canon, "NUM-REL-000001", "NUM-CHR-000001", "NUM-VOICE-000001"
    )

    result = VoiceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert LINE_APPROVAL_CODE in codes


def test_two_approved_line_slots_for_one_character_is_ambiguous(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)

    for suffix in ("000001", "000002"):
        voice_id = f"NUM-VOICE-{suffix}"
        canon.entities[voice_id] = make_entity(
            voice_id,
            "VoiceLine",
            f"knowledge/voice/{voice_id}/entity.yaml",
            name="Signature Line",
            character={"id": "NUM-CHR-000001"},
            approval_status="approved",
            line_slot=True,
        )
        _has_voice_line_relationship(
            canon, f"NUM-REL-{suffix}", "NUM-CHR-000001", voice_id
        )

    result = VoiceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert LINE_AMBIGUOUS_CODE in codes


def test_character_voice_block_missing_signature_line_is_flagged(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(canon, voice={"archetype": "curious noir detective"})

    result = VoiceValidator().validate(context_for(canon))

    codes = {d.code for d in result.diagnostics}
    assert INCOMPLETE_VOICE_BLOCK_CODE in codes


def test_character_voice_block_with_signature_line_is_not_flagged(
    tmp_path: Path,
) -> None:
    canon = Canon(root=tmp_path)
    _character(
        canon,
        voice={
            "archetype": "curious noir detective",
            "signature_line": "Every change leaves a slope behind.",
        },
    )

    result = VoiceValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()


def test_character_without_voice_block_is_not_flagged(tmp_path: Path) -> None:
    canon = Canon(root=tmp_path)
    _character(canon)

    result = VoiceValidator().validate(context_for(canon))

    assert result.success
    assert result.diagnostics == ()
