"""Dimension, format, and file-integrity validation for generated
`ArtworkTake` images -- one of the explicit v1 requirements in v0.67.0
("Artwork Generation Pipeline"), mirroring `numeria_forge.voice.validation`'s
duration/format validation for audio. Runs against every generated
image immediately after synthesis (`pipeline.generate_take()`), and
the resulting `ValidationResult` is persisted onto the `ArtworkTake`
record's own `validation:` block so a later `approve_take()` can
hard-gate on `validation.passed` without re-deriving anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SUPPORTED_FORMATS = ("png",)
MIN_DIMENSION_PX = 64
MAX_DIMENSION_PX = 4096
MIN_FILE_SIZE_BYTES = 64  # sanity floor -- catches an empty/truncated write
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25MB sanity ceiling

PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


@dataclass(frozen=True)
class ValidationResult:
    format_ok: bool
    dimensions_ok: bool
    file_integrity_ok: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return self.format_ok and self.dimensions_ok and self.file_integrity_ok

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "format_ok": self.format_ok,
            "dimensions_ok": self.dimensions_ok,
            "file_integrity_ok": self.file_integrity_ok,
            "reasons": list(self.reasons),
        }


def validate_image(
    *,
    format: str,
    width: int,
    height: int,
    image_bytes: bytes,
) -> ValidationResult:
    reasons: list[str] = []

    format_ok = format in SUPPORTED_FORMATS
    if not format_ok:
        reasons.append(
            f"format '{format}' is not supported "
            f"(supported: {', '.join(SUPPORTED_FORMATS)})"
        )

    dimensions_ok = (
        MIN_DIMENSION_PX <= width <= MAX_DIMENSION_PX
        and MIN_DIMENSION_PX <= height <= MAX_DIMENSION_PX
    )
    if not dimensions_ok:
        reasons.append(
            f"dimensions {width}x{height}px are outside the allowed range "
            f"[{MIN_DIMENSION_PX}, {MAX_DIMENSION_PX}]px per side"
        )

    file_size_bytes = len(image_bytes)
    size_ok = MIN_FILE_SIZE_BYTES <= file_size_bytes <= MAX_FILE_SIZE_BYTES
    signature_ok = format != "png" or image_bytes[:8] == PNG_SIGNATURE
    file_integrity_ok = size_ok and signature_ok

    if not size_ok:
        reasons.append(
            f"file size {file_size_bytes} bytes is outside the allowed range "
            f"[{MIN_FILE_SIZE_BYTES}, {MAX_FILE_SIZE_BYTES}] bytes"
        )
    if not signature_ok:
        reasons.append(
            "file does not start with a valid PNG signature -- the image "
            "data is corrupt or truncated"
        )

    return ValidationResult(
        format_ok=format_ok,
        dimensions_ok=dimensions_ok,
        file_integrity_ok=file_integrity_ok,
        reasons=tuple(reasons),
    )
