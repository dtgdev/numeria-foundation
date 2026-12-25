"""Passkey sign-in and server-side sessions (Canon Write Access Hardening B1,
plan §4). Synthetic FIX- users and roots; a software authenticator stands
in for a real device (tests/soft_authenticator.py). Nothing here reaches
the network or a real account.
"""

from __future__ import annotations

import json
import time

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import synthetic_foundation as fx
from app.main import app
from app.services.session import SESSION_COOKIE_NAME, auth_store
from soft_authenticator import ORIGIN, SoftAuthenticator

from numeria_forge import auth_store as store_module
from numeria_forge.auth_store import CHALLENGE_SECONDS, ENROLMENT_SECONDS, SESSION_IDLE_SECONDS


# ------------------------------------------------------------------ helpers


def _client() -> TestClient:
    return TestClient(app)


def _cli(*args: str):
    from numeria_forge.cli import app as forge

    return CliRunner().invoke(forge, list(args))


def _enrol(root, user: str = fx.FIX_OWNER) -> str:
    result = _cli("auth", "enrol", "--user", user, "--path", str(root), "--json")
    assert result.exit_code == 0, result.stdout
    return json.loads(result.stdout)["code"]


def _register(client: TestClient, key: SoftAuthenticator, code: str | None, *, label: str = "FIX laptop", **response_kwargs):
    options = client.post("/api/auth/passkey/register/options", json={"enrolment_code": code})
    if options.status_code != 200:
        return options
    credential = key.register(options.json(), **response_kwargs)
    return client.post(
        "/api/auth/passkey/register/verify",
        json={"credential": credential, "label": label, "enrolment_code": code},
    )


def _token(response) -> str:
    """The session token a response set (on Path=/api; the "/" one is a deletion)."""

    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{SESSION_COOKIE_NAME}=") and "Path=/api" in header:
            return header.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError("no session cookie set")


def _sign_in(client: TestClient, key: SoftAuthenticator, **response_kwargs):
    options = client.post("/api/auth/passkey/options")
    assert options.status_code == 200, options.text
    response = client.post("/api/auth/passkey/verify", json=key.sign_in(options.json(), **response_kwargs))
    if response.status_code == 200:
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, _token(response))
        client.session_token = _token(response)
    return response


def _live_sessions() -> int:
    return len(auth_store().list_sessions())


@pytest.fixture
def enrolled(synthetic_repo):
    """The FIX owner with one registered software passkey."""

    key = SoftAuthenticator()
    response = _register(_client(), key, _enrol(synthetic_repo))
    assert response.status_code == 200, response.text
    return key


# ------------------------------------------------------------- happy paths


def test_enrol_register_and_sign_in(synthetic_repo) -> None:
    key = SoftAuthenticator()
    code = _enrol(synthetic_repo)

    registered = _register(_client(), key, code)
    assert registered.status_code == 200, registered.text
    assert registered.json()["id"] == fx.FIX_OWNER

    client = _client()
    signed = _sign_in(client, key)
    assert signed.status_code == 200, signed.text
    assert signed.json()["id"] == fx.FIX_OWNER
    assert client.get("/api/auth/me").json()["id"] == fx.FIX_OWNER
    access = client.get("/api/auth/canon-access").json()
    assert access["identity"] == "authenticated"
    assert access["signed_in_with"] == "passkey"
    assert access["capabilities"] == ["canon.write", "media.generate", "media.approve", "media.publish", "members.manage"]


def test_a_passkey_session_marks_canon_writes_authenticated(enrolled, monkeypatch) -> None:
    """A7 after B1: the guard hands the write gate `authenticated`."""

    import app.core.canon_guard as guard

    seen: list[str] = []

    class Gate:
        def authorize(self, *, capability, actor, identity):
            seen.append((actor, identity))

    monkeypatch.setattr(guard, "current_request_gate", lambda: Gate())
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    client.post("/api/creator/concepts/publish", json={})  # body is invalid; the guard runs first
    assert seen and seen[0] == (fx.FIX_OWNER, "authenticated")

    id_only = _client()
    login = id_only.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
    id_only.cookies.set(SESSION_COOKIE_NAME, _token(login))
    seen.clear()
    id_only.post("/api/creator/concepts/publish", json={})
    assert seen and seen[0] == (fx.FIX_OWNER, "local-unverified")


