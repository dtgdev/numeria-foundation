# Numeria — Mission 001: Publish *Vector: Finding the Way Home*

**Revision:** 1.2 (Final Execution Baseline) + Final Amendment (Amendments 1–3)
**Status:** Approved and frozen — 2026-12-07
**Approver:** Dawit (final creative authority)

> No Revision 1.3. No additional planning cycles. From here on, decisions are driven by implementation evidence.
> First milestone: **three consistent, approved Vector scene illustrations.**

---

## Mission

Publish *Vector: Finding the Way Home* (`NUM-BOOK-000005`) and validate Numeria's commercial potential.

**Development philosophy:** Reuse what exists, fix what prevents creative progress, and measure success through actual creative outcomes.

---

## 1. Phase A — Read-only investigation

No implementation or paid generation is authorized during this phase.

| Investigation | Required evidence |
| --- | --- |
| Existing Vector story | Authoritative book ID, manuscript, chapters and scenes |
| Existing artwork | Approved images, unpublished versions and missing illustrations |
| Navigation | Exact steps and defects preventing scene artwork creation |
| Artwork engine | Existing generation capabilities and provider configuration |
| Character references | Whether actual reference images reach the generation model |
| Mathematical symbols | How symbols are generated, preserved and validated |
| Version management | Existing revision, regeneration and restoration capabilities |
| Persistence | How artwork is saved and linked to scenes |
| Generation economics | Provider pricing, resolution and expected latency |
| Commercial rights | Applicable provider terms and usage restrictions |
| Export capabilities | Supported dimensions, formats and print requirements |

**Phase A exit conditions:**

1. An evidence-backed report identifying the smallest changes required to complete Sprint 001.
2. Commercial rights verified (see Amendment 3). Unresolved rights block production artwork generation.

The implementation schedule is determined after this investigation.

---

## 2. Phase B — Sprint 001

### Mandatory gates

| Gate | Pass criteria |
| --- | --- |
| S1 — Story recovery | Open Vector's existing story without creating duplicate entities. |
| S2 — Scene navigation | A first-time tester locates the artwork action for a selected scene within 60 seconds, without assistance. |
| S3 — Artwork generation | Generate, approve and link an illustration to the correct scene. |
| S4 — Character consistency | Approve illustrations across three different scenes within three attempts per scene. |
| S7 — Persistence | Approved artwork remains correctly linked after closing and reopening Numeria. |
| S8 — Economics | Record every generation attempt, cost, latency and rejection reason. |

### Conditional gates

| Gate | Pass criteria | Scope |
| --- | --- | --- |
| S5 — Targeted revision | Modify lighting, composition or another requested detail while preserving character identity. | Include if supported by existing infrastructure. |
| S6 — Version restoration | Restore a previous illustration without losing subsequent versions. | Include if supported by existing infrastructure. |

If S5 or S6 requires substantial new development, move it to Sprint 002. Existing artwork must still be protected from destructive overwrites.

---

## 3. Character consistency certification

Highest-priority technical risk.

Before generation begins, select three existing scenes from Vector's manuscript with meaningfully different environments, poses or actions. Only actual Vector artwork is used in the certification.

| Characteristic | A | B | C |
| --- | --- | --- | --- |
| Facial identity | | | |
| Body proportions | | | |
| Signature clothing | | | |
| Canonical colors | | | |
| Distinctive accessories | | | |
| Mathematical symbol accuracy | | | |

**Certification rules**

- Maximum three generation attempts per scene; maximum nine total.
- All attempts recorded, including rejected images.
- No cherry-picking outside the recorded test.
- All applicable identity characteristics must pass.
- Dawit provides final artistic approval.
- If mathematical symbols cannot be reliably generated, investigate deterministic vector graphics or compositing overlays. Mathematical correctness must not depend entirely on image-model accuracy.

### Amendment 1 — Failure protocol

If the three-scene certification fails:

- Stop artwork production.
- Preserve all generated images and test evidence.
- Do not exceed the nine-attempt limit.
- Investigate reference-image delivery, provider limitations, trained character models or deterministic compositing.
- Obtain approval for remediation before restarting certification.

