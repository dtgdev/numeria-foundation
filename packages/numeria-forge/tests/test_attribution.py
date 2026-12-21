"""A7 (Canon Write Access Hardening): recorded people are marked with how
they were identified -- never treated as proof of who acted."""

from __future__ import annotations

from numeria_forge.attribution import (
    CLI_AS_USER,
    LOCAL_OS_USER,
    acting_identity,
    current_identity,
    local_os_user,
    mark,
)
from numeria_forge.integrity import request_gate
from numeria_forge.production.approvals import ProductionJobApproval


def test_nothing_is_marked_without_a_known_identity() -> None:
    assert current_identity() is None
    assert mark({"approved_by": "x"}, "approved_by") == {"approved_by": "x"}
    assert "approved_by_identity" not in ProductionJobApproval("x", "2026-01-01T00:00:00Z").to_dict()


def test_an_authorized_request_marks_local_unverified() -> None:
    with request_gate() as gate:
        assert current_identity() is None  # not until the guard authorizes
        gate.authorize(capability="media.generate", actor="FIX-USR-000001")
        assert mark({"approved_by": "FIX-USR-000001"}, "approved_by")["approved_by_identity"] == "local-unverified"
        approval = ProductionJobApproval("FIX-USR-000001", "2026-01-01T00:00:00Z").to_dict()
        assert approval["approved_by_identity"] == "local-unverified"


def test_cli_identities() -> None:
    with acting_identity(LOCAL_OS_USER):
        assert mark({"by": local_os_user()}, "by")["by_identity"] == "local-os-user"
    with acting_identity(CLI_AS_USER):
        assert current_identity() == "cli-as-user"
    assert current_identity() is None


def test_old_job_records_round_trip_unmarked() -> None:
    data = {"approved_by": "studio-user", "approved_at": "2026-01-01T00:00:00Z", "note": None}
    assert ProductionJobApproval.from_dict(data).to_dict() == data


def test_local_os_user_is_safe_for_records() -> None:
    name = local_os_user()
    assert name and all(c.isalnum() or c in "_-" for c in name)


def test_agents_cli_defaults_to_the_os_user_not_cli_diagnostic() -> None:
    import inspect

    from numeria_forge.commands import agents

    for command in (agents.run_command, agents.run_loop_command):
        assert inspect.signature(command).parameters["as_user"].default.default is None
    source = inspect.getsource(agents)
    assert '"cli-diagnostic"' not in source