def test_session_cookie_is_strict_http_only_secure_and_api_scoped(enrolled) -> None:
    options = _client().post("/api/auth/passkey/options").json()
    response = _client().post("/api/auth/passkey/verify", json=enrolled.sign_in(options))
    cookie = next(
        h for h in response.headers.get_list("set-cookie")
        if h.startswith(f"{SESSION_COOKIE_NAME}=") and "Path=/api" in h
    )
    parts = {p.strip().lower() for p in cookie.split(";")}
    assert {"httponly", "secure", "samesite=strict", "path=/api"} <= parts
    # The pre-B1 cookie on "/" is cleared.
    assert any(h.startswith(f'{SESSION_COOKIE_NAME}=""') and "Path=/" in h for h in response.headers.get_list("set-cookie"))


# ------------------------------------------------------------- refused sign-ins


def _refused(client: TestClient, response, *, code: str, before: int) -> None:
    assert response.status_code in (400, 401, 403), response.text
    assert response.json()["detail"]["code"] == code, response.text
    assert not any(h.startswith(f"{SESSION_COOKIE_NAME}=") and "Path=/api" in h and "Max-Age=0" not in h
                   for h in response.headers.get_list("set-cookie"))
    assert _live_sessions() == before


def test_a_replayed_sign_in_is_refused(enrolled) -> None:
    client = _client()
    options = client.post("/api/auth/passkey/options").json()
    credential = enrolled.sign_in(options)
    assert client.post("/api/auth/passkey/verify", json=credential).status_code == 200
    before = _live_sessions()
    _refused(client, client.post("/api/auth/passkey/verify", json=credential), code="passkey_challenge_invalid", before=before)


def test_an_unknown_challenge_is_refused(enrolled) -> None:
    before = _live_sessions()
    made_up = {"challenge": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "rpId": "localhost"}
    _refused(_client(), _client().post("/api/auth/passkey/verify", json=enrolled.sign_in(made_up)),
             code="passkey_challenge_invalid", before=before)


def test_an_expired_challenge_is_refused(enrolled, monkeypatch) -> None:
    client = _client()
    options = client.post("/api/auth/passkey/options").json()
    real = time.time
    monkeypatch.setattr(store_module.time, "time", lambda: real() + CHALLENGE_SECONDS + 1)
    before = _live_sessions()
    _refused(client, client.post("/api/auth/passkey/verify", json=enrolled.sign_in(options)),
             code="passkey_challenge_invalid", before=before)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"origin": "http://evil.example:5173"},
        {"origin": "http://127.0.0.1:5173"},
        {"rp_id": "evil.example"},
        {"tamper": True},
        {"user_verified": False},
    ],
    ids=["other-origin", "ip-origin", "other-rp-id", "bad-signature", "no-user-verification"],
)
def test_a_wrong_response_is_refused(enrolled, kwargs) -> None:
    before = _live_sessions()
    _refused(_client(), _sign_in(_client(), enrolled, **kwargs), code="passkey_invalid", before=before)


def test_an_unregistered_passkey_is_refused(enrolled) -> None:
    before = _live_sessions()
    _refused(_client(), _sign_in(_client(), SoftAuthenticator()), code="passkey_unknown", before=before)


def test_a_removed_passkey_is_refused_and_its_sessions_end(enrolled) -> None:
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    assert client.get("/api/auth/me").json()["id"] == fx.FIX_OWNER

    assert _cli("auth", "passkeys", "revoke", enrolled.id[:12], "--path", str(auth_store().root.parents[1])).exit_code == 0

    assert client.get("/api/auth/me").json() is None  # its session ended
    assert client.post("/api/creator/concepts/publish", json={}).status_code == 401
    before = _live_sessions()
    _refused(_client(), _sign_in(_client(), enrolled), code="passkey_unknown", before=before)


def test_an_inactive_user_is_refused(enrolled, monkeypatch) -> None:
    from app.services import auth_service as module

    monkeypatch.setattr(module.auth_service, "active_user", lambda user_id: None)
    before = _live_sessions()
    _refused(_client(), _sign_in(_client(), enrolled), code="user_inactive", before=before)


