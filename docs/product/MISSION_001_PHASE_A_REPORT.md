# Mission 001 — Phase A Investigation Report

**Date:** 2026-12-07
**Scope:** Read-only. No code changes, generation, or deployment performed.
**Baseline:** `docs/product/MISSION_001_PUBLISH_VECTOR.md` (Revision 1.2 + Final Amendment)

## 0. What was investigated

| Item | Finding |
| --- | --- |
| Repository | `dtgdev/numeria-foundation` on GitHub. `dtgdev/numeria` is empty. |
| Authoritative branch | `feature/world-studio`, tag `v6.0.0` (commit `3c2b33a`, 2026-08-09). Contains the Studio app (`apps/studio`) and engine (`packages/numeria-forge`). |
| `main` | Stale (2026-07-14). Has no application code and no Vector content. |
| Caveat | GitHub was last pushed 2026-08-09. If your local Numeria checkout has unpushed work, parts of this report may be out of date — see Finding 9. |

## 1. Summary

The engine for Sprint 001 already exists: scene illustration generation, takes with approve/publish history, a reference-image pipeline, and file-based persistence. **Four things block the first Vector illustration**, and none of them needs a new Studio:

1. **The provider's configured model has been retired.** The OpenAI adapter defaults to `gpt-image-1`, which OpenAI shut down on 2026-10-23. Its reference-image allowlist only includes retired or deprecated models, so switching to a current model without updating the allowlist would silently fall back to text-only generation.
2. **Vector has no scene illustration slots.** The Studio's scene illustration picker only lists existing `SceneArtwork` entities. None exist for Vector's scenes, and no code path creates them. This is the root cause of the navigation failure.
3. **Vector has no reference image.** The approved `Vector — Turnaround (Front)` artwork slot has zero takes (no image), and no `CharacterReferenceSet` exists for Vector. With nothing to send, character consistency would rely on prompt text alone.
4. **Reference images have never reached the model.** Across all 28 real OpenAI takes in the repo, none delivered reference images: 2 recorded `reference_images_supported: false` and 26 had no reference set. This is consistent with the previously observed problem of faces and clothing drifting between scenes.

Phase A **cannot pass yet**. Under Amendment 3, commercial rights are not cleared: `docs/LICENSE_POLICY.md` is an empty file, and the provider terms need a decision (Section 10).

## 2. Existing Vector story — S1

