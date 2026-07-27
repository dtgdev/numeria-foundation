"""Role and capability tables (v0.81.0 -- "Permission Foundation").

One source of truth for "what can each role do" -- every enforcement
point (`forge` CLI commands, `permissions.can`/`.require`, `forge
permission check`) reads this table rather than hardcoding role
comparisons like ``if membership.role == "owner"`` inline. Centralizing
the mapping here means adding a new gated action, or reshaping who's
allowed to do something, is a one-line change in `CAPABILITIES`
instead of a grep-and-fix across every call site.
"""

from __future__ import annotations

#: The five roles a `WorkspaceMembership` may declare, ordered
#: (loosely) from most to least privileged. Deliberately a plain tuple
#: of lowercase strings, not an `enum.Enum` -- Canon field values are
#: always plain YAML strings (matching every other status/type field
#: in this Canon), and an Enum would just add a conversion step at
#: every read site for no real benefit.
ROLES: tuple[str, ...] = ("owner", "administrator", "editor", "reviewer", "viewer")

#: One capability name per row of the brief's capability table.
#: `frozenset` values, not lists -- membership checks
#: (``role in CAPABILITIES[action]``) are the only thing ever done
#: with these, and immutability keeps this table from being
#: accidentally mutated by a caller.
CAPABILITIES: dict[str, frozenset[str]] = {
    # Every role can look, including Viewer -- read access is the one
    # capability every active member shares.
    "workspace.read": frozenset({"owner", "administrator", "editor", "reviewer", "viewer"}),
    # Author/edit Canon content (Characters, Books, Scenes, ...).
    "canon.write": frozenset({"owner", "administrator", "editor"}),
    # Generate a new candidate (ArtworkTake/VoiceTake/...) -- creating
    # a draft, not approving or publishing it.
    "media.generate": frozenset({"owner", "administrator", "editor"}),
    # Approve or reject a generated candidate.
    "media.approve": frozenset({"owner", "administrator", "reviewer"}),
    # Publish an approved candidate as the live asset.
    "media.publish": frozenset({"owner", "administrator", "reviewer"}),
    # Run the compiler / export a Book or Reel.
    "compile.run": frozenset({"owner", "administrator", "editor", "reviewer"}),
    # Create/update Projects, declare or remove PROJECT_REFERENCES.
    "project.manage": frozenset({"owner", "administrator", "editor"}),
    # Add, remove, or change the role of a Workspace's members.
    "members.manage": frozenset({"owner", "administrator"}),
    # Transfer ownership of a Workspace to someone else.
    "workspace.owner.change": frozenset({"owner"}),
}
