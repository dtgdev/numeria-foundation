"""Every Canon-writing route, made to succeed (Canon Write Access
Hardening §5.1 item 5, "the capable role succeeds").

:data:`STEPS` walks all 73 routes of Appendix A in dependency order, as
the signed-in synthetic owner, with valid bodies. Each step asserts the
route's success status, the result it returns, and that the Canon test
root actually changed. :func:`seed` adds the synthetic records no route
creates (a galaxy, a constellation, a reel, ...). Synthetic ``FIX`` data
only, under the OS temp folder.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

import synthetic_foundation as fx

HERO = "NUM-CHR-000001"
REQUIRED_ROLES = ("front_portrait",)
SCENE = "NUM-SCN-000001"
BOOK = "NUM-BOOK-000001"


# ------------------------------------------------------------------ helpers


def canon_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for folder in (root / "knowledge", root / "canon-integrity"):
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.name != ".write.lock":
                digest.update(str(path.relative_to(root)).encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()


def _write(root: Path, folder: str, data: dict) -> None:
    path = root / "knowledge" / folder / "entity.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def seed(root: Path) -> None:
    """Synthetic records that no Canon-writing route creates."""

    _write(root, "world", fx._base("NUM-WLD-000001", "World", name="FIX World", summary="A synthetic world."))
    # A DRAFT galaxy and constellation, to walk Approve -> Publish -> Revise.
    _write(root, "galaxies/NUM-GLX-000001-fix-galaxy", {
        **fx._base("NUM-GLX-000001", "Galaxy", name="FIX Galaxy", slug="fix-galaxy"),
        "status": "DRAFT", "display_name": "FIX Galaxy", "description": "A synthetic galaxy.",
        "branch": "Number", "visual_identity": {"primary_color": "#2878C8", "secondary_color": "#F0C040"},
        "camera_anchor": {"x": 0, "y": 0}, "default_zoom": 1, "created": "2026-01-01",
    })
    _write(root, "constellations/NUM-CST-000001-fix-constellation", {
        **fx._base("NUM-CST-000001", "Constellation", name="FIX Constellation", slug="fix-constellation"),
        "status": "DRAFT", "galaxy": "fix-galaxy", "display_name": "FIX Constellation",
        "description": "A synthetic constellation.", "camera_anchor": {"x": 1, "y": 1}, "created": "2026-01-01",
    })
    # A reel to direct, and a scene illustration requirement to fulfil.
    _write(root, "reels/NUM-REEL-000001-fix-reel", fx._base(
        "NUM-REEL-000001", "Reel", name="FIX Reel", slug="fix-reel", book={"id": BOOK},
    ))
    _write(root, "scene-artwork/NUM-SCNART-000001-fix-scene-art", fx._base(
        "NUM-SCNART-000001", "SceneArtwork", name="FIX Scene Art", slug="fix-scene-art",
        scene={"id": SCENE}, category="illustration", artwork_slot=True,
    ))
    # A second, finished book to produce and release: one written scene.
    _write(root, "books/NUM-BOOK-000002-fix-release-book", fx._base(
        "NUM-BOOK-000002", "Book", name="FIX Release Book", title="FIX Release Book", slug="fix-release-book",
        page_ids=["NUM-BOOKPAGE-000001"],
    ))
    _write(root, "book-pages/NUM-BOOKPAGE-000001-fix-page-one", fx._base(
        "NUM-BOOKPAGE-000001", "BookPage", name="FIX Page One", slug="fix-page-one",
        book={"id": "NUM-BOOK-000002"}, page_number=1, scene={"id": "NUM-SCN-000002"},
    ))
    for rel_id, rel_type, source, source_type, target, target_type in (
        ("NUM-REL-000901", "HAS_BOOK_PAGE", "NUM-BOOK-000002", "Book", "NUM-BOOKPAGE-000001", "BookPage"),
        ("NUM-REL-000902", "COMPOSES_SCENE", "NUM-BOOKPAGE-000001", "BookPage", "NUM-SCN-000002", "Scene"),
    ):
        _write(root, f"relationships/{rel_id}-{rel_type.lower()}", fx._base(
            rel_id, rel_type, source={"id": source, "type": source_type}, target={"id": target, "type": target_type},
        ))
    _write(root, "scenes/NUM-SCN-000002-fix-finished", fx._base(
        "NUM-SCN-000002", "Scene", name="FIX Finished Scene", slug="fix-finished", book={"id": "NUM-BOOK-000002"},
        summary="FIX the synthetic hero finishes counting.", draft="FIX one, two, three -- done.",
        participants=[HERO],
    ))
    _write(root, "relationships/NUM-REL-000900-part-of-book", fx._base(
        "NUM-REL-000900", "PART_OF_BOOK",
        source={"id": "NUM-SCN-000002", "type": "Scene"}, target={"id": "NUM-BOOK-000002", "type": "Book"},
    ))
    # Identity evaluation needs the one default continuity profile.
    _write(root, "character-continuity-profiles/NUM-CHARCONT-000001-fix-continuity", fx._base(
        "NUM-CHARCONT-000001", "CharacterContinuityProfile", name="FIX Continuity", slug="fix-continuity",
        is_default=True, thresholds={"pass": 0.8, "review": 0.5},
        policy={"require_reference_set": False, "block_reel_publish_on_failure": False, "allow_manual_override": True},
        locked_traits=["hair", "eyes"],
    ))
    hero = root / "knowledge" / "characters" / "NUM-CHR-000001-fix-hero" / "entity.yaml"
    data = yaml.safe_load(hero.read_text(encoding="utf-8"))
    data["artwork_prompt"] = "FIX synthetic hero in a plain storybook style."
    hero.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    for scene in (root / "knowledge" / "scenes").glob("NUM-SCN-000001-*/entity.yaml"):
        data = yaml.safe_load(scene.read_text(encoding="utf-8"))
        data.setdefault("summary", "FIX the synthetic hero counts stars on a hill.")
        scene.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


CALLED: list[int] = []


def _check_route_number(number: int, method: str, path: str) -> None:
    """The URL really is Appendix A route ``number``, so the walk can't
    quietly exercise the wrong route."""

    import re

    from fastapi.routing import APIRoute

    from app.core.route_registry import canon_route
    from app.main import app

    for route in app.routes:
        if isinstance(route, APIRoute) and method in route.methods:
            pattern = "^" + re.sub(r"\{[^}]+\}", "[^/]+", route.path) + "$"
            if re.match(pattern, path):
                entry = canon_route(method, route.path)
                assert entry is not None and entry.number == number, (number, method, path, route.path)
                return
    raise AssertionError(f"#{number}: no route matches {method} {path}")


def call(ctx: dict, number: int, method: str, path: str, *, expect: int, json=None, files=None, data=None, writes=True):
    """Send one Appendix A route as the owner and check it succeeded."""

    root: Path = ctx["root"]
    before = canon_digest(root)
    kwargs = {}
    if json is not None:
        kwargs["json"] = json
    if files is not None:
        kwargs["files"] = files
    if data is not None:
        kwargs["data"] = data
    _check_route_number(number, method, path)
    response = ctx["client"].request(method, path, **kwargs)
    assert response.status_code == expect, f"#{number} {method} {path}: {response.status_code} {response.text[:800]}"
    if writes:
        assert canon_digest(root) != before, f"#{number} {method} {path} succeeded but changed no Canon file"
    CALLED.append(number)
    return response.json() if response.content else None


def record(ctx: dict, canon_id: str) -> dict:
    """The entity.yaml written for ``canon_id`` in the synthetic root."""

    for path in (ctx["root"] / "knowledge").rglob("entity.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if data.get("id") == canon_id:
            return data
    raise AssertionError(f"no record {canon_id}")


STEPS: list[tuple[int, object]] = []


def step(number: int):
    def register(fn):
        STEPS.append((number, fn))
        return fn

    return register


# ------------------------------------------------------------ Creator (43-47)


@step(43)
def publish_character(ctx):
    out = call(ctx, 43, "POST", "/api/creator/characters/publish", expect=201, json={
        "name": "FIX Walker", "role": "FIX guide", "summary": "A synthetic character for route tests.",
        "personality": ["curious"], "power": "FIX counting", "educational_mission": "Shows synthetic counting.",
    })
    ctx["char"] = out["id"]
    assert out["id"].startswith("NUM-CHR-")


@step(44)
def publish_concept(ctx):
    out = call(ctx, 44, "POST", "/api/creator/concepts/publish", expect=201, json={
        "name": "FIX Halving", "summary": "A synthetic concept.", "formal_definition": "FIX formal.",
        "kid_friendly_definition": "FIX friendly.", "real_world_examples": [], "related_concepts": [],
    })
    assert out["id"].startswith("NUM-CON-")


@step(45)
def publish_relationship(ctx):
    out = call(ctx, 45, "POST", "/api/creator/relationships/publish", expect=201, json={
        "type": "LIVES_AT", "source": ctx["char"], "target": "NUM-LOC-000001",
    })
    assert out["id"].startswith("NUM-REL-")


@step(46)
def publish_scene(ctx):
    out = call(ctx, 46, "POST", "/api/creator/scenes/publish", expect=201, json={
        "name": "FIX Route Scene", "summary": "A synthetic scene.", "participants": [HERO], "concepts": [],
    })
    ctx["scene"] = out["id"]
    assert out["id"].startswith("NUM-SCN-")


@step(47)
def publish_region(ctx):
    out = call(ctx, 47, "POST", "/api/creator/world/regions/publish", expect=201, json={
        "name": "FIX Valley", "domain": "Number", "summary": "A synthetic region.",
        "educational_mission": "Synthetic mission.", "themes": [], "atmosphere": [], "landmark_ideas": [],
    })
    assert out["id"]


# ------------------------------------- Story architect, book, scenes, heroes


@step(61)
def publish_story(ctx):
    out = call(ctx, 61, "POST", "/api/story-architect/publish", expect=201, json={
        "title": "FIX Route Story", "summary": "A synthetic story for route tests.",
        "learning_goal": "Readers notice a synthetic pattern.", "grade_band": "Early",
        "target_age_min": 6, "target_age_max": 8, "hero_id": HERO, "primary_concept_id": "NUM-CON-000001",
        "scenes": [{
            "title": "FIX Opening", "narrative_purpose": "Opens the story", "educational_purpose": "Introduces counting",
            "narrative_beat": "setup", "summary": "The synthetic hero starts counting.",
        }],
    })
    ctx["story_book"] = out.get("book_id") or out.get("book", {}).get("id")
    assert ctx["story_book"], out


@step(24)
def book_scene_learning(ctx):
    out = call(ctx, 24, "PUT", f"/api/book-studio/scenes/{SCENE}/learning", expect=200, json={
        "mathematical_focus": "Noticing change", "learning_objective": "Readers notice a synthetic change.",
        "misconception": "FIX misconception.", "vocabulary": [{"term": "change", "definition": "FIX definition."}],
    })
    assert out


@step(60)
def scene_apply_context(ctx):
    out = call(ctx, 60, "POST", f"/api/scenes/{SCENE}/apply-context", expect=200, json={
        "field": "learning.mathematical_focus", "value": "Direction and magnitude",
    })
    assert out


@step(36)
def hero_identity(ctx):
    out = call(ctx, 36, "POST", f"/api/characters/{HERO}/identity", expect=200, json={
        "field": "title", "value": "FIX Keeper of Counting",
    })
    assert out


@step(62)
def voice_block(ctx):
    out = call(ctx, 62, "PUT", f"/api/voice-authoring/characters/{HERO}/voice", expect=200, json={
        "archetype": "mentor", "age_impression": "young adult", "energy": "steady", "pace": "measured",
        "warmth": "warm", "signature_line": "FIX let us count.", "pronunciation_notes": [], "sample_script": "FIX sample.",
    })
    assert out


# ------------------------------------------------- Character DNA (29-32)

DNA_FIELDS = {
    "name": "FIX Hero DNA",
    "character_id": HERO,
    "identity": {
        "canonical_name": "FIX Hero", "role": "FIX hero role", "mathematical_domain": "Number",
        "mathematical_symbol": "+", "core_mission": "Teach synthetic counting.",
    },
    "biological_visual": {"species": "Human", "gender": "Female", "ethnicity": "African", "age_category": "Child"},
}


@step(29)
def dna_create(ctx):
    out = call(ctx, 29, "POST", "/api/character-dna", expect=200, json={"character_id": HERO, "name": "FIX Hero DNA"})
    ctx["dna"] = out["id"]
    assert out["status"] == "DRAFT"


@step(30)
def dna_update(ctx):
    out = call(ctx, 30, "PATCH", f"/api/character-dna/{ctx['dna']}", expect=200, json={"fields": DNA_FIELDS})
    assert out["fields"]["identity"]["mathematical_symbol"] == "+"


@step(31)
def dna_approve(ctx):
    out = call(ctx, 31, "POST", f"/api/character-dna/{ctx['dna']}/approve", expect=200, json={
        "approved_by": fx.FIX_EDITOR, "change_summary": "FIX approval", "make_default": True,
    })
    assert out["status"] == "CANON"
    # A7: recorded as the session (the body named the editor), marked unverified.
    governance = record(ctx, ctx["dna"])["governance"]
    assert governance["approved_by"] == fx.FIX_OWNER
    assert governance["approved_by_identity"] == "local-unverified"


@step(32)
def dna_revision(ctx):
    out = call(ctx, 32, "POST", f"/api/character-dna/{ctx['dna']}/create-revision", expect=200, json={
        "reason": "FIX revision", "approved_by": fx.FIX_EDITOR,
    })
    assert out["status"] == "DRAFT" and out["id"] != ctx["dna"]


# --------------------------------------------- Character appearance (25-28)

APPEARANCE_FIELDS = {
    "name": "FIX Hero Appearance", "character_id": HERO, "hair": "short dark curls", "eyes": "brown",
    "face_shape": "round", "build": "slight", "height": "child", "skin_tone": "deep brown",
    "smile": "wide", "expression_range": ["joyful", "focused"], "accessories": [], "forbidden": [],
}


@step(25)
def appearance_create(ctx):
    out = call(ctx, 25, "POST", "/api/character-appearance/appearances", expect=201, json={"fields": APPEARANCE_FIELDS})
    ctx["appearance"] = out["id"]
    assert out["status"] == "DRAFT"


@step(26)
def appearance_update(ctx):
    out = call(ctx, 26, "PATCH", f"/api/character-appearance/appearances/{ctx['appearance']}", expect=200,
               json={"fields": {**APPEARANCE_FIELDS, "eyes": "dark brown"}})
    assert out["fields"]["eyes"] == "dark brown"


@step(27)
def appearance_approve(ctx):
    out = call(ctx, 27, "POST", f"/api/character-appearance/appearances/{ctx['appearance']}/approve", expect=200,
               json={"approved_by": fx.FIX_EDITOR, "change_summary": "FIX approval", "make_default": True})
    assert out["status"] == "CANON"
    approval = record(ctx, ctx["appearance"])["approval"]
    assert approval["approved_by"] == fx.FIX_OWNER  # A7: not the editor the body named
    assert approval["approved_by_identity"] == "local-unverified"


@step(28)
def appearance_revision(ctx):
    out = call(ctx, 28, "POST", f"/api/character-appearance/appearances/{ctx['appearance']}/create-revision", expect=201)
    assert out["status"] == "DRAFT" and out["id"] != ctx["appearance"]


# ---------------------- Style, composition, quality, reference sets, plans


def _draft_then_publish(ctx, numbers, base, fields, update, check):
    create, patch, publish = numbers
    out = call(ctx, create, "POST", base, expect=201, json={"fields": fields})
    entity_id = out["id"]
    assert out["status"] == "DRAFT", out
    out = call(ctx, patch, "PATCH", f"{base}/{entity_id}", expect=200, json={"fields": {**fields, **update}})
    check(out)
    out = call(ctx, publish, "POST", f"{base}/{entity_id}/publish", expect=200)
    assert out["status"] == "CANON", out
    return entity_id


@step(21)
def style_bible(ctx):
    ctx["style_bible"] = _draft_then_publish(
        ctx, (21, 22, 23), "/api/artwork-style/style-bibles",
        {"name": "FIX Style", "style_family": "storybook", "line_style": "clean", "lighting": "soft",
         "rendering": "flat", "camera": "eye level",
         "color_palette": {"primary": ["#2878C8"], "secondary": ["#F0C040"], "accent": ["#C83C28"]}},
        {"lighting": "warm"}, lambda out: None,
    )


@step(37)
def composition_bible(ctx):
    ctx["composition_bible"] = _draft_then_publish(
        ctx, (37, 38, 39), "/api/composition-bible/composition-bibles",
        {"name": "FIX Composition", "camera_distance": "medium", "camera_angle": "eye level"},
        {"camera_angle": "low"}, lambda out: None,
    )


@step(54)
def quality_profile(ctx):
    ctx["quality_profile"] = _draft_then_publish(
        ctx, (54, 55, 56), "/api/quality-profile/quality-profiles",
        # Uploaded takes carry no generation provenance, so this synthetic
        # profile checks dimensions and format only.
        {"name": "FIX Quality", "minimum_width": 64, "minimum_height": 64, "allowed_formats": ["png"],
         "require_style_bible": False, "require_appearance_bible": False, "require_composition_bible": False,
         "require_prompt_checksum": False, "require_output_checksum": False},
        {"minimum_width": 32}, lambda out: None,
    )


@step(33)
def reference_set(ctx):
    """After the first published take: a reference set points at takes."""

    ctx["reference_set"] = _draft_then_publish(
        ctx, (33, 34, 35), "/api/character-reference-set/reference-sets",
        {"name": "FIX References", "character_id": HERO, "is_active": True,
         "references": [{"role": role, "artwork_take_id": ctx["generated_take"]} for role in REQUIRED_ROLES]},
        {"name": "FIX References v2"}, lambda out: None,
    )


@step(57)
def scene_plan(ctx):
    ctx["scene_plan"] = _draft_then_publish(
        ctx, (57, 58, 59), "/api/scene-planning/scene-plans",
        {"name": "FIX Plan", "book_id": BOOK, "sequence": 1, "purpose": "Opens the synthetic book.",
         "scene_id": SCENE, "characters": [HERO]},
        {"summary": "FIX planned scene."}, lambda out: None,
    )


# ----------------------------------------------- Artwork authoring (3-20)


def png(width: int = 96, height: int = 96) -> bytes:
    """A real, tiny RGB PNG (synthetic pixels), big enough for the profile."""

    import struct
    import zlib

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes([40, 120, 200]) * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _new_artwork(ctx, number, category="turnaround", name=None):
    out = call(ctx, number, "POST", "/api/artwork-authoring/artwork", expect=201, json={
        "character_id": HERO, "category": category, "name": name, "source_prompt": "FIX synthetic prompt.",
    })
    assert out["id"].startswith("NUM-ARTWORK-"), out
    return out["id"]


@step(3)
def artwork_create(ctx):
    ctx["artwork"] = _new_artwork(ctx, 3, name="FIX Turnaround")
    ctx["artwork_to_reject"] = _new_artwork(ctx, 3, name="FIX Rejected Turnaround")
    ctx["artwork_to_generate"] = _new_artwork(ctx, 3, name="FIX Generated Turnaround")


@step(12)
def artwork_update(ctx):
    out = call(ctx, 12, "PATCH", f"/api/artwork-authoring/artwork/{ctx['artwork']}", expect=200,
               json={"notes": "FIX updated notes."})
    assert out


@step(14)
def artwork_attach_asset(ctx):
    out = call(ctx, 14, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork']}/asset", expect=200,
               files={"file": ("fix-asset.png", png(), "image/png")})
    assert out


@step(18)
def artwork_upload_takes(ctx):
    out = call(ctx, 18, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork']}/takes/upload", expect=200,
               files={"file": ("fix-take-1.png", png(), "image/png")})
    ctx["take"] = out.get("take_id") or out.get("id") or out["take"]["id"]
    out = call(ctx, 18, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork']}/takes/upload", expect=200,
               files={"file": ("fix-take-2.png", png(), "image/png")})
    ctx["take_to_reject"] = out.get("take_id") or out.get("id") or out["take"]["id"]


@step(6)
def take_evaluate_quality(ctx):
    out = call(ctx, 6, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['take']}/evaluate-quality", expect=200,
               json={"quality_profile_id": ctx["quality_profile"]})
    assert out


@step(5)
def take_evaluate_identity(ctx):
    out = call(ctx, 5, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['take']}/evaluate-identity", expect=200, json={})
    assert out


@step(7)
def take_identity_override(ctx):
    out = call(ctx, 7, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['locked_take']}/identity-manual-override", expect=200,
               json={"character_id": HERO, "reason": "FIX reviewed by hand."})
    assert out


@step(9)
def take_quality_review(ctx):
    out = call(ctx, 9, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['take']}/quality-manual-review", expect=200,
               json={"reason": "FIX reviewed by hand."})
    assert out


@step(4)
def take_approve(ctx):
    out = call(ctx, 4, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['generated_take']}/approve", expect=200)
    assert out


@step(8)
def take_publish(ctx):
    out = call(ctx, 8, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['generated_take']}/publish", expect=200)
    assert out


@step(11)
def take_reject(ctx):
    out = call(ctx, 11, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['take_to_reject']}/reject", expect=200,
               json={"reason": "FIX not right."})
    assert out


@step(13)
def artwork_approve(ctx):
    out = call(ctx, 13, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork']}/approve", expect=200)
    assert out


@step(16)
def artwork_portrait_slot(ctx):
    out = call(ctx, 16, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork']}/portrait-slot", expect=200,
               json={"enabled": True})
    assert out


@step(17)
def artwork_reject(ctx):
    out = call(ctx, 17, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork_to_reject']}/reject", expect=200,
               json={"reason": "FIX not needed."})
    assert out


@step(15)
def artwork_generate(ctx):
    out = call(ctx, 15, "POST", f"/api/artwork-authoring/artwork/{ctx['artwork_to_generate']}/generate", expect=201)
    ctx["generated_take"] = out.get("take_id") or out.get("take", {}).get("id")
    assert ctx["generated_take"], out


@step(10)
def take_regenerate_with_identity_lock(ctx):
    out = call(ctx, 10, "POST", f"/api/artwork-authoring/artwork-takes/{ctx['generated_take']}/regenerate-with-identity-lock", expect=200)
    assert out


@step(19)
def generate_for_target(ctx):
    out = call(ctx, 19, "POST", "/api/artwork-authoring/generate-for-target", expect=201, json={
        "character_id": HERO, "category": "expression", "provider_id": "placeholder-artwork",
    })
    ctx["locked_take"] = out.get("take_id") or out.get("take", {}).get("id")
    assert ctx["locked_take"], out



# ------------------------------------------------ Voice authoring (63-68)


@step(66)
def voice_line_create(ctx):
    out = call(ctx, 66, "POST", "/api/voice-authoring/voice-lines", expect=201, json={
        "character_id": HERO, "name": "FIX Greeting", "script": "Hello, let us count together.",
        "fallback_text": "Hello!",
    })
    ctx["voice_line"] = out["id"]
    out = call(ctx, 66, "POST", "/api/voice-authoring/voice-lines", expect=201, json={
        "character_id": HERO, "name": "FIX Second Line", "script": "One, two, three.", "fallback_text": "Counting.",
    })
    ctx["voice_line_2"] = out["id"]


@step(67)
def voice_line_update(ctx):
    out = call(ctx, 67, "PATCH", f"/api/voice-authoring/voice-lines/{ctx['voice_line']}", expect=200,
               json={"notes": "FIX read it warmly."})
    assert out


@step(68)
def voice_line_generate(ctx):
    out = call(ctx, 68, "POST", f"/api/voice-authoring/voice-lines/{ctx['voice_line']}/generate", expect=201)
    ctx["voice_take"] = out.get("take_id") or out.get("id") or out.get("take", {}).get("id")
    out = call(ctx, 68, "POST", f"/api/voice-authoring/voice-lines/{ctx['voice_line_2']}/generate", expect=201)
    ctx["voice_take_2"] = out.get("take_id") or out.get("id") or out.get("take", {}).get("id")
    assert ctx["voice_take"] and ctx["voice_take_2"]


@step(63)
def voice_take_approve(ctx):
    assert call(ctx, 63, "POST", f"/api/voice-authoring/takes/{ctx['voice_take']}/approve", expect=200)


@step(64)
def voice_take_publish(ctx):
    assert call(ctx, 64, "POST", f"/api/voice-authoring/takes/{ctx['voice_take']}/publish", expect=200)


@step(65)
def voice_take_reject(ctx):
    assert call(ctx, 65, "POST", f"/api/voice-authoring/takes/{ctx['voice_take_2']}/reject", expect=200,
                json={"reason": "FIX not right."})



# ------------------------------------------- Galaxies, constellations (40-50)


def _approve_publish_revise(ctx, numbers, base, entity_id):
    approve, publish, revise = numbers
    out = call(ctx, approve, "POST", f"{base}/{entity_id}/approve", expect=200)
    assert out["status"] == "APPROVED", out
    out = call(ctx, publish, "POST", f"{base}/{entity_id}/publish", expect=200)
    assert out["status"] == "PUBLISHED", out
    out = call(ctx, revise, "POST", f"{base}/{entity_id}/create-revision", expect=201)
    new_id = out.get("galaxy_id") or out.get("constellation_id")
    assert out["status"] == "DRAFT" and new_id and new_id != entity_id, out


@step(48)
def galaxy_lifecycle(ctx):
    _approve_publish_revise(ctx, (48, 50, 49), "/api/galaxies", "NUM-GLX-000001")


@step(40)
def constellation_lifecycle(ctx):
    _approve_publish_revise(ctx, (40, 42, 41), "/api/constellations", "NUM-CST-000001")



# --------------------------------------- Animation (1-2), scene art (20)


@step(2)
def animation_direction_create(ctx):
    out = call(ctx, 2, "POST", "/api/animation-studio/reels/NUM-REEL-000001/directions", expect=200,
               json={"name": "FIX Direction"})
    ctx["direction"] = out.get("id") or out.get("direction_id")
    assert ctx["direction"], out


@step(1)
def animation_direction_update(ctx):
    out = call(ctx, 1, "PATCH", f"/api/animation-studio/directions/{ctx['direction']}", expect=200,
               json={"name": "FIX Direction v2"})
    assert out


@step(20)
def scene_illustration(ctx):
    out = call(ctx, 20, "POST", "/api/artwork-authoring/scene-illustration/generate", expect=201,
               json={"scene_artwork_id": "NUM-SCNART-000001", "provider_id": "placeholder-artwork"})
    assert out.get("take_id") or out.get("take"), out



# ---------------------------------------- Production and release (51-53)


@step(51)
def production_create(ctx):
    out = call(ctx, 51, "POST", "/api/production-studio/books/NUM-BOOK-000002/productions", expect=200,
               json={"name": "FIX Production"})
    ctx["production"] = out.get("id") or out.get("production_id") or out.get("production", {}).get("id")
    assert ctx["production"], out


@step(53)
def production_job(ctx):
    """Queuing writes the job queue under var/, not Canon: the worker
    writes Canon when it runs the job (why Appendix A lists this route)."""

    jobs = ctx["root"] / "var"
    before = sorted(p.name for p in jobs.rglob("*")) if jobs.exists() else []
    out = call(ctx, 53, "POST", f"/api/productions/{ctx['production']}/jobs", expect=200, writes=False,
               json={"action_id": "artwork.generate", "parameters": {"artwork_id": ctx["artwork_to_generate"]},
                     "approved_by": fx.FIX_EDITOR, "note": "FIX job"})
    assert out["action_id"] == "artwork.generate"
    assert out["status"] == "queued"
    assert out["approved_by"] == fx.FIX_OWNER  # A7: not the editor the body named
    assert sorted(p.name for p in jobs.rglob("*")) != before, "no job was queued"
    stored = [p for p in ctx["root"].rglob(f"*{out['job_id']}*") if p.is_file()]
    assert stored, "the queued job record wasn't found"
    assert '"approved_by_identity": "local-unverified"' in stored[0].read_text(encoding="utf-8")


@step(52)
def production_release(ctx):
    out = call(ctx, 52, "POST", f"/api/production-studio/productions/{ctx['production']}/release", expect=200,
               json={"version": "1.0", "released_by": fx.FIX_EDITOR})
    assert out
    release = record(ctx, ctx["production"])["release"]
    assert release["version"] == "1.0"
    assert release["released_by"] == fx.FIX_OWNER  # A7
    assert release["released_by_identity"] == "local-unverified"



# ------------------------------------------- Draft promotion (69), members (70-73)


@step(69)
def draft_promote(ctx):
    import hashlib as _hashlib
    import json as _json
    import uuid

    content = {
        "name": "FIX Promoted Walker", "role": "FIX role", "summary": "A synthetic character drafted for route tests.",
        "personality": [], "power": "FIX power", "educational_mission": "A synthetic educational mission.",
    }
    draft_id = str(uuid.uuid4())
    sha = _hashlib.sha256(_json.dumps(content, sort_keys=True).encode()).hexdigest()
    saved = ctx["client"].put(f"/api/workspaces/{fx.FIX_WORKSPACE}/drafts/{draft_id}", json={
        "kind": "character", "title": "FIX draft", "content": content,
        "revision_key": {"device_id": "device-fixroute", "device_revision": 1, "content_sha256": sha},
        "base_server_revision": 0,
    })
    assert saved.status_code == 200, saved.text
    key = f"promote-{uuid.uuid4()}"
    out = call(ctx, 69, "POST", f"/api/workspaces/{fx.FIX_WORKSPACE}/drafts/{draft_id}/promote", expect=200,
               json={"key": key, "draft_revision": saved.json()["server_revision"]})
    assert out["state"] == "committed" and len(out["canon_ids"]) == 1, out
    assert "FIX Promoted Walker" in (ctx["root"] / out["result"]["path"]).read_text(encoding="utf-8")


@step(70)
def members(ctx):
    base = f"/api/workspaces/{fx.FIX_WORKSPACE}"
    out = call(ctx, 70, "POST", f"{base}/members", expect=201, json={"user": fx.FIX_OUTSIDER, "role": "viewer"})
    membership = out.get("membership_id") or out.get("id")
    assert out["role"] == "viewer" and membership, out
    out = call(ctx, 71, "PATCH", f"{base}/members/{membership}", expect=200, json={"role": "editor"})
    assert out["role"] == "editor", out
    out = call(ctx, 72, "DELETE", f"{base}/members/{membership}", expect=200)
    assert out
    out = call(ctx, 73, "POST", f"{base}/transfer-ownership", expect=200, json={"to_user": fx.FIX_EDITOR})
    assert out
    # The editor is now the owner (and the old owner an administrator).
    roles = {
        data.get("user"): data.get("role")
        for path in (ctx["root"] / "knowledge" / "memberships").rglob("entity.yaml")
        for data in [yaml.safe_load(path.read_text(encoding="utf-8")) or {}]
        if data.get("workspace") == fx.FIX_WORKSPACE and data.get("membership_status") == "active"
    }
    assert roles.get(fx.FIX_EDITOR) == "owner", roles


#: Dependency order: a reference set needs a published take, and
#: generation needs the reference set.
ORDER = [43, 44, 45, 46, 47, 61, 24, 60, 36, 62, 29, 30, 31, 32, 25, 26, 27, 28, 21, 37, 54, 57,
         3, 12, 14, 18, 6, 9, 11, 13, 16, 17, 15, 4, 8, 33, 19, 5, 7, 10,
         66, 67, 68, 63, 64, 65, 48, 40, 2, 1, 20, 51, 53, 52, 69, 70]
_rank = {number: index for index, number in enumerate(ORDER)}
STEPS.sort(key=lambda item: _rank.get(item[0], len(ORDER)))
