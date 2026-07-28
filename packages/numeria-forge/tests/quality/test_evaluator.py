from __future__ import annotations

from pathlib import Path

from numeria_forge.quality.evaluator import (
    FAIL,
    FORMAT_NOT_ALLOWED_CODE,
    GENERATION_VALIDATION_FAILED_CODE,
    HEIGHT_BELOW_MINIMUM_CODE,
    MISSING_APPEARANCE_PROVENANCE_CODE,
    MISSING_COMPOSITION_PROVENANCE_CODE,
    MISSING_MEDIA_CODE,
    MISSING_OUTPUT_CHECKSUM_CODE,
    MISSING_PROMPT_CHECKSUM_CODE,
    MISSING_PROVIDER_METADATA_CODE,
    MISSING_STYLE_PROVENANCE_CODE,
    NO_EXTERNAL_PROVIDER_AUDIT_CODE,
    PASS,
    QUALITY_EVALUATOR_VERSION,
    WARNING,
    WIDTH_BELOW_MINIMUM_CODE,
    evaluate,
)
from numeria_forge.quality.resolver import (
    QUALITY_RESOLVER_VERSION,
    ResolvedArtworkQualityProfile,
)


def _profile(**overrides: object) -> ResolvedArtworkQualityProfile:
    fields: dict[str, object] = {
        "quality_profile_id": "NUM-ARTQ-000001",
        "name": "Numeria Storybook Artwork Quality",
        "minimum_width": 256,
        "minimum_height": 256,
        "allowed_formats": ("png",),
        "require_style_bible": True,
        "require_appearance_bible": True,
        "require_composition_bible": True,
        "require_prompt_checksum": True,
        "require_output_checksum": True,
        "version": QUALITY_RESOLVER_VERSION,
    }
    fields.update(overrides)
    return ResolvedArtworkQualityProfile(**fields)  # type: ignore[arg-type]


def _fully_provenanced_generation(**overrides: object) -> dict:
    generation = {
        "prompt_checksum": "sha256:" + "a" * 64,
        "style_bible_id": "NUM-STYLE-000001",
        "appearance_id": "NUM-APPEAR-000001",
        "composition_bible_id": "NUM-COMP-000001",
        "provider_id": "deterministic-render",
        "provider_version": "1.0",
    }
    generation.update(overrides)
    return generation


def _image(image_path: Path, **overrides: object) -> dict:
    image_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    image = {
        "format": "png",
        "width": 256,
        "height": 256,
        "checksum": "sha256:" + "b" * 64,
    }
    image.update(overrides)
    return image


def test_evaluate_fully_provenanced_take_passes(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=_fully_provenanced_generation(
            provider_metadata={"external_request_id": "req-123"}
        ),
        image=_image(image_path),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == PASS
    assert report.passed is True
    assert all(check.passed for check in report.checks)
    assert report.evaluator_version == QUALITY_EVALUATOR_VERSION
    assert report.quality_profile_id == "NUM-ARTQ-000001"


def test_evaluate_missing_external_audit_warns_only(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=_fully_provenanced_generation(),
        image=_image(image_path),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == WARNING
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert failing_codes == {NO_EXTERNAL_PROVIDER_AUDIT_CODE}
    audit_check = next(
        check for check in report.checks if check.code == NO_EXTERNAL_PROVIDER_AUDIT_CODE
    )
    assert audit_check.blocking is False


def test_evaluate_missing_provenance_and_checksums_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation={"provider_id": "deterministic-render", "provider_version": "1.0"},
        image=_image(image_path, checksum=""),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert MISSING_PROMPT_CHECKSUM_CODE in failing_codes
    assert MISSING_OUTPUT_CHECKSUM_CODE in failing_codes
    assert MISSING_STYLE_PROVENANCE_CODE in failing_codes
    assert MISSING_APPEARANCE_PROVENANCE_CODE in failing_codes
    assert MISSING_COMPOSITION_PROVENANCE_CODE in failing_codes
    assert NO_EXTERNAL_PROVIDER_AUDIT_CODE in failing_codes


def test_evaluate_disallowed_format_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "image.jpg"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=_fully_provenanced_generation(
            provider_metadata={"external_request_id": "req-123"}
        ),
        image=_image(image_path, format="jpg"),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert FORMAT_NOT_ALLOWED_CODE in failing_codes


def test_evaluate_below_minimum_dimensions_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(minimum_width=1536, minimum_height=1024),
        generation=_fully_provenanced_generation(
            provider_metadata={"external_request_id": "req-123"}
        ),
        image=_image(image_path, width=256, height=256),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert WIDTH_BELOW_MINIMUM_CODE in failing_codes
    assert HEIGHT_BELOW_MINIMUM_CODE in failing_codes


def test_evaluate_failed_generation_validation_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=_fully_provenanced_generation(
            provider_metadata={"external_request_id": "req-123"}
        ),
        image=_image(image_path),
        validation={"passed": False, "reasons": ["dimension mismatch"]},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert GENERATION_VALIDATION_FAILED_CODE in failing_codes


def test_evaluate_missing_media_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "does-not-exist.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=_fully_provenanced_generation(
            provider_metadata={"external_request_id": "req-123"}
        ),
        image={"format": "png", "width": 256, "height": 256, "checksum": "sha256:" + "b" * 64},
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert MISSING_MEDIA_CODE in failing_codes


def test_evaluate_missing_provider_metadata_fails(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    generation = _fully_provenanced_generation(
        provider_metadata={"external_request_id": "req-123"}
    )
    generation["provider_id"] = ""
    generation["provider_version"] = ""

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=generation,
        image=_image(image_path),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    assert report.status == FAIL
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert MISSING_PROVIDER_METADATA_CODE in failing_codes


def test_evaluate_scene_illustration_skips_appearance_check(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    generation = _fully_provenanced_generation(
        provider_metadata={"external_request_id": "req-123"}
    )
    del generation["appearance_id"]

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(),
        generation=generation,
        image=_image(image_path),
        validation={"passed": True, "reasons": []},
        take_kind="scene_illustration",
        image_path=image_path,
    )

    codes = {check.code for check in report.checks}
    assert MISSING_APPEARANCE_PROVENANCE_CODE not in codes
    assert report.status == PASS


def test_evaluate_unrequired_checks_are_not_run(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"

    report = evaluate(
        take_id="NUM-ARTTAKE-000001",
        profile=_profile(
            require_style_bible=False,
            require_appearance_bible=False,
            require_composition_bible=False,
            require_prompt_checksum=False,
            require_output_checksum=False,
        ),
        generation={"provider_id": "deterministic-render", "provider_version": "1.0"},
        image=_image(image_path, checksum=""),
        validation={"passed": True, "reasons": []},
        take_kind="portrait",
        image_path=image_path,
    )

    codes = {check.code for check in report.checks}
    assert MISSING_PROMPT_CHECKSUM_CODE not in codes
    assert MISSING_OUTPUT_CHECKSUM_CODE not in codes
    assert MISSING_STYLE_PROVENANCE_CODE not in codes
    assert MISSING_APPEARANCE_PROVENANCE_CODE not in codes
    assert MISSING_COMPOSITION_PROVENANCE_CODE not in codes
    # Only the advisory external-audit check should fail.
    failing_codes = {check.code for check in report.checks if not check.passed}
    assert failing_codes == {NO_EXTERNAL_PROVIDER_AUDIT_CODE}
    assert report.status == WARNING
