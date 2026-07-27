"""Validate `User`/`WorkspaceMembership` integrity (v0.81.0 --
"Permission Foundation").

`user`/`workspace` resolving to real entities of the right type is
already covered for free by `CrossReferenceIntegrityValidator`
(v0.33.0) -- both fields are bare-ID strings, exactly the shape that
validator already walks every entity looking for. Nothing here
re-checks that. What's genuinely new, specific to this release's
authorization semantics, is everything `permissions.service` actually
relies on being true:

- `role` is one of the five recognized roles -- an unrecognized role
  string would make `permissions.can()`/`require()` silently deny
  every action for that member (since `role in CAPABILITIES[action]`
  is simply never true for a typo), which is safe but confusing;
  flagging it directly is more honest.
- No two *active* memberships connect the same User to the same
  Workspace -- `permissions.service.active_membership()` returns the
  first match it finds, so a duplicate would make the "second" one
  silently invisible to every permission check.
- An inactive User with an active membership -- not itself unsafe
  (`role_for()` already refuses to grant anything through an inactive
  User), but worth surfacing since it usually means someone forgot to
  revoke the membership when they deactivated the account.
- Every Workspace that has at least one active membership declared
  has at least one active Owner -- a Workspace with active members
  but zero Owners has no one who can manage membership going forward
  (`members.manage` needs owner/administrator, but transferring
  ownership itself needs an actual owner) or ever again promote
  someone to Owner. Deliberately scoped to Workspaces that have
  *opted into* the membership system at all (at least one membership
  declared) -- a Workspace with zero memberships hasn't adopted
  permissions yet, matching this whole release's "nothing breaks
  until you declare a member" backward-compatibility stance (see
  `docs/architecture/PERMISSIONS.md`).
"""

from __future__ import annotations

from collections import defaultdict

from numeria_forge.diagnostics import Diagnostic, Severity
from numeria_forge.domain.canon.validation.base import CanonValidator
from numeria_forge.domain.canon.validation.context import ValidationContext
from numeria_forge.domain.canon.validation.result import ValidationResult
from numeria_forge.permissions.roles import ROLES
from numeria_forge.permissions.service import ACTIVE


class MembershipValidator(CanonValidator):
    """`User`/`WorkspaceMembership` integrity beyond bare-ID
    resolution: recognized roles, no duplicate active memberships, no
    silently-orphaned inactive-user memberships, and every
    membership-enabled Workspace keeping at least one active Owner."""

    _UNRECOGNIZED_ROLE = "canon.permissions.unrecognized-role"
    _DUPLICATE_ACTIVE_MEMBERSHIP = "canon.permissions.duplicate-active-membership"
    _INACTIVE_USER_ACTIVE_MEMBERSHIP = "canon.permissions.inactive-user-active-membership"
    _WORKSPACE_WITHOUT_OWNER = "canon.permissions.workspace-without-active-owner"

    @property
    def name(self) -> str:
        return "canon.permissions"

    def validate(self, context: ValidationContext) -> ValidationResult:
        canon = context.canon
        diagnostics: list[Diagnostic] = []

        users_by_id = {user.id: user for user in canon.by_type("User")}
        memberships = canon.by_type("WorkspaceMembership")

        active_pairs: dict[tuple[str, str], list] = defaultdict(list)
        active_owners_by_workspace: dict[str, int] = defaultdict(int)
        any_active_membership_by_workspace: dict[str, int] = defaultdict(int)

        for membership in memberships:
            role = membership.get("role")
            user_id = membership.get("user")
            workspace_id = membership.get("workspace")
            membership_status = membership.get("membership_status")

            if role is not None and role not in ROLES:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code=self._UNRECOGNIZED_ROLE,
                        message=(
                            f"role '{role}' is not one of the recognized "
                            f"roles ({', '.join(ROLES)})"
                        ),
                        location=membership.source_path,
                    )
                )

            if membership_status != ACTIVE:
                continue

            if user_id and workspace_id:
                active_pairs[(user_id, workspace_id)].append(membership)
                any_active_membership_by_workspace[workspace_id] += 1

                if role == "owner":
                    active_owners_by_workspace[workspace_id] += 1

            user = users_by_id.get(user_id) if user_id else None

            if user is not None and user.get("account_status") != ACTIVE:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.WARNING,
                        code=self._INACTIVE_USER_ACTIVE_MEMBERSHIP,
                        message=(
                            f"'{user_id}' has an active membership on "
                            f"'{workspace_id}' but is not an active User"
                        ),
                        location=membership.source_path,
                    )
                )

        for (user_id, workspace_id), group in active_pairs.items():
            if len(group) > 1:
                for membership in group:
                    diagnostics.append(
                        Diagnostic(
                            severity=Severity.ERROR,
                            code=self._DUPLICATE_ACTIVE_MEMBERSHIP,
                            message=(
                                f"'{user_id}' has {len(group)} active "
                                f"memberships on '{workspace_id}' -- "
                                "should be at most one"
                            ),
                            location=membership.source_path,
                        )
                    )

        for workspace_id, member_count in any_active_membership_by_workspace.items():
            if member_count > 0 and active_owners_by_workspace.get(workspace_id, 0) == 0:
                diagnostics.append(
                    Diagnostic(
                        severity=Severity.ERROR,
                        code=self._WORKSPACE_WITHOUT_OWNER,
                        message=(
                            f"'{workspace_id}' has active members but no "
                            "active Owner"
                        ),
                        location=canon.entities[workspace_id].source_path
                        if workspace_id in canon.entities
                        else None,
                    )
                )

        return ValidationResult(validator=self.name, diagnostics=tuple(diagnostics))
