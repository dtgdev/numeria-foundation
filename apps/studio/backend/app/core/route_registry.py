"""The mutating-route registry (Canon Write Access Hardening §5.1, C1).

Every ``POST``/``PUT``/``PATCH``/``DELETE`` route on the Studio backend is
listed here, generated from the signed-off requirements' Appendices A-C
(revision 5) and checked against the running app by
``tests/test_route_registry.py``:

* :data:`CANON_WRITING` -- the 73 routes that can write Canon (Appendix A),
  each with the capability its Canon write guard must enforce (D15).
  ``simple`` marks routes a web page could send without a CORS preflight
  before A3.
* :data:`NON_CANON` -- the 21 mutating routes that don't write Canon
  (Appendix B), each with a reason and its capability (D22), plus the 6
  sign-in routes B1 adds. They get the cross-site check now; Goal B
  enforces their capability. ``signed-in`` means any signed-in user,
  acting only on their own sessions or passkeys.
* :data:`PLANNED` -- routes the requirements add later (Appendix C, the
  job approval routes, left to Goal B by the owner on 2026-12-20). They
  don't exist yet, so the "route no longer exists" check skips them.

Adding a mutating route means adding it here, with its guard, or the
build fails.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.canon_guard import MEMBERSHIP_DELEGATED


@dataclass(frozen=True)
class CanonRoute:
    number: int
    method: str
    path: str
    capability: str
    simple: bool


@dataclass(frozen=True)
class OtherRoute:
    method: str
    path: str
    reason: str
    capability: str


CANON_WRITING: tuple[CanonRoute, ...] = (
    CanonRoute(1, 'PATCH', '/api/animation-studio/directions/{direction_id}', 'canon.write', False),
    CanonRoute(2, 'POST', '/api/animation-studio/reels/{reel_id}/directions', 'canon.write', False),
    CanonRoute(3, 'POST', '/api/artwork-authoring/artwork', 'canon.write', False),
    CanonRoute(4, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/approve', 'media.approve', True),
    CanonRoute(5, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/evaluate-identity', 'media.approve', False),
    CanonRoute(6, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/evaluate-quality', 'media.approve', False),
    CanonRoute(7, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/identity-manual-override', 'media.approve', False),
    CanonRoute(8, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/publish', 'media.publish', True),
    CanonRoute(9, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/quality-manual-review', 'media.approve', False),
    CanonRoute(10, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/regenerate-with-identity-lock', 'media.generate', True),
    CanonRoute(11, 'POST', '/api/artwork-authoring/artwork-takes/{take_id}/reject', 'media.approve', False),
    CanonRoute(12, 'PATCH', '/api/artwork-authoring/artwork/{artwork_id}', 'canon.write', False),
    CanonRoute(13, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/approve', 'canon.write', True),
    CanonRoute(14, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/asset', 'canon.write', True),
    CanonRoute(15, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/generate', 'media.generate', True),
    CanonRoute(16, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/portrait-slot', 'canon.write', False),
    CanonRoute(17, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/reject', 'canon.write', False),
    CanonRoute(18, 'POST', '/api/artwork-authoring/artwork/{artwork_id}/takes/upload', 'canon.write', True),
    CanonRoute(19, 'POST', '/api/artwork-authoring/generate-for-target', 'media.generate', False),
    CanonRoute(20, 'POST', '/api/artwork-authoring/scene-illustration/generate', 'media.generate', False),
    CanonRoute(21, 'POST', '/api/artwork-style/style-bibles', 'canon.write', False),
    CanonRoute(22, 'PATCH', '/api/artwork-style/style-bibles/{style_bible_id}', 'canon.write', False),
    CanonRoute(23, 'POST', '/api/artwork-style/style-bibles/{style_bible_id}/publish', 'canon.write', True),
    CanonRoute(24, 'PUT', '/api/book-studio/scenes/{scene_id}/learning', 'canon.write', False),
    CanonRoute(25, 'POST', '/api/character-appearance/appearances', 'canon.write', False),
    CanonRoute(26, 'PATCH', '/api/character-appearance/appearances/{appearance_id}', 'canon.write', False),
    CanonRoute(27, 'POST', '/api/character-appearance/appearances/{appearance_id}/approve', 'canon.write', False),
    CanonRoute(28, 'POST', '/api/character-appearance/appearances/{appearance_id}/create-revision', 'canon.write', True),
    CanonRoute(29, 'POST', '/api/character-dna', 'canon.write', False),
    CanonRoute(30, 'PATCH', '/api/character-dna/{dna_id}', 'canon.write', False),
    CanonRoute(31, 'POST', '/api/character-dna/{dna_id}/approve', 'canon.write', False),
    CanonRoute(32, 'POST', '/api/character-dna/{dna_id}/create-revision', 'canon.write', False),
    CanonRoute(33, 'POST', '/api/character-reference-set/reference-sets', 'canon.write', False),
    CanonRoute(34, 'PATCH', '/api/character-reference-set/reference-sets/{reference_set_id}', 'canon.write', False),
    CanonRoute(35, 'POST', '/api/character-reference-set/reference-sets/{reference_set_id}/publish', 'canon.write', True),
    CanonRoute(36, 'POST', '/api/characters/{character_id}/identity', 'canon.write', False),
    CanonRoute(37, 'POST', '/api/composition-bible/composition-bibles', 'canon.write', False),
    CanonRoute(38, 'PATCH', '/api/composition-bible/composition-bibles/{composition_bible_id}', 'canon.write', False),
    CanonRoute(39, 'POST', '/api/composition-bible/composition-bibles/{composition_bible_id}/publish', 'canon.write', True),
    CanonRoute(40, 'POST', '/api/constellations/{constellation_id}/approve', 'canon.write', True),
    CanonRoute(41, 'POST', '/api/constellations/{constellation_id}/create-revision', 'canon.write', True),
    CanonRoute(42, 'POST', '/api/constellations/{constellation_id}/publish', 'canon.write', True),
    CanonRoute(43, 'POST', '/api/creator/characters/publish', 'canon.write', False),
    CanonRoute(44, 'POST', '/api/creator/concepts/publish', 'canon.write', False),
    CanonRoute(45, 'POST', '/api/creator/relationships/publish', 'canon.write', False),
    CanonRoute(46, 'POST', '/api/creator/scenes/publish', 'canon.write', False),
    CanonRoute(47, 'POST', '/api/creator/world/regions/publish', 'canon.write', False),
    CanonRoute(48, 'POST', '/api/galaxies/{galaxy_id}/approve', 'canon.write', True),
    CanonRoute(49, 'POST', '/api/galaxies/{galaxy_id}/create-revision', 'canon.write', True),
    CanonRoute(50, 'POST', '/api/galaxies/{galaxy_id}/publish', 'canon.write', True),
    CanonRoute(51, 'POST', '/api/production-studio/books/{book_id}/productions', 'canon.write', False),
    CanonRoute(52, 'POST', '/api/production-studio/productions/{production_id}/release', 'media.publish', False),
    CanonRoute(53, 'POST', '/api/productions/{production_id}/jobs', 'media.generate', False),
    CanonRoute(54, 'POST', '/api/quality-profile/quality-profiles', 'canon.write', False),
    CanonRoute(55, 'PATCH', '/api/quality-profile/quality-profiles/{quality_profile_id}', 'canon.write', False),
    CanonRoute(56, 'POST', '/api/quality-profile/quality-profiles/{quality_profile_id}/publish', 'canon.write', True),
    CanonRoute(57, 'POST', '/api/scene-planning/scene-plans', 'canon.write', False),
    CanonRoute(58, 'PATCH', '/api/scene-planning/scene-plans/{scene_plan_id}', 'canon.write', False),
    CanonRoute(59, 'POST', '/api/scene-planning/scene-plans/{scene_plan_id}/publish', 'canon.write', True),
    CanonRoute(60, 'POST', '/api/scenes/{scene_id}/apply-context', 'canon.write', False),
    CanonRoute(61, 'POST', '/api/story-architect/publish', 'canon.write', False),
    CanonRoute(62, 'PUT', '/api/voice-authoring/characters/{character_id}/voice', 'canon.write', False),
    CanonRoute(63, 'POST', '/api/voice-authoring/takes/{take_id}/approve', 'media.approve', True),
    CanonRoute(64, 'POST', '/api/voice-authoring/takes/{take_id}/publish', 'media.publish', True),
    CanonRoute(65, 'POST', '/api/voice-authoring/takes/{take_id}/reject', 'media.approve', False),
    CanonRoute(66, 'POST', '/api/voice-authoring/voice-lines', 'canon.write', False),
    CanonRoute(67, 'PATCH', '/api/voice-authoring/voice-lines/{voice_line_id}', 'canon.write', False),
    CanonRoute(68, 'POST', '/api/voice-authoring/voice-lines/{voice_line_id}/generate', 'media.generate', True),
    CanonRoute(69, 'POST', '/api/workspaces/{workspace_id}/drafts/{draft_id}/promote', 'canon.write', False),
    CanonRoute(70, 'POST', '/api/workspaces/{workspace_id}/members', MEMBERSHIP_DELEGATED, False),
    CanonRoute(71, 'PATCH', '/api/workspaces/{workspace_id}/members/{membership_id}', MEMBERSHIP_DELEGATED, False),
    CanonRoute(72, 'DELETE', '/api/workspaces/{workspace_id}/members/{membership_id}', MEMBERSHIP_DELEGATED, False),
    CanonRoute(73, 'POST', '/api/workspaces/{workspace_id}/transfer-ownership', MEMBERSHIP_DELEGATED, False),
)

NON_CANON: tuple[OtherRoute, ...] = (
    OtherRoute('POST', '/api/ai/draft', 'AI suggestion, nothing saved', 'media.generate'),
    OtherRoute('POST', '/api/animation-studio/directions/{direction_id}/export', 'build output under `build/`', 'compile.run'),
    OtherRoute('POST', '/api/animation-studio/reels/{reel_id}/compile', 'build output under `build/`', 'compile.run'),
    OtherRoute('POST', '/api/auth/login', 'session cookie', 'public'),
    OtherRoute('POST', '/api/auth/logout', 'session cookie', 'public'),
    # B1 (passkeys). Not Canon: they change var/auth/ only.
    OtherRoute('POST', '/api/auth/passkey/options', 'single-use sign-in challenge in var/auth/', 'public'),
    OtherRoute('POST', '/api/auth/passkey/verify', 'passkey sign-in; session in var/auth/', 'public'),
    OtherRoute('POST', '/api/auth/passkey/register/options', 'registration challenge; needs a CLI set-up code or a recent passkey session', 'public'),
    OtherRoute('POST', '/api/auth/passkey/register/verify', 'new passkey in var/auth/; needs a CLI set-up code or a recent passkey session', 'public'),
    OtherRoute('DELETE', '/api/auth/sessions/{session_id}', 'ends one of your own sessions (var/auth/)', 'signed-in'),
    OtherRoute('DELETE', '/api/auth/passkeys/{credential_id}', 'removes one of your own passkeys (var/auth/)', 'signed-in'),
    OtherRoute('POST', '/api/book-studio/books/{book_id}/compile', 'build output under `build/`', 'compile.run'),
    OtherRoute('POST', '/api/compiler/compile', 'build output under `build/`', 'compile.run'),
    OtherRoute('POST', '/api/creator/characters/validate', 'read-only check', 'workspace.read'),
    OtherRoute('POST', '/api/creator/concepts/validate', 'read-only check', 'workspace.read'),
    OtherRoute('POST', '/api/creator/relationships/validate', 'read-only check', 'workspace.read'),
    OtherRoute('POST', '/api/creator/scenes/validate', 'read-only check', 'workspace.read'),
    OtherRoute('POST', '/api/creator/world/regions/validate', 'read-only check', 'workspace.read'),
    OtherRoute('POST', '/api/graph/refresh', 'in-memory graph reload', 'workspace.read'),
    OtherRoute('POST', '/api/production-jobs/{job_id}/cancel', 'job queue under `var/`', 'media.generate'),
    OtherRoute('POST', '/api/scenes/{scene_id}/assist', 'AI suggestion, nothing saved', 'media.generate'),
    OtherRoute('POST', '/api/story-architect/align', 'AI suggestion, nothing saved', 'media.generate'),
    OtherRoute('POST', '/api/story-architect/blueprint', 'AI suggestion, nothing saved', 'media.generate'),
    OtherRoute('POST', '/api/story-architect/validate', 'read-only check', 'workspace.read'),
    OtherRoute('PUT', '/api/workspaces/{workspace_id}/drafts/{draft_id}', 'draft store under `var/drafts` (D10)', 'workspace.read'),
    OtherRoute('POST', '/api/workspaces/{workspace_id}/drafts/{draft_id}/discard', 'draft store under `var/drafts` (D10)', 'workspace.read'),
    OtherRoute('POST', '/api/workspaces/{workspace_id}/drafts/{draft_id}/restore', 'draft store under `var/drafts` (D10)', 'workspace.read'),
)

PLANNED: tuple[OtherRoute, ...] = (
    OtherRoute('POST', '/api/production-jobs/{job_id}/approve', 'job queue under var/; Goal B (B4, D24)', 'media.approve'),
    OtherRoute('POST', '/api/production-jobs/{job_id}/reject', 'job queue under var/; Goal B (B4, D24)', 'media.approve'),
)


def canon_route(method: str, path: str) -> CanonRoute | None:
    for route in CANON_WRITING:
        if route.method == method and route.path == path:
            return route
    return None
