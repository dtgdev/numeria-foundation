import { useEffect, useMemo, useState } from "react";

import {
  Badge,
  Button,
  Card,
  Dialog,
  FormField,
  StatusMessage,
  TextInput,
} from "../../components/ui";

import {
  ApiError,
  addMember,
  changeMemberRole,
  getPermissionPreview,
  listMembers,
  removeMember,
  transferOwnership,
  type MemberDetail,
  type PermissionPreview,
} from "../../api/workspaceMembers";

interface MembersPanelProps {
  workspaceId: string;
}

//: The five recognized role *names* -- not role logic. Which
//: capabilities each one grants comes entirely from the backend
//: (`MemberDetail.capabilities`/`PermissionPreview`), never
//: hardcoded here; this list only populates the `<select>` options a
//: role picker needs, matching the CLI's own `--role` help text
//: (`numeria_forge.permissions.roles.ROLES`).
const ROLE_OPTIONS = ["owner", "administrator", "editor", "reviewer", "viewer"];

function titleCase(value: string): string {
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : value;
}

function formatCapability(action: string): string {
  return action
    .split(".")
    .map((part) => titleCase(part))
    .join(" ");
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

/**
 * v0.82.0 -- "Permissions Studio". A full Members management panel
 * for Workspace Studio, replacing v0.81.0's read-only "Members" card:
 * add a member, change a member's role, remove a member, transfer
 * ownership, and see a live Can/Cannot capability preview per member
 * -- all backed by `numeria_forge.permissions` through
 * `/api/workspaces/{id}/members` etc. No role-to-capability mapping
 * is duplicated here; every "Can"/"Cannot" badge below renders
 * exactly what the backend's `capabilities` field says.
 *
 * No authentication exists yet (v0.83), so every mutation needs an
 * explicit acting user -- the "Acting as" selector below is this
 * panel's stand-in for a logged-in session: it only ever offers
 * *already-active members* of this Workspace (not free text), so a
 * request can't silently claim to be someone who was never granted
 * access in the first place.
 */
export default function MembersPanel({ workspaceId }: MembersPanelProps) {
  const [members, setMembers] = useState<MemberDetail[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actingAs, setActingAs] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [addOpen, setAddOpen] = useState(false);
  const [addUser, setAddUser] = useState("");
  const [addRole, setAddRole] = useState("viewer");
  const [addBusy, setAddBusy] = useState(false);

  const [transferOpen, setTransferOpen] = useState(false);
  const [transferTo, setTransferTo] = useState("");
  const [transferDemoteTo, setTransferDemoteTo] = useState("administrator");
  const [transferBusy, setTransferBusy] = useState(false);

  const [checkUser, setCheckUser] = useState("");
  const [checkResult, setCheckResult] = useState<PermissionPreview | null>(null);
  const [checkBusy, setCheckBusy] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);

  const refresh = () => {
    setLoading(true);
    setError(null);

    return listMembers(workspaceId)
      .then((data) => setMembers(data))
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    setActingAs("");
    setActionError(null);
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId]);

  const activeMembers = useMemo(
    () => (members ?? []).filter((member) => member.membership_status === "active"),
    [members],
  );
  const revokedMembers = useMemo(
    () => (members ?? []).filter((member) => member.membership_status !== "active"),
    [members],
  );

  const hasAnyMember = (members ?? []).length > 0;
  const actingOwner = activeMembers.find(
    (member) => member.user_id === actingAs && member.role === "owner",
  );

  async function handleAdd() {
    setAddBusy(true);
    setActionError(null);

    try {
      await addMember(
        workspaceId,
        { user: addUser.trim(), role: addRole },
        hasAnyMember ? actingAs || null : null,
      );
      setAddOpen(false);
      setAddUser("");
      setAddRole("viewer");
      await refresh();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setAddBusy(false);
    }
  }

  async function handleRoleChange(member: MemberDetail, role: string) {
    if (role === member.role) return;

    setBusyId(member.membership_id);
    setActionError(null);

    try {
      await changeMemberRole(workspaceId, member.membership_id, role, actingAs);
      await refresh();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  async function handleRemove(member: MemberDetail) {
    setBusyId(member.membership_id);
    setActionError(null);

    try {
      await removeMember(workspaceId, member.membership_id, actingAs);
      await refresh();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  async function handleTransfer() {
    setTransferBusy(true);
    setActionError(null);

    try {
      await transferOwnership(
        workspaceId,
        { to_user: transferTo.trim(), demote_to: transferDemoteTo },
        actingAs,
      );
      setTransferOpen(false);
      setTransferTo("");
      setTransferDemoteTo("administrator");
      await refresh();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setTransferBusy(false);
    }
  }

  async function handleCheck() {
    setCheckBusy(true);
    setCheckError(null);
    setCheckResult(null);

    try {
      setCheckResult(await getPermissionPreview(workspaceId, checkUser.trim()));
    } catch (err) {
      setCheckError(errorMessage(err));
    } finally {
      setCheckBusy(false);
    }
  }

  if (loading) {
    return (
      <Card title="Members" padding="small">
        <p>Loading members…</p>
      </Card>
    );
  }

  if (error) {
    return (
      <Card title="Members" padding="small">
        <StatusMessage tone="danger">{error}</StatusMessage>
      </Card>
    );
  }

  const ownerCount = activeMembers.filter((member) => member.role === "owner").length;

  return (
    <Card
      title="Members"
      description={
        hasAnyMember
          ? `${ownerCount} active Owner(s), ${activeMembers.length} active member(s)`
          : "This Workspace hasn't declared any members yet"
      }
      padding="small"
      action={
        <div className="workspace-members-toolbar">
          <Button variant="secondary" onClick={() => setAddOpen(true)}>
            Add member
          </Button>

          {actingOwner && (
            <Button variant="ghost" onClick={() => setTransferOpen(true)}>
              Transfer ownership
            </Button>
          )}
        </div>
      }
    >
      {hasAnyMember && (
        <FormField
          label="Acting as"
          description="No login exists yet -- pick an active member to act as before making changes."
        >
          <select
            className="numeria-text-input"
            value={actingAs}
            onChange={(event) => setActingAs(event.target.value)}
          >
            <option value="">Select who you are…</option>
            {activeMembers.map((member) => (
              <option key={member.user_id} value={member.user_id}>
                {member.display_name || member.email} -- {titleCase(member.role)}
              </option>
            ))}
          </select>
        </FormField>
      )}

      {actionError && (
        <StatusMessage tone="danger">{actionError}</StatusMessage>
      )}

      {!hasAnyMember ? (
        <StatusMessage tone="info">
          No members declared yet -- add the first one (it must be Owner).
        </StatusMessage>
      ) : (
        <ul className="workspace-studio-list workspace-members-list">
          {activeMembers.map((member) => (
            <li key={member.membership_id} className="workspace-members-row">
              <div className="workspace-members-row-main">
                <div>
                  <strong>{member.display_name || member.email || member.user_id}</strong>
                  <small>{member.email}</small>
                </div>

                <div className="workspace-studio-highlight-row">
                  <select
                    className="numeria-text-input workspace-members-role-select"
                    value={member.role}
                    disabled={busyId === member.membership_id}
                    onChange={(event) => void handleRoleChange(member, event.target.value)}
                  >
                    {ROLE_OPTIONS.map((role) => (
                      <option key={role} value={role}>
                        {titleCase(role)}
                      </option>
                    ))}
                  </select>

                  <Button
                    variant="danger"
                    disabled={busyId === member.membership_id}
                    onClick={() => void handleRemove(member)}
                  >
                    Remove
                  </Button>
                </div>
              </div>

              <div className="workspace-members-caps">
                {member.capabilities.map((action) => (
                  <Badge key={action} tone="success">
                    ✓ {formatCapability(action)}
                  </Badge>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}

      {revokedMembers.length > 0 && (
        <details className="workspace-members-revoked">
          <summary>{revokedMembers.length} removed member(s)</summary>

          <ul className="workspace-studio-list">
            {revokedMembers.map((member) => (
              <li key={member.membership_id}>
                <div>
                  <strong>{member.display_name || member.email || member.user_id}</strong>
                  <small>{member.email}</small>
                </div>
                <Badge tone="warning">Revoked -- was {titleCase(member.role)}</Badge>
              </li>
            ))}
          </ul>
        </details>
      )}

      <details className="workspace-members-check">
        <summary>Check a user's access</summary>

        <div className="workspace-members-check-form">
          <TextInput
            placeholder="User id or email"
            value={checkUser}
            onChange={(event) => setCheckUser(event.target.value)}
          />
          <Button
            variant="secondary"
            disabled={checkBusy || !checkUser.trim()}
            onClick={() => void handleCheck()}
          >
            Check
          </Button>
        </div>

        {checkError && <StatusMessage tone="danger">{checkError}</StatusMessage>}

        {checkResult && (
          <div className="workspace-members-caps">
            {checkResult.role ? (
              <Badge tone="brand">Role: {titleCase(checkResult.role)}</Badge>
            ) : (
              <Badge tone="neutral">Not an active member</Badge>
            )}
            {checkResult.capabilities.map((action) => (
              <Badge key={action} tone="success">
                ✓ {formatCapability(action)}
              </Badge>
            ))}
          </div>
        )}
      </details>

      <Dialog
        open={addOpen}
        title="Add member"
        description="Declares a new WorkspaceMembership -- the first member of a brand-new Workspace must be Owner."
        onClose={() => setAddOpen(false)}
        footer={
          <>
            <Button variant="ghost" onClick={() => setAddOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={addBusy || !addUser.trim()}
              onClick={() => void handleAdd()}
            >
              {addBusy ? "Adding…" : "Add member"}
            </Button>
          </>
        }
      >
        <FormField label="User" htmlFor="member-user" required>
          <TextInput
            id="member-user"
            placeholder="user id or email"
            value={addUser}
            onChange={(event) => setAddUser(event.target.value)}
          />
        </FormField>

        <FormField label="Role" htmlFor="member-role" required>
          <select
            id="member-role"
            className="numeria-text-input"
            value={addRole}
            onChange={(event) => setAddRole(event.target.value)}
          >
            {ROLE_OPTIONS.map((role) => (
              <option key={role} value={role}>
                {titleCase(role)}
              </option>
            ))}
          </select>
        </FormField>
      </Dialog>

      <Dialog
        open={transferOpen}
        title="Transfer ownership"
        description="Promotes the chosen user to Owner and steps you down to the role below -- a clean handoff, not adding a co-owner."
        onClose={() => setTransferOpen(false)}
        footer={
          <>
            <Button variant="ghost" onClick={() => setTransferOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={transferBusy || !transferTo.trim()}
              onClick={() => void handleTransfer()}
            >
              {transferBusy ? "Transferring…" : "Transfer ownership"}
            </Button>
          </>
        }
      >
        <FormField label="New owner" htmlFor="transfer-to" required>
          <TextInput
            id="transfer-to"
            placeholder="user id or email"
            value={transferTo}
            onChange={(event) => setTransferTo(event.target.value)}
          />
        </FormField>

        <FormField label="Your new role" htmlFor="transfer-demote">
          <select
            id="transfer-demote"
            className="numeria-text-input"
            value={transferDemoteTo}
            onChange={(event) => setTransferDemoteTo(event.target.value)}
          >
            {ROLE_OPTIONS.filter((role) => role !== "owner").map((role) => (
              <option key={role} value={role}>
                {titleCase(role)}
              </option>
            ))}
          </select>
        </FormField>
      </Dialog>
    </Card>
  );
}