def test_a_counter_that_goes_backwards_is_refused_and_flagged(enrolled) -> None:
    assert _sign_in(_client(), enrolled, counter=5).status_code == 200
    before = _live_sessions()
    _refused(_client(), _sign_in(_client(), enrolled, counter=3), code="passkey_counter", before=before)
    flagged = auth_store().get_credential(enrolled.id)
    assert flagged.counter_warning_at is not None and flagged.sign_count == 5


# ---------------------------------------------------------------- sessions


def test_sign_out_ends_the_session_on_the_server(enrolled) -> None:
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    token = client.session_token
    assert client.post("/api/auth/logout").status_code == 204

    replay = _client()
    replay.cookies.set(SESSION_COOKIE_NAME, token)
    assert replay.get("/api/auth/me").json() is None
    assert replay.post("/api/creator/concepts/publish", json={}).status_code == 401


def test_an_idle_or_old_session_is_refused(enrolled, monkeypatch) -> None:
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    real = time.time
    monkeypatch.setattr(store_module.time, "time", lambda: real() + SESSION_IDLE_SECONDS + 1)
    assert client.get("/api/auth/me").json() is None
    assert client.post("/api/creator/concepts/publish", json={}).status_code == 401


def test_your_sessions_can_be_listed_and_ended(enrolled) -> None:
    first, second = _client(), _client()
    assert _sign_in(first, enrolled).status_code == 200
    assert _sign_in(second, enrolled).status_code == 200
    sessions = first.get("/api/auth/sessions").json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other = next(s for s in sessions if not s["current"])
    assert first.delete(f"/api/auth/sessions/{other['session_id']}").status_code == 204
    assert second.get("/api/auth/me").json() is None
    assert first.get("/api/auth/me").json()["id"] == fx.FIX_OWNER


def test_someone_elses_session_or_passkey_cant_be_ended(enrolled, signed_in) -> None:
    owner = _client()
    assert _sign_in(owner, enrolled).status_code == 200
    owner_session = owner.get("/api/auth/sessions").json()[0]["session_id"]
    editor = signed_in(_client(), fx.FIX_EDITOR)
    assert editor.delete(f"/api/auth/sessions/{owner_session}").status_code == 404
    assert editor.delete(f"/api/auth/passkeys/{enrolled.id}").status_code == 404
    assert owner.get("/api/auth/me").json()["id"] == fx.FIX_OWNER
    assert auth_store().get_credential(enrolled.id).active


def test_cli_can_end_every_session(enrolled, synthetic_repo) -> None:
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    result = _cli("auth", "sessions", "revoke", "--all", "--path", str(synthetic_repo))
    assert result.exit_code == 0 and "Ended 1 session" in result.stdout
    assert client.get("/api/auth/me").json() is None


# ---------------------------------------------------------------- enrolment


def test_a_set_up_code_works_once(synthetic_repo) -> None:
    code = _enrol(synthetic_repo)
    assert _register(_client(), SoftAuthenticator(), code).status_code == 200
    again = _register(_client(), SoftAuthenticator(), code)
    assert again.status_code == 403 and again.json()["detail"]["code"] == "enrolment_invalid"
    assert len(auth_store().list_credentials(fx.FIX_OWNER)) == 1


def test_a_set_up_code_expires(synthetic_repo, monkeypatch) -> None:
    code = _enrol(synthetic_repo)
    real = time.time
    monkeypatch.setattr(store_module.time, "time", lambda: real() + ENROLMENT_SECONDS + 1)
    response = _register(_client(), SoftAuthenticator(), code)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "enrolment_invalid"


def test_only_the_codes_hash_is_stored(synthetic_repo) -> None:
    code = _enrol(synthetic_repo)
    stored = "".join(p.read_text() for p in (synthetic_repo / "var" / "auth").rglob("*.json"))
    assert code not in stored and code.replace("-", "") not in stored


def test_no_route_registers_a_first_passkey_without_a_code(synthetic_repo, signed_in) -> None:
    anonymous = _register(_client(), SoftAuthenticator(), None)
    assert anonymous.status_code == 401 and anonymous.json()["detail"]["code"] == "enrolment_required"
    id_only = _register(signed_in(_client(), fx.FIX_OWNER), SoftAuthenticator(), None)
    assert id_only.status_code == 403 and id_only.json()["detail"]["code"] == "recent_sign_in_required"
    wrong = _register(_client(), SoftAuthenticator(), "AAAA-BBBB-CCCC")
    assert wrong.status_code == 403 and wrong.json()["detail"]["code"] == "enrolment_invalid"
    assert auth_store().list_credentials() == []


