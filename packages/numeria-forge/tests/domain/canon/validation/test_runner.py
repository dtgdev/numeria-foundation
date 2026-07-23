from pathlib import Path

from numeria_forge.domain.canon.validation import CanonValidationRunner
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult


def write_entity(path: Path, **fields) -> None:
    path.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}: {value}" for key, value in fields.items()]
    (path / "entity.yaml").write_text("\n".join(lines), encoding="utf-8")


def write_ontology(knowledge_root: Path) -> None:
    ontology_dir = knowledge_root / "ontology"
    ontology_dir.mkdir(parents=True, exist_ok=True)
    (ontology_dir / "relationship-types.yaml").write_text(
        "version: 1.0.0\nstatus: CANON\nrelationship_types: {}\n",
        encoding="utf-8",
    )


def test_runner_reports_clean_canon(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        role="Detective",
        slug="derivative",
    )
    write_ontology(tmp_path)

    report = CanonValidationRunner().run(tmp_path)

    assert report.success is True
    assert report.entity_count == 1

    # v0.21.0 -- see test_validate_canon.py's comment: a single,
    # unconnected, artwork-prompt-less Character legitimately trips
    # the two new WARNING-severity default validators.
    assert report.errors == ()
    codes = {d.code for d in report.warnings}
    assert codes == {"canon.semantics.orphaned-entity", "canon.illustration.missing"}


def test_runner_reports_issues(tmp_path: Path) -> None:
    write_entity(
        tmp_path / "characters" / "wrong-dir",
        id="NUM-CHR-000001",
        type="Character",
        status="draft",
        version="1.0.0",
        name="Derivative",
    )
    write_ontology(tmp_path)

    report = CanonValidationRunner().run(tmp_path)

    assert report.success is False
    assert len(report.errors) > 0


def test_run_populates_validator_summaries_for_every_default_validator(
    tmp_path: Path,
) -> None:
    write_entity(
        tmp_path / "characters" / "NUM-CHR-000001-derivative",
        id="NUM-CHR-000001",
        type="Character",
        status="CANON",
        version="1.0.0",
        name="Derivative",
        role="Detective",
        slug="derivative",
    )
    write_ontology(tmp_path)

    report = CanonValidationRunner().run(tmp_path)

    assert len(report.validator_summaries) == 16
    ids = {s.id for s in report.validator_summaries}
    assert "canon.schema" in ids
    assert "canon.semantics.story-structure" in ids

    orphan_summary = next(
        s for s in report.validator_summaries
        if s.id == "canon.semantics.orphaned-entity"
    )
    assert orphan_summary.category == "educational"
    assert orphan_summary.warning_count == 1
    assert orphan_summary.error_count == 0
    assert orphan_summary.name == "Orphaned Entity"


class _UnregisteredValidator(CanonValidator):
    """A validator that was never registered anywhere -- exercises
    CanonValidationRunner's fallback for a validator the registry
    doesn't recognize."""

    @property
    def name(self) -> str:
        return "test.unregistered"

    def validate(self, context: ValidationContext) -> ValidationResult:
        return ValidationResult(validator=self.name, diagnostics=())


def test_unregistered_validator_falls_back_to_custom_category(
    tmp_path: Path,
) -> None:
    write_ontology(tmp_path)

    report = CanonValidationRunner(validators=(_UnregisteredValidator(),)).run(
        tmp_path
    )

    assert len(report.validator_summaries) == 1
    summary = report.validator_summaries[0]
    assert summary.id == "test.unregistered"
    assert summary.category == "custom"
    assert summary.name == "test.unregistered"  # falls back to the id
