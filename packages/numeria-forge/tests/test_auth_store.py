"""The ``var/auth/`` store (Canon Write Access Hardening B1). Temp roots only."""

from __future__ import annotations

import stat

import pytest

from numeria_forge.auth_store import (
    METHOD_ID_ONLY,
    METHOD_PASSKEY,
    SESSION_ABSOLUTE_SECONDS,
    AuthStore,
    AuthStoreError,
)


@pytest.fixture
def store(tmp_path) -> AuthStore:
    return AuthStore(tmp_path)


def _passkey(store: AuthStore, user: str = "FIX-USR-000001", cred: bytes = b"\x01" * 16):
    return store.add_credential(user_id=user, credential_id=cred, public_key=b"pk", sign_count=0, label="FIX key")


def test_tokens_are_never_stored_and_files_are_private(store: AuthStore) -> None:
    token, session = store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY)
    files = list(store.root.rglob("*.json"))
    assert files and all(token not in f.read_text() for f in files)
    assert all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in files)
    assert stat.S_IMODE(store.root.stat().st_mode) == 0o700
    assert store.resolve_session(token).session_id == session.session_id
    assert store.resolve_session("not-a-token") is None


def test_sessions_expire_absolutely_even_when_active(store: AuthStore) -> None:
    token, _ = store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY, now=1000.0)
    for step in range(1, 15):  # active every 12 hours for a week
        assert store.resolve_session(token, now=1000.0 + step * 11 * 3600) is not None
    assert store.resolve_session(token, now=1000.0 + SESSION_ABSOLUTE_SECONDS + 1) is None


def test_revoking_sessions(store: AuthStore) -> None:
    tokens = [store.create_session(u, method=METHOD_ID_ONLY)[0] for u in ("FIX-A", "FIX-A", "FIX-B")]
    assert store.revoke_sessions(user_id="FIX-A") == 2
    assert [store.resolve_session(t) is None for t in tokens] == [True, True, False]
    assert store.revoke_sessions() == 1
    assert store.list_sessions() == []


def test_removing_a_passkey_ends_its_sessions_only(store: AuthStore) -> None:
    key = _passkey(store)
    by_key, _ = store.create_session("FIX-USR-000001", method=METHOD_PASSKEY, credential_id=key.credential_id)
    other, _ = store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY)
    store.revoke_credential(key.credential_id)
    assert store.resolve_session(by_key) is None
    assert store.resolve_session(other) is not None
    assert store.list_credentials() == []
    assert len(store.list_credentials(include_revoked=True)) == 1


def test_a_challenge_is_single_use_and_purpose_bound(store: AuthStore) -> None:
    challenge = store.create_challenge("sign-in")
    assert store.consume_challenge(challenge, "sign-in")["purpose"] == "sign-in"
    with pytest.raises(AuthStoreError):
        store.consume_challenge(challenge, "sign-in")
    other = store.create_challenge("register")
    with pytest.raises(AuthStoreError):
        store.consume_challenge(other, "sign-in")
    with pytest.raises(AuthStoreError):  # consumed by the wrong-purpose attempt
        store.consume_challenge(other, "register")


def test_counters_only_go_up(store: AuthStore) -> None:
    key = _passkey(store)
    store.record_use(key.credential_id, 3)
    with pytest.raises(AuthStoreError, match="counter"):
        store.record_use(key.credential_id, 3)
    flagged = store.get_credential(key.credential_id)
    assert flagged.sign_count == 3 and flagged.counter_warning_at is not None


def test_authenticators_without_counters_are_accepted(store: AuthStore) -> None:
    """Many platform passkeys always report 0; that's allowed."""

    key = _passkey(store)
    store.record_use(key.credential_id, 0)
    store.record_use(key.credential_id, 0)
    assert store.get_credential(key.credential_id).counter_warning_at is None


def test_a_passkey_can_be_registered_only_once(store: AuthStore) -> None:
    _passkey(store)
    with pytest.raises(AuthStoreError, match="already registered"):
        _passkey(store, user="FIX-USR-000002")


def test_enrolment_codes_are_single_use_and_case_insensitive(store: AuthStore) -> None:
    code = store.create_enrolment("FIX-USR-000001")
    assert store.peek_enrolment(code.lower().replace("-", " ")) == "FIX-USR-000001"
    assert store.consume_enrolment(code) == "FIX-USR-000001"
    with pytest.raises(AuthStoreError):
        store.consume_enrolment(code)


def test_session_ids_must_be_hashes(store: AuthStore) -> None:
    with pytest.raises(AuthStoreError):
        store.revoke_session("../credentials/x")


