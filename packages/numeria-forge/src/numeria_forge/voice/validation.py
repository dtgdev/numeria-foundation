"""Duration and format validation for generated `VoiceTake` audio --
one of the eight explicit v1 requirements in v0.64.0 ("Voice
Generation Pipeline"): "duration and format validation". Runs against
every `GeneratedAudio` immediately after synthesis
(`pipeline.generate_take()`), and the resulting `ValidationResult` is
persisted onto the `VoiceTake` record's own `validation:` block so a
later `approve_take()` can hard-gate on `validation.passed` without
re-deriving anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SUPPORTED_FORMATS = ("wav",)
SUPPORTED_SAMPLE_RATES_HZ = (16000, 22050, 24000, 44100, 48000)
MIN_DURATION_SECONDS = 0.3
MAX_DURATION_SECONDS = 60.0


@dataclass(frozen=True)
class ValidationResult:
    format_ok: bool
    sample_rate_ok: bool
    duration_ok: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return self.format_ok and self.sample_rate_ok and self.duration_ok

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "format_ok": self.format_ok,
            "sample_rate_ok": self.sample_rate_ok,
            "duration_ok": self.duration_ok,
            "reasons": list(self.reasons),
        }


def validate_audio(
    *, format: str, sample_rate_hz: int, duration_seconds: float
) -> ValidationResult:
    reasons: list[str] = []

    format_ok = format in SUPPORTED_FORMATS
    if not format_ok:
        reasons.append(
            f"format '{format}' is not supported "
            f"(supported: {', '.join(SUPPORTED_FORMATS)})"
        )

    sample_rate_ok = sample_rate_hz in SUPPORTED_SAMPLE_RATES_HZ
    if not sample_rate_ok:
        reasons.append(
            f"sample rate {sample_rate_hz}Hz is not supported "
            f"(supported: {', '.join(str(r) for r in SUPPORTED_SAMPLE_RATES_HZ)})"
        )

    duration_ok = MIN_DURATION_SECONDS <= duration_seconds <= MAX_DURATION_SECONDS
    if not duration_ok:
        reasons.append(
            f"duration {duration_seconds}s is outside the allowed range "
            f"[{MIN_DURATION_SECONDS}, {MAX_DURATION_SECONDS}]s"
        )

    return ValidationResult(
        format_ok=format_ok,
        sample_rate_ok=sample_rate_ok,
        duration_ok=duration_ok,
        reasons=tuple(reasons),
    )