---

## 4. Publication format

### Amendment 2 — Print-ready artwork specifications

| Specification | Baseline |
| --- | --- |
| Book format | Illustrated educational storybook |
| Orientation | Portrait |
| Trim size | 8 × 10 in |
| Bleed | 0.125 in on each edge, subject to publisher requirements |
| Canvas including bleed | 8.25 × 10.25 in |
| Target resolution | 300 PPI |
| Trim dimensions | 2,400 × 3,000 px |
| Dimensions including bleed | 2,475 × 3,075 px |
| Upscaling | Verify existing capabilities during Phase A |
| Composition | Keep important character details within the publisher's safe area |
| Digital edition | PDF initially |
| Print edition | Publisher-compliant PDF |

Final dimensions must be confirmed against the selected publishing service before production generation.

---

## 5. Creative productivity metrics

| Metric | Initial target |
| --- | --- |
| Time to locate artwork action | Under 60 seconds |
| Attempts per approved illustration | No more than 3 |
| Generation latency | Measure actual baseline |
| Cost per approved illustration | Measure actual baseline |
| Lost creative work | Zero |
| Incorrect scene associations | Zero |
| Developer intervention during creation | Zero |

---

## 6. Release gates — Publish Vector

| Gate | Acceptance criteria |
| --- | --- |
| R1 | Mandatory Sprint 001 gates pass. |
| R2 | Complete manuscript approved. |
| R3 | All required illustrations approved. |
| R4 | Mathematical accuracy and age appropriateness approved by a designated mathematics reviewer. |
| R5 | Children's content safety review completed. |
| R6 | Commercial usage rights verified before production generation begins (enforced as a Phase A exit condition — Amendment 3). |
| R7 | Digital book exported and visually inspected. |
| R8 | Print-ready book meets selected publisher specifications. |
| R9 | Vector commercially published. |
| R10 | At least 8 of 10 external creators complete a 6–8 scene illustrated story without developer assistance. |
| R11 | Willingness to pay demonstrated through a paid pilot or pre-sales. |

Reviewers: Dawit is the initial mathematical and creative reviewer. An independent educator reviews the finished book before commercial publication (not yet identified).

### Amendment 3 — Commercial rights as a blocking gate

Phase A cannot pass until the following are verified:

- Commercial usage rights for generated artwork.
- Rights to use canonical character reference images.
- Provider licensing terms and applicable restrictions.
- Suitability of generated assets for digital and print publication.

Unresolved commercial rights block production artwork generation.

---

## 7. Commercial roadmap

1. **Prove the technology** — three consistent, approved Vector illustrations.
2. **Prove the product** — publish Vector entirely through Numeria.
3. **Prove the market** — external creator testing, pricing feedback and paid pilots.
4. **Build the intellectual property** — expand the Numeria Universe based on demonstrated demand.
5. **Scale the business** — subscription revenue, educational partnerships and publishing licenses.

## 8. Priorities

| Priority | Deliverable |
| --- | --- |
| P0 | Effortless scene artwork creation |
| P0 | Character consistency certification |
| P0 | Commercial artwork rights verification |
| P1 | Publish Vector |
| P2 | External creator validation |
| P2 | First paying customers |
| P3 | Expand the Numeria book collection |
| P4 | Scale the commercial platform |

## 9. Non-negotiable engineering constraints

- Reuse existing infrastructure before introducing anything new.
- Preserve existing manuscripts, characters and artwork.
- Never silently overwrite creative work.
- Do not create duplicate Canon entities.
- Do not introduce another Studio unless absolutely necessary.
- Do not claim success based solely on automated tests.
- Do not incur paid generation costs or deploy without authorization.

## 10. Execution authorization

| Activity | Status |
| --- | --- |
| Revision 1.2 baseline | Frozen |
| Read-only repository investigation | Authorized — report: `MISSION_001_PHASE_A_REPORT.md` |
| Architecture expansion | On hold |
| Code modifications | Awaiting findings and approval |
| Paid artwork generation | Not authorized |
| Deployment | Not authorized |
| Commercial publication | Awaiting certification |
