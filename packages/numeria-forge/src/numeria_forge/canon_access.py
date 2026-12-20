"""Read-only assessment of the local Canon write setup (Canon access A0)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat
import tempfile

import yaml



@dataclass(frozen=True, slots=True)
class CanonAccessReport:
    foundation_root: Path
    manifest_found: bool
    configured_workspace: str | None
    workspace_exists: bool
    owner_members: tuple[dict[str, object], ...]
    capable_members: tuple[dict[str, object], ...]
    issues: tuple[str, ...]

    @property
    def ready(self) -> bool:
        return not self.issues

    def as_dict(self) -> dict[str, object]:
        return {
            "ready": self.ready,
            "foundation_root": str(self.foundation_root),
            "manifest_found": self.manifest_found,
            "configured_workspace": self.configured_workspace,
            "workspace_exists": self.workspace_exists,
            "owner_members": list(self.owner_members),
            "capable_members": list(self.capable_members),
            "issues": list(self.issues),
        }


def _entity_files(folder: Path) -> list[Path]:
    """Every ``<record>/entity.yaml`` in ``folder``, failing closed.

    ``Path.exists()`` and ``Path.glob()`` can hide filesystem errors (an
    unreadable folder globs as empty), which would make access records
    look absent. Only a folder that genuinely doesn't exist counts as
    empty; any other error is raised so callers refuse.
    """
    # lstat throughout: a symlink (dangling or not) is never followed. A
    # dangling one would otherwise look missing, and a live one could point
    # anywhere, so either is refused rather than trusted.
    try:
        folder_stat = os.lstat(folder)
    except FileNotFoundError:
        return []
    except OSError as error:
        raise ValueError(f"could not inspect {folder}: {error}") from error
    if stat.S_ISLNK(folder_stat.st_mode):
        raise ValueError(f"{folder} is a symlink; access records must be real folders")
    if not stat.S_ISDIR(folder_stat.st_mode):
        raise ValueError(f"{folder} is not a directory")
    try:
        with os.scandir(folder) as iterator:
            entries = sorted(iterator, key=lambda entry: entry.name)
    except OSError as error:
        raise ValueError(f"could not list {folder}: {error}") from error
    files: list[Path] = []
    for entry in entries:
        try:
            if entry.is_symlink():
                raise ValueError(f"{entry.path} is a symlink; access records must be real folders")
            if not entry.is_dir(follow_symlinks=False):
                continue  # a loose file beside the record folders, as glob skipped
        except OSError as error:
            raise ValueError(f"could not inspect {entry.path}: {error}") from error
        candidate = Path(entry.path) / "entity.yaml"
        try:
            candidate_stat = os.lstat(candidate)
        except FileNotFoundError:
            continue  # genuinely missing: a record folder without entity.yaml
        except OSError as error:
            raise ValueError(f"could not inspect {candidate}: {error}") from error
        if stat.S_ISLNK(candidate_stat.st_mode):
            raise ValueError(f"{candidate} is a symlink, not a regular file")
        if not stat.S_ISREG(candidate_stat.st_mode):
            # A directory, FIFO, socket or device named entity.yaml can't be
            # read as a record, so it can't be proven not to be one: refuse.
            raise ValueError(f"{candidate} exists but is not a regular file")
        files.append(candidate)
    return files


def _access_entities(knowledge_root: Path) -> list[dict[str, object]]:
    """Read only the workspace, user and membership files.

    CanonWrite calls this while holding the exclusive Canon lock, so this
    deliberately avoids CanonLoader (which would try to take a nested read
    lock). The caller already owns the lock for transactional checks.
    """
    entities: list[dict[str, object]] = []
    for collection in ("workspaces", "users", "memberships"):
        for path in _entity_files(knowledge_root / collection):
            try:
                value = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as error:
                raise ValueError(f"could not read {path}: {error}") from error
            if not isinstance(value, dict):
                raise ValueError(f"{path} must contain a YAML mapping")
            if value.get("type") not in {"Workspace", "User", "WorkspaceMembership"}:
                continue
            entities.append(value)
    return entities


def _foundation_root(knowledge_root: Path) -> Path:
    """Find the manifest whose configured knowledge root is this directory."""
    knowledge_root = knowledge_root.resolve()
    for candidate in (knowledge_root.parent, *knowledge_root.parent.parents):
        manifest = candidate / "numeria.yaml"
        if not manifest.is_file():
            continue
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
            configured = (candidate / str(data.get("knowledge_root", "knowledge"))).resolve()
        except (OSError, ValueError, TypeError, AttributeError):
            return candidate
        if configured == knowledge_root:
            return candidate
    return knowledge_root.parent


def inspect_canon_access(knowledge_root: Path) -> CanonAccessReport:
    """Report whether the configured workspace has an active owner.

    This function is deliberately read-only and treats malformed or unreadable
    configuration/Canon as not ready.
    """
    knowledge_root = Path(knowledge_root).resolve()
    foundation = _foundation_root(knowledge_root)
    manifest = foundation / "numeria.yaml"
    issues: list[str] = []
    configured_workspace: str | None = None
    if not manifest.is_file():
        issues.append("numeria.yaml was not found for this Canon root")
        return CanonAccessReport(foundation, False, None, False, (), (), tuple(issues))

    try:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("manifest root must be a mapping")
        access = data.get("canon", {})
        if access is not None and not isinstance(access, dict):
            raise ValueError("'canon' must be a mapping")
        raw_workspace = (access or {}).get("governing_workspace")
        configured_workspace = raw_workspace.strip() if isinstance(raw_workspace, str) else None
    except (OSError, ValueError, TypeError, yaml.YAMLError) as error:
        issues.append(f"could not read numeria.yaml: {error}")
        return CanonAccessReport(foundation, True, None, False, (), (), tuple(issues))

    if not configured_workspace:
        issues.append("canon.governing_workspace is not configured")

    try:
        entities = _access_entities(knowledge_root)
    except Exception as error:  # fail closed on an unreadable access record
        issues.append(f"could not read Canon access records: {error}")
        return CanonAccessReport(foundation, True, configured_workspace, False, (), (), tuple(issues))

    workspace_exists = any(
        entity.get("id") == configured_workspace and entity.get("type") == "Workspace"
        for entity in entities
    )
    if configured_workspace and not workspace_exists:
        issues.append(f"governing workspace '{configured_workspace}' does not exist")

    owner_members: list[dict[str, object]] = []
    capable_members: list[dict[str, object]] = []
    if workspace_exists:
        active_users = {
            str(user.get("id")): user
            for user in entities
            if user.get("type") == "User" and user.get("account_status") == "active"
        }
        for membership in entities:
            if (
                membership.get("type") != "WorkspaceMembership"
                or
                membership.get("workspace") != configured_workspace
                or membership.get("membership_status") != "active"
            ):
                continue
            user = active_users.get(str(membership.get("user") or ""))
            if user is None:
                continue
            role = str(membership.get("role") or "")
            identity = {
                "user_id": user.get("id"),
                "display_name": user.get("display_name") or user.get("name") or user.get("id"),
                "role": role,
            }
            if role in {"owner", "administrator"}:
                owner_members.append(identity)
            from numeria_forge.permissions.roles import CAPABILITIES

            capabilities = sorted(
                capability
                for capability, roles in CAPABILITIES.items()
                if role in roles
            )
            capable_members.append({**identity, "capabilities": capabilities})
        if not owner_members:
            issues.append("governing workspace has no active owner or administrator membership")

    return CanonAccessReport(
        foundation, True, configured_workspace, workspace_exists,
        tuple(owner_members), tuple(capable_members), tuple(issues),
    )


def require_canon_access_ready(
    knowledge_root: Path, *, bootstrap_workspace_id: str | None = None
) -> None:
    """Refuse a Canon transaction until local access setup is complete.

    The sole exception is the CLI's explicit first-owner bootstrap: the
    configured workspace must exist and have no active membership yet. The
    caller is responsible for ensuring the requested membership is owner.
    """
    report = inspect_canon_access(knowledge_root)
    if report.ready:
        return
    if bootstrap_workspace_id and report.configured_workspace == bootstrap_workspace_id and report.workspace_exists:
        try:
            entities = _access_entities(Path(knowledge_root))
        except Exception as error:
            raise CanonAccessNotConfigured(f"could not verify bootstrap state: {error}") from error
        if not any(
            membership.get("workspace") == bootstrap_workspace_id
            and membership.get("type") == "WorkspaceMembership"
            and membership.get("membership_status") == "active"
            for membership in entities
        ):
            # Ignore only the missing-owner finding; all other setup issues
            # still block this bootstrap transaction.
            remaining = [issue for issue in report.issues if "no active owner" not in issue]
            if not remaining:
                return
    raise CanonAccessNotConfigured("; ".join(report.issues) or "Canon access is not configured")


def require_fresh_bootstrap_allowed(knowledge_root: Path) -> None:
    """A12: the fresh-install bootstrap may run only while the Canon has no
    ``WorkspaceMembership`` record at all, whatever its status. CanonWrite
    calls this while holding the exclusive Canon lock, so two bootstraps
    can't both pass it."""
    try:
        entities = _access_entities(Path(knowledge_root))
    except Exception as error:  # fail closed on unreadable access records
        raise CanonAccessNotConfigured(f"could not verify bootstrap state: {error}") from error
    if any(entity.get("type") == "WorkspaceMembership" for entity in entities):
        raise CanonAccessAlreadyBootstrapped(
            "this Canon already has workspace memberships; use `forge workspace member add` "
            "and `forge canon access check` instead"
        )


def guard_canon_write(knowledge_root: Path) -> None:
    """Guard a legacy direct writer while preserving bare temp test roots."""
    knowledge_root = Path(knowledge_root).resolve()
    foundation = _foundation_root(knowledge_root)
    if (foundation / "numeria.yaml").is_file():
        require_canon_access_ready(knowledge_root)
        return
    try:
        temporary = Path(tempfile.gettempdir()).resolve()
        if knowledge_root == temporary or temporary in knowledge_root.parents:
            return
    except OSError:
        pass
    raise CanonAccessNotConfigured("numeria.yaml is required before Canon writes are enabled")


class CanonAccessNotConfigured(RuntimeError):
    """A Canon write was attempted before the governing workspace is ready."""

    code = "canon_access_not_configured"


class CanonAccessAlreadyBootstrapped(RuntimeError):
    """A12: `forge canon access bootstrap` was run on a Canon that already
    has memberships."""

    code = "canon_access_already_bootstrapped"
