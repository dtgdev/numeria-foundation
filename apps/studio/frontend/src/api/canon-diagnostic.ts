// Shared across every creator flow's ValidationResult (v0.30.0 --
// "Canon Authoring"): one finding from the real Canon Validation
// Engine, run against a draft in-memory before anything is written to
// disk. See app/services/canon_validation.py's module docstring.
export interface CanonDiagnostic {
  severity: "info" | "warning" | "error";
  code: string;
  message: string;
  location: string | null;
}
