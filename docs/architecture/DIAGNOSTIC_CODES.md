# Diagnostic Codes Reference (v0.35.0)

## What this is

Every `Diagnostic.code` a default Canon validator can produce, in one
place. Before v0.35.0, most validators reported every finding they
could produce under a single code (`Diagnostic.code = self.name`, the
validator's own registry id) -- distinguishing "id format is wrong"
from "duplicate display name" inside `IdentityValidator`, for example,
required parsing the diagnostic's free-text `message`, since both
shared the code `canon.identity`. `PublishPackagesStage`'s package
diagnostics (`PKG001`-`PKG011`, documented in
`docs/architecture/MULTI_PACKAGE_PUBLISHING.md`) were the one existing
counter-example: a real catalog of stable, per-finding codes a caller
could match on without string-parsing a message. v0.35.0 ("Diagnostics")
brings the twenty default Canon validators up to that same standard
and this document is the resulting catalog.

Not every validator needed splitting: eight of the twenty only ever
produce one *kind* of finding (`DuplicateIdValidator`,
`DuplicateSlugValidator`, `CharacterLifecycleValidator`,
`EntitySchemaValidator`, `IdOnlyReferenceValidator`,
`IllustrationValidator`, `DependencyGraphValidator`,
`OrphanedEntityValidator`) -- for those, `code == self.name` (the
validator's registry id) already was, and still is, a correct
per-finding code, since there is only one finding to distinguish from
nothing else. Those are listed below with a single code each, same as
before this version; nothing changed for them.

`self.name` (the validator's registry id -- see
`docs/architecture/CANON_VALIDATOR.md`) is a *different* thing from a
diagnostic's `code`, and stayed unchanged for every validator in this
version: it's what `ValidatorSummary`/`CanonValidatorRegistry` key on
to look up a validator's category and display name, and every code
below is still namespaced by starting with its owning validator's
`self.name` value, so the relationship between a code and its
validator is still directly readable from the code string itself.

## Structural (`ValidateCanonStage`'s first pass -- identity,
schema, and reference correctness)

### `canon.load-integrity` -- Load Integrity

One code per `CanonLoadErrorCode` the loader can report (excluding
`duplicate-id`, which is `DuplicateIdValidator`'s own concern below).
ERROR.

| Code | Meaning |
|---|---|
| `canon.load-integrity.missing-root` | The knowledge root itself doesn't exist. |
| `canon.load-integrity.read-error` | An `entity.yaml` exists but couldn't be read (permissions, I/O). |
| `canon.load-integrity.parse-error` | An `entity.yaml` exists but isn't valid YAML. |
| `canon.load-integrity.invalid-shape` | Parsed YAML isn't a mapping at the top level. |
| `canon.load-integrity.missing-id` | The entity has no `id` field. |
| `canon.load-integrity.missing-type` | The entity has no `type` field. |

### `canon.duplicate-id` -- Duplicate ID

| Code | Severity | Meaning |
|---|---|---|
| `canon.duplicate-id` | ERROR | Two entities declare the same canonical `id`. |

### `canon.schema` -- Entity Schema

| Code | Severity | Meaning |
|---|---|---|
| `canon.schema` | ERROR | An entity is missing a field its type requires (`REQUIRED_FIELDS_BY_TYPE`). |

### `canon.identity` -- Identity

| Code | Severity | Meaning |
|---|---|---|
| `canon.identity.bad-id-format` | ERROR | An entity's `id` doesn't match its type's expected `NUM-XXX-######` pattern. |
| `canon.identity.duplicate-display-name` | WARNING | Two entities of the same type share a display name (`name`/`title`). |

### `canon.law-1-identity-agreement` -- Canon Law #1 Agreement

| Code | Severity | Meaning |
|---|---|---|
| `canon.law-1-identity-agreement.slug-mismatch` | ERROR | The entity declares a `slug`, but its directory isn't exactly `<id>-<slug>`. |
| `canon.law-1-identity-agreement.legacy-directory-mismatch` | ERROR | The entity has no `slug` (pre-slug convention); its directory doesn't even start with its `id`. |

### `canon.duplicate-slug` -- Duplicate Slug

| Code | Severity | Meaning |
|---|---|---|
| `canon.duplicate-slug` | ERROR | Two entities of the same type share a `slug`. |

### `canon.law-3-id-only-references` -- Canon Law #3 References

| Code | Severity | Meaning |
|---|---|---|
| `canon.law-3-id-only-references` | ERROR | A `{id, type}`-shaped reference's `id` looks like a path instead of a bare canonical ID. |

### `canon.relationships` -- Relationship Integrity

| Code | Severity | Meaning |
|---|---|---|
| `canon.relationships.ontology-file-not-found` | ERROR | `knowledge/ontology/relationship-types.yaml` doesn't exist. |
| `canon.relationships.ontology-invalid-yaml` | ERROR | The ontology file exists but isn't valid YAML. |
| `canon.relationships.unknown-relationship-type` | ERROR | A relationship's `type` isn't declared in the ontology. |
| `canon.relationships.invalid-source-type` | ERROR | A relationship's declared source type isn't one the ontology allows for its `type`. |
| `canon.relationships.invalid-target-type` | ERROR | A relationship's declared target type isn't one the ontology allows for its `type`. |
| `canon.relationships.source-not-found` | ERROR | A relationship's `source.id` doesn't resolve to a real entity. |
| `canon.relationships.source-type-mismatch` | ERROR | A relationship's declared source type doesn't match the resolved entity's actual type. |
| `canon.relationships.target-not-found` | ERROR | A relationship's `target.id` doesn't resolve to a real entity. |
| `canon.relationships.target-type-mismatch` | ERROR | A relationship's declared target type doesn't match the resolved entity's actual type. |

### `canon.business-rules` -- Business Rules

| Code | Severity | Meaning |
|---|---|---|
| `canon.business-rules.missing-version` | ERROR | An entity has no `version`. |
| `canon.business-rules.character-missing-name` | ERROR | A Character has no `name`. |
| `canon.business-rules.character-missing-role-or-domain` | ERROR | A Character has neither `role` nor `mathematical_domain`. |
| `canon.business-rules.artifact-missing-purpose` | WARNING | An Artifact defines none of `purpose`/`abilities`/`educational_meaning`. |
| `canon.business-rules.book-missing-concepts` | WARNING | A Book defines no `educational_concepts`/`educational_focus`. |
| `canon.business-rules.relationship-self-reference` | ERROR | A relationship's `source` and `target` are the same entity. |
| `canon.business-rules.friend-of-not-bidirectional` | WARNING | A `FRIEND_OF` relationship doesn't set `relationship_properties.bidirectional: true`. |

### `canon.semantic` -- Semantic Rules

| Code | Severity | Meaning |
|---|---|---|
| `canon.semantic.status-not-canonical` | ERROR | An entity's `status` isn't `CANON`. |
| `canon.semantic.version-not-semver` | WARNING | An entity's `version` doesn't look like `MAJOR.MINOR.PATCH`. |
| `canon.semantic.missing-prerequisite` | ERROR | A `REQUIRES` relationship's target doesn't exist. |
| `canon.semantic.prerequisite-not-canonical` | WARNING | A `REQUIRES` relationship's target exists but isn't `CANON`. |

### `canon.cross-reference-integrity` -- Cross-Reference Integrity

| Code | Severity | Meaning |
|---|---|---|
| `canon.cross-reference-integrity.reference-not-found` | ERROR | A bare-ID-shaped field value doesn't resolve to any real entity. |
| `canon.cross-reference-integrity.reference-type-mismatch` | ERROR | A bare-ID-shaped field value resolves, but to an entity of a different type than its own prefix promises. |

### `canon.cross-book-consistency` -- Cross-Book Consistency

| Code | Severity | Meaning |
|---|---|---|
| `canon.cross-book-consistency.character-not-used-in-scenes` | WARNING | A Book declares a Character in `primary_characters` that no Scene belonging to it actually uses. |
| `canon.cross-book-consistency.location-not-used-in-scenes` | WARNING | A Book declares a Location in `primary_location` that no Scene belonging to it is actually set at. |

## Educational (`forge validate`'s second pass -- graph/query
correctness)

### `canon.semantics.dependency-cycle` -- Dependency Graph

| Code | Severity | Meaning |
|---|---|---|
| `canon.semantics.dependency-cycle` | ERROR | A cycle exists among ontology-declared `acyclic: true` relationship types. |

### `canon.semantics.orphaned-entity` -- Orphaned Entity

| Code | Severity | Meaning |
|---|---|---|
| `canon.semantics.orphaned-entity` | WARNING | An entity has zero relationships in either direction. |

### `canon.semantics.invalid-learning-path` -- Learning Path

| Code | Severity | Meaning |
|---|---|---|
| `canon.semantics.invalid-learning-path.missing-traversal` | ERROR | A relationship type is `acyclic: true` + `category: learning` but declares no `traversal`, silently breaking `learning_path()`/`prerequisites_of()` for it. |
| `canon.semantics.invalid-learning-path.query-graph-mismatch` | ERROR | A Concept has a real learning-traversal edge in the graph, but `prerequisites_of()` returns nothing for it -- the query layer disagreeing with the graph it queries. |

### `canon.lessons.orphan` -- Lesson Dependency

Owned by `numeria_forge.lessons.validator.LessonValidator` (not part
of this version's scope -- listed here only for completeness since it
runs by default). Single code, unchanged.

## Creative (`forge validate`'s third pass -- content-quality checks)

### `canon.illustration.missing` -- Illustration

| Code | Severity | Meaning |
|---|---|---|
| `canon.illustration.missing` | WARNING | A Character has no non-empty `artwork_prompt`. |

### `canon.semantics.story-structure` -- Story Structure

| Code | Severity | Meaning |
|---|---|---|
| `canon.semantics.story-structure.no-beginning` | WARNING | A story-traversal-connected component of Scenes has no Scene with zero outgoing story edges (every Scene follows another). |
| `canon.semantics.story-structure.no-ending` | WARNING | A story-traversal-connected component of Scenes has no Scene with zero incoming story edges (every Scene is followed by another). |
| `canon.semantics.story-structure.book-continuity-split` | WARNING | A Book's own Scenes are split across more than one disconnected `FOLLOWS_SCENE` chain. |

### `canon.character-lifecycle` -- Character Lifecycle

| Code | Severity | Meaning |
|---|---|---|
| `canon.character-lifecycle` | WARNING | A Character's `first_appearance.work_id` resolves to a real Book, but that Book's `primary_characters` doesn't list the Character back. |

### `canon.duplicate-concept` -- Duplicate Concept

| Code | Severity | Meaning |
|---|---|---|
| `canon.duplicate-concept.exact-name-duplicate` | ERROR | Two Concepts share the same normalized name. |
| `canon.duplicate-concept.near-duplicate-text` | WARNING | Two Concepts' `summary`/`kid_friendly_definition` text has ≥60% Jaccard word overlap. |

## Outside the default Canon validator set

`PublishPackagesStage`'s `PKG001`-`PKG011` (package planning/execution
diagnostics) and the `curriculum.*`/`extensions.*` codes
(`curriculum.grade-band-catalog-error`, `curriculum.unknown-grade-band`,
`curriculum.empty-grade-band`, `curriculum.unfilled-prerequisite`,
`curriculum.pacing.missing-duration`, `extensions.hook-error`,
`extensions.registration-error`) already had real per-finding codes
before this version and are documented in their own architecture docs
(`docs/architecture/MULTI_PACKAGE_PUBLISHING.md`,
`docs/architecture/CURRICULUM_COMPILER.md`,
`docs/architecture/EXTENSION_SYSTEM.md`) -- not repeated here.