def test_a_recent_passkey_session_can_add_another_passkey(enrolled, monkeypatch) -> None:
    client = _client()
    assert _sign_in(client, enrolled).status_code == 200
    second = SoftAuthenticator()
    assert _register(client, second, None, label="FIX phone").status_code == 200
    assert {c.label for c in auth_store().list_credentials(fx.FIX_OWNER)} == {"FIX laptop", "FIX phone"}

    real = time.time
    monkeypatch.setattr("app.services.passkey_service.time.time", lambda: real() + 6 * 60)
    late = _register(client, SoftAuthenticator(), None)
    assert late.status_code == 403 and late.json()["detail"]["code"] == "recent_sign_in_required"


def test_a_registration_from_another_origin_is_refused(synthetic_repo) -> None:
    code = _enrol(synthetic_repo)
    response = _register(_client(), SoftAuthenticator(), code, origin="http://evil.example:5173")
    assert response.status_code == 400 and response.json()["detail"]["code"] == "passkey_invalid"
    assert auth_store().list_credentials() == []
    # The code wasn't used up by the failed attempt.
    assert _register(_client(), SoftAuthenticator(), code).status_code == 200


# -------------------------------------------------------------------- modes


def _set_mode(root, mode: str) -> None:
    manifest = yaml.safe_load((root / "numeria.yaml").read_text())
    manifest["auth"] = {"mode": mode}
    (root / "numeria.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False))


def test_passkey_mode_turns_off_id_only_sign_in_and_the_user_list(enrolled, synthetic_repo) -> None:
    _set_mode(synthetic_repo, "passkey")
    client = _client()
    assert client.get("/api/auth/config").json() == {
        "mode": "passkey", "id_only_sign_in": False, "passkeys": True, "rp_id": "localhost",
    }
    login = client.post("/api/auth/login", json={"identifier": fx.FIX_OWNER})
    assert login.status_code == 404 and login.json()["detail"]["code"] == "id_only_sign_in_disabled"
    assert not login.headers.get_list("set-cookie")
    assert client.get("/api/auth/users").status_code == 404
    assert _sign_in(client, enrolled).status_code == 200


def test_id_only_mode_is_the_default(synthetic_repo) -> None:
    assert _client().get("/api/auth/config").json()["mode"] == "id-only"
    assert _client().get("/api/auth/users").status_code == 200


def test_an_unknown_mode_is_refused(synthetic_repo) -> None:
    from app.core.auth_config import AuthConfigurationError, load_auth_config

    _set_mode(synthetic_repo, "open")
    with pytest.raises(AuthConfigurationError):
        load_auth_config()


def test_multi_user_mode_requires_passkeys_a_real_host_and_b2(synthetic_repo) -> None:
    from app.core.auth_config import load_auth_config, multi_user_auth_problems
    from app.core.cross_site import StudioConfigurationError, check_bind_address

    env = {"NUMERIA_MULTI_USER": "1"}
    config = load_auth_config(environ=env)
    assert config.mode == "passkey" and not config.id_only_allowed
    with pytest.raises(StudioConfigurationError) as refused:
        check_bind_address(["uvicorn"], env)
    message = str(refused.value)
    assert "auth.rp_id" in message and "auth.origins" in message and "B2" in message

    manifest = yaml.safe_load((synthetic_repo / "numeria.yaml").read_text())
    manifest["auth"] = {"rp_id": "studio.fix.example", "origins": ["https://studio.fix.example"]}
    (synthetic_repo / "numeria.yaml").write_text(yaml.safe_dump(manifest))
    assert multi_user_auth_problems(load_auth_config(environ=env)) == []
    with pytest.raises(StudioConfigurationError, match="B2"):
        check_bind_address(["uvicorn"], env)  # B1 configured; B2 still missing

    manifest["auth"]["origins"] = ["http://studio.fix.example"]
    (synthetic_repo / "numeria.yaml").write_text(yaml.safe_dump(manifest))
    assert any("https" in p for p in multi_user_auth_problems(load_auth_config(environ=env)))