| Evidence | Detail |
| --- | --- |
| Book | `NUM-BOOK-000005` "Vector: Finding the Way Home", status CANON (`knowledge/books/NUM-BOOK-000005-vector-finding-the-way-home/entity.yaml`) |
| Character | `NUM-CHR-000012` Vector — "The Direction Scout" (`knowledge/characters/NUM-CHR-000012-vector/`) |
| Scenes linked to the book | 8 scenes, `NUM-SCN-000020` → `000027`, each with a prose `draft`, narrative/emotional beat, location and atmosphere |
| Orphan scene | `NUM-SCN-000019` "The Boy Who Always Knew the Way" has no `book:` link, and its story conflicts with the book (a "Cosmic Compass" versus the book's inner golden arrow). Likely a stale earlier version. **Decision needed: archive or exclude.** |
| Not present | No `ScenePlan`, `BookPage`, narration, or `CharacterAppearance` / `CharacterDNA` for Vector |
| Audience conflict | The book entity has `target_age: 14–18`, while the baseline describes a children's storybook. This affects R4, R5 and format. **Decision needed.** |

S1 should pass once the story is surfaced in the Studio. The data is intact and not duplicated.

## 3. Existing artwork

| Evidence | Detail |
| --- | --- |
| Vector images | **None.** No take for any Vector scene or for Vector's character slot. |
| `NUM-ARTWORK-000017` Vector — Turnaround (Front) | Marked `approval_status: approved` but has no take or image file. It contains a prompt only. |
| Repository-wide | 54 take directories: 26 `deterministic-render` placeholders (256 px) and 28 real `openai-artwork` / `gpt-image-1` images (1024 px), all for Book 1 characters and scenes. |

## 4. Navigation — S2

Root cause: `ArtworkAuthoringService.list_scene_illustration_targets()` (`apps/studio/backend/app/services/artwork_authoring_service.py`) builds the scene picker from existing CANON `SceneArtwork` entities only. Book 1's six slots (`knowledge/scene-artwork/`) were authored by hand. There is no UI or backend action that creates a slot for a scene, so Vector's scenes can never appear in the picker.

**Smallest fix:** author 8 `SceneArtwork` slots for `NUM-SCN-000020`–`027`, following the existing pattern (data only, no code). A "create illustration slot" action can come later if S2 testing shows it's needed.

## 5. Artwork engine

| Capability | Status | Evidence |
| --- | --- | --- |
| Scene illustration generation | Exists | `numeria_forge/artwork/pipeline.py::generate_scene_take()` |
| Governed prompt from Scene + Style Bible + Composition Bible | Exists | `artwork/prompt.py::build_scene_prompt()` |
| Approve / publish / reject takes | Exists | `approve_take()`, `publish_take()` |
| Real provider | Exists, **misconfigured** | `generation/providers/openai_artwork.py`: `DEFAULT_MODEL = "gpt-image-1"` (retired), `DEFAULT_SIZE = "1024x1024"`, `max_resolution=(1536, 1536)` |
| Studio surface | Exists | `ArtworkStudio`, `GenerationProvidersStudio`, `components/artwork/*` (23 Studios already, so no new Studio is needed) |

## 6. Character references — S4 (critical)

The mechanism is real. `generate_scene_take()` resolves the active `CharacterReferenceSet` for each scene participant, and the OpenAI adapter sends those images through `client.images.edit(image=[...])` when the model is in `MODELS_SUPPORTING_REFERENCE_IMAGES`.

What blocks it:

- `MODELS_SUPPORTING_REFERENCE_IMAGES = {"gpt-image-1", "gpt-image-1-mini", "dall-e-2"}` contains no current model.
- Vector has no reference set and no published image to build one from.
- The only reference set in the repo (`NUM-CHARREF-000001`, Detective Derivative) points to take `NUM-ARTTAKE-000088`, which **does not exist in the repository**.
- Historical evidence: 0 of 28 real takes received reference images.

**Prerequisite for S4:** generate and approve a Vector reference image (turnaround), publish it, then create Vector's `CharacterReferenceSet` in the existing Character Appearance Studio (`CharacterReferenceSetSection.tsx`). These generations happen **before** the nine-attempt certification. They need separate authorization and should be recorded separately.

## 7. Mathematical symbols

Symbols exist only as prompt text. There is no overlay, compositing or symbol validation stage. Vector's symbol is an arrow whose length and angle carry meaning, and some scenes are explicitly mathematical (for example `NUM-SCN-000024` "Three Arrows in the Clearing", which depicts vector combination). An image model cannot guarantee correct geometry. **Recommendation:** treat diagram-critical scenes as candidates for deterministic overlays (Amendment 1), and avoid them in the first three-scene certification.

## 8. Version management — S5 / S6

| Gate | Status | Evidence |
| --- | --- | --- |
| S6 Version restoration | **Supported by existing infrastructure.** Takes are append-only. `publish_take()` publishes an approved take and unpublishes its siblings without deleting them, and updates `SceneArtwork.published_take`. The UI has `VersionHistoryDots`. | `pipeline.py:2044–2130` |
| S5 Targeted revision | **Not supported.** "Regenerate" records `regenerated_from_take_id` for provenance, but the previous image is not sent to the model. Each regeneration is a fresh text-only generation. | `openai_artwork.py` has no reference to the prior take |

Per the baseline: S6 stays in Sprint 001 and S5 moves to Sprint 002, unless the provider update (Finding 1) makes an edit-from-previous-take a small change.

## 9. Persistence — S7

Design: Canon is file-based. Each take is `knowledge/artwork-takes/<id>/entity.yaml` plus `image.png` with checksums, linked by `USES_ARTWORK_TAKE` / `HAS_ARTWORK_TAKE` relationships. Production job history is under `var/`, which is intentionally gitignored.

**Defect — lost or unpushed creative work:** the repository references takes that are not in it:

- `NUM-CHARREF-000001` → `NUM-ARTTAKE-000088` (missing)
- `NUM-SCNART-000001.published_take` → `NUM-ARTTAKE-000059` (missing)
- Take IDs 54–64 and 66+ are absent.

`scripts/validate_all.py` does not detect these broken pointers. It currently fails on an unrelated duplicate name: `NUM-APPEAR-000004`, "Darius Delta". Either the images live only on your local machine, or they were lost. **Action:** check your local checkout before any Vector generation, and add a dangling-reference check (for the "Lost creative work = 0" metric).

## 10. Generation economics — S8

- Takes record prompt, seed, size, checksums and model, but **not cost or latency**. S8 needs a small provenance addition (token usage from the API response, plus wall-clock duration).
- Historical `gpt-image-1` prices for comparison: $0.016 (low) to $0.25 (high) per 1024×1536 image (OpenAI model page).
- OpenAI now points migrations to **GPT-Image-2.5 Sunburst** (`gpt-image-2.5-sunburst-2026-09-08`): $30 per 1M image output tokens, supports the images/edits endpoint, and accepts up to 16 reference images per request (OpenRouter listing). OpenAI has not published a per-image estimate for 2.5, so cost must be **measured** during the certification, which is what S8 requires anyway.
- **Model decision needed:** Sunburst (precision, slower) or Flare (faster), and which quality tier.

## 11. Commercial rights — Amendment 3 (blocking)

- OpenAI Business Terms (API): to the extent permitted by law, the customer owns Output, and OpenAI assigns its rights in Output to the customer. Caveats: other users may receive similar output, the customer is responsible for checking Output, and the customer must not infringe third-party rights and indemnifies OpenAI for violations.
- Not yet verified: copyright registrability of AI-generated art (jurisdiction-dependent), print and distribution platform policies on AI-generated content and disclosure, and rights to the reference images (they will be generated by the same provider, so the same terms apply).
- `docs/LICENSE_POLICY.md` is **empty** (0 bytes).
- **Status: open.** Production generation stays blocked until you record a decision, ideally after a brief legal review.

## 12. Export — R7 / R8

| Item | Current | Baseline (Amendment 2) |
| --- | --- | --- |
| PDF page | US Letter 8.5×11 in (612×792 pt), fixed | 8×10 in + 0.125 in bleed |
| Image placement | Inside 48 pt margins, top ~55% of the page | Full-bleed capable |
| Bleed / trim / safe area | None | Required |
| Image resolution | Provider max 1536 px; no upscaler in the artwork pipeline | 2,475×3,075 px |
| PNG support | 8-bit RGB only (`books/pdf.py`); RGBA output would be rejected | Must accept provider output |

Digital PDF export works today. Print-ready export (R8) needs real work, but it does **not** block Sprint 001. Generate at portrait aspect (for example 1024×1536 or the model's nearest portrait size) to preserve the option.

## 13. Minimum implementation plan for Sprint 001 (requires approval)

| # | Change | Type | Unblocks |
| --- | --- | --- | --- |
| 1 | Recover or confirm the missing takes from your local checkout | Data recovery | S7, trust |
| 2 | Archive or exclude orphan scene `NUM-SCN-000019`; confirm the target age | Decision | S1, R4/R5 |
| 3 | Update the OpenAI adapter: current default model, reference allowlist, portrait size | Small code + tests | S3, S4 |
| 4 | Record token usage and latency in take provenance | Small code + tests | S8 |
| 5 | Author 8 `SceneArtwork` slots for Vector scenes 020–027 | Data only | S2, S3 |
| 6 | Generate, approve and publish a Vector reference turnaround; create Vector's `CharacterReferenceSet` | **Paid generation**, existing UI | S4 |
| 7 | Run the three-scene certification (≤ 9 attempts) | **Paid generation** | S4, Milestone 1 |

Steps 6 and 7 need paid-generation authorization **and** a cleared rights decision (Amendment 3).

**Suggested certification scenes** (different environments, no diagram-critical geometry): `NUM-SCN-000021` Into the River, `NUM-SCN-000022` The Silver Bird, `NUM-SCN-000026` Following the True Path. Note: the silver bird is not a Canon character and has no references, so only Vector's identity is certified.

## 14. Decisions needed from Dawit

1. Where are takes `000054`–`000064`, `000066`–`000088`? (Check your local checkout.)
2. Is `NUM-SCN-000019` archived?
3. Target audience: ages 14–18 (as recorded) or a children's storybook (as in the baseline)?
4. Image model: GPT-Image-2.5 Sunburst or Flare, and quality tier?
5. Rights: accept the OpenAI Business Terms position, or get a legal review first?
6. Approve implementation steps 1–5 (no paid generation)?

## Sources

- OpenAI, GPT Image 1 model page (shutdown notice and pricing): https://developers.openai.com/api/docs/models/gpt-image-1
- OpenAI, GPT-Image-2.5 Sunburst model page: https://developers.openai.com/api/docs/models/gpt-image-2.5-sunburst
- OpenRouter, GPT Image 2.5 Sunburst (reference image limits): https://openrouter.ai/models/openai/gpt-image-2.5-sunburst
- OpenAI Business Terms: https://openai.com/policies/business-terms