# ------------------------------------------------------------ durability
#
# Review finding (2026-12-24): the store flushed each file before renaming
# it, but not the folder afterwards, nor after deletions. A rename or a
# deletion is an entry in the folder, so after a power cut a revoked
# session or a used challenge or set-up code could come back. Every
# rename, deletion and new folder must now be followed by a flush of the
# folder that holds it, before the call returns.


@pytest.fixture
def journal(monkeypatch):
    """Records, in order, every rename, deletion, new folder and folder flush."""

    import os

    import numeria_forge.auth_store as module

    events: list[tuple[str, str]] = []
    real_replace, real_unlink, real_mkdir = os.replace, os.unlink, type(module.Path()).mkdir

    def replace(src, dst, *args, **kwargs):
        real_replace(src, dst, *args, **kwargs)
        events.append(("rename", str(module.Path(dst).parent)))

    def unlink(path, *args, **kwargs):
        real_unlink(path, *args, **kwargs)
        if not module.Path(path).name.startswith(".tmp-"):
            events.append(("delete", str(module.Path(path).parent)))

    def mkdir(self, *args, **kwargs):
        real_mkdir(self, *args, **kwargs)
        events.append(("mkdir", str(self.parent)))

    def fsync_dir(path):
        events.append(("flush", str(path)))

    monkeypatch.setattr(module.os, "replace", replace)
    monkeypatch.setattr(module.os, "unlink", unlink)
    monkeypatch.setattr(type(module.Path()), "mkdir", mkdir)
    monkeypatch.setattr(module, "fsync_dir", fsync_dir)
    return events


def _assert_each_change_flushed(events: list[tuple[str, str]]) -> None:
    changes = [i for i, (kind, _) in enumerate(events) if kind != "flush"]
    assert changes, "no change was recorded"
    for index in changes:
        kind, folder = events[index]
        later = events[index + 1:]
        assert ("flush", folder) in later, f"{kind} in {folder} was never followed by a folder flush: {events}"


def test_every_operation_flushes_the_folder_it_changed(store: AuthStore, journal) -> None:
    operations = {
        "create session": lambda: store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY),
        "revoke session": lambda: store.revoke_session(store.list_sessions()[0].session_id),
        "revoke all sessions": lambda: (store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY), store.revoke_sessions()),
        "add passkey": lambda: _passkey(store),
        "record sign-in": lambda: store.record_use(store.list_credentials()[0].credential_id, 1),
        "remove passkey": lambda: store.revoke_credential(store.list_credentials()[0].credential_id),
        "consume challenge": lambda: store.consume_challenge(store.create_challenge("sign-in"), "sign-in"),
        "consume set-up code": lambda: store.consume_enrolment(store.create_enrolment("FIX-USR-000001")),
    }
    for name, operation in operations.items():
        journal.clear()
        operation()
        assert journal, name
        _assert_each_change_flushed(journal)


def test_a_used_challenge_and_set_up_code_are_deleted_durably_before_returning(store: AuthStore, journal) -> None:
    challenge = store.create_challenge("sign-in")
    code = store.create_enrolment("FIX-USR-000001")
    journal.clear()
    store.consume_challenge(challenge, "sign-in")
    assert journal[:2] == [("delete", str(store.root / "challenges")), ("flush", str(store.root / "challenges"))]
    journal.clear()
    store.consume_enrolment(code)
    assert journal[:2] == [("delete", str(store.root / "enrolment")), ("flush", str(store.root / "enrolment"))]


def test_a_revocation_is_durable_before_returning(store: AuthStore, journal) -> None:
    _, session = store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY)
    journal.clear()
    store.revoke_session(session.session_id)
    assert journal[-2:] == [("rename", str(store.root / "sessions")), ("flush", str(store.root / "sessions"))]


def test_new_folders_are_flushed_into_their_parents(tmp_path, journal) -> None:
    store = AuthStore(tmp_path)
    store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY)
    for folder in (tmp_path / "var", store.root, store.root / "sessions"):
        assert ("mkdir", str(folder.parent)) in journal
        assert journal.index(("flush", str(folder.parent))) > journal.index(("mkdir", str(folder.parent)))


def test_the_real_flush_is_used(monkeypatch, store: AuthStore) -> None:
    """The store calls the integrity module's full flush (F_FULLFSYNC on
    macOS), not just Python's buffered write."""

    import numeria_forge.auth_store as module

    flushed_files: list[int] = []
    flushed_folders: list[str] = []
    monkeypatch.setattr(module, "full_fsync", lambda fd: flushed_files.append(fd))
    monkeypatch.setattr(module, "fsync_dir", lambda path: flushed_folders.append(str(path)))
    token, session = store.create_session("FIX-USR-000001", method=METHOD_ID_ONLY)
    assert flushed_files and str(store.root / "sessions") in flushed_folders
