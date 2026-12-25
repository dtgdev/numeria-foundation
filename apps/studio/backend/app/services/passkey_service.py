"""Passkey sign-in and registration (Canon Write Access Hardening B1).

The WebAuthn ceremonies, done with ``webauthn`` (py_webauthn). Storage is
:mod:`numeria_forge.auth_store` (``var/auth/``).

* **User verification is required** (Face ID, Touch ID, Windows Hello or
  a security-key PIN), not just a tap.
* **Credentials are discoverable**, so sign-in needs no user name.
* **Attestation is ``none``**: we don't ask which device made the key.
* **Every challenge is single-use** and lives 5 minutes. The server
  takes the challenge out of the store before checking the signature, so
  a replayed or concurrent response can't use it twice.
* **The first passkey of a user** needs a one-time code from the local
  CLI (``forge auth enrol``, plan P3). Another passkey can be added from
  a session that signed in with a passkey in the last 5 minutes.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import parse_authentication_credential_json, parse_registration_credential_json
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from numeria_forge.auth_store import (
    METHOD_PASSKEY,
    RECENT_SIGN_IN_SECONDS,
    AuthStoreError,
    Session,
    b64url,
    b64url_decode,
    enrolment_hash,
)

from app.core.auth_config import RP_NAME, AuthConfig, load_auth_config
from app.models.auth import UserSummary
from app.services.auth_service import auth_service
from app.services.session import auth_store

PURPOSE_SIGN_IN = "sign-in"
PURPOSE_REGISTER = "register"
TIMEOUT_MS = 120_000


class PasskeyError(Exception):
    """A refused ceremony. ``code`` is the API error code."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _config() -> AuthConfig:
    config = load_auth_config()
    if not config.rp_id or not config.origins:
        raise PasskeyError(
            "passkeys_not_configured",
            "Passkeys aren't available: no Studio origin on the passkey site is configured.",
            503,
        )
    return config


def _client_challenge(credential: dict) -> bytes:
    """The challenge the browser signed, read from its clientDataJSON."""

    try:
        client_data = json.loads(b64url_decode(credential["response"]["clientDataJSON"]))
        return b64url_decode(client_data["challenge"])
    except (KeyError, TypeError, ValueError) as error:
        raise PasskeyError("passkey_invalid", "The passkey response couldn't be read.") from error


def _take_challenge(credential: dict, purpose: str) -> dict:
    challenge = _client_challenge(credential)
    try:
        record = auth_store().consume_challenge(challenge, purpose)
    except AuthStoreError as error:
        raise PasskeyError("passkey_challenge_invalid", str(error)) from error
    record["challenge"] = challenge
    return record


# ------------------------------------------------------------------ sign-in


def sign_in_options() -> dict:
    config = _config()
    challenge = auth_store().create_challenge(PURPOSE_SIGN_IN)
    options = generate_authentication_options(
        rp_id=config.rp_id,
        challenge=challenge,
        timeout=TIMEOUT_MS,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return json.loads(options_to_json(options))


@dataclass
class SignIn:
    user: UserSummary
    token: str
    credential_label: str


def sign_in(credential: dict) -> SignIn:
    """Verify a sign-in response and start a passkey session."""

    config = _config()
    record = _take_challenge(credential, PURPOSE_SIGN_IN)
    store = auth_store()
    stored = store.get_credential(str(credential.get("rawId") or credential.get("id") or ""))
    if stored is None or not stored.active:
        raise PasskeyError("passkey_unknown", "This passkey isn't registered here, or was removed.", 401)
    try:
        parsed = parse_authentication_credential_json(credential)
        verified = verify_authentication_response(
            credential=parsed,
            expected_challenge=record["challenge"],
            expected_rp_id=config.rp_id,
            expected_origin=list(config.origins),
            credential_public_key=b64url_decode(stored.public_key),
            # The counter is checked by the store (record_use), which also
            # flags a passkey whose counter goes backwards.
            credential_current_sign_count=0,
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError, KeyError, TypeError) as error:
        raise PasskeyError("passkey_invalid", f"The passkey sign-in couldn't be verified: {error}", 401) from error
    if b64url(verified.credential_id) != stored.credential_id:
        raise PasskeyError("passkey_invalid", "The passkey response doesn't match the registered passkey.", 401)
    user = auth_service.active_user(stored.user_id)
    if user is None:
        raise PasskeyError("user_inactive", "This passkey's user isn't active.", 403)
    try:
        store.record_use(stored.credential_id, verified.new_sign_count)
    except AuthStoreError as error:
        raise PasskeyError("passkey_counter", str(error), 401) from error
    token = auth_service.start_session(user.id, method=METHOD_PASSKEY, credential_id=stored.credential_id)
    return SignIn(user=user, token=token, credential_label=stored.label)


# ------------------------------------------------------------- registration


def _registering_user(enrolment_code: str | None, session: Session | None) -> tuple[str, str | None]:
    """Who may register a passkey now: by a CLI code, or a recent passkey session."""

    if enrolment_code:
        try:
            return auth_store().peek_enrolment(enrolment_code), enrolment_hash(enrolment_code)
        except AuthStoreError as error:
            raise PasskeyError("enrolment_invalid", str(error), 403) from error
    if session is None:
        raise PasskeyError(
            "enrolment_required",
            "To set up your first passkey, ask for a set-up code (`forge auth enrol --user <your ID>`).",
            401,
        )
    if session.method != METHOD_PASSKEY or time.time() - session.authenticated_at > RECENT_SIGN_IN_SECONDS:
        raise PasskeyError(
            "recent_sign_in_required",
            "To add another passkey, sign in with an existing passkey again first, or use a set-up code.",
            403,
        )
    return session.user_id, None


def registration_options(enrolment_code: str | None, session: Session | None) -> dict:
    config = _config()
    user_id, enrolment = _registering_user(enrolment_code, session)
    user = auth_service.active_user(user_id)
    if user is None:
        raise PasskeyError("user_inactive", "This user isn't active.", 403)
    store = auth_store()
    challenge = store.create_challenge(PURPOSE_REGISTER, user_id=user_id, enrolment=enrolment)
    existing = [
        PublicKeyCredentialDescriptor(id=b64url_decode(c.credential_id))
        for c in store.list_credentials(user_id)
    ]
    options = generate_registration_options(
        rp_id=config.rp_id,
        rp_name=RP_NAME,
        user_name=user.email or user.id,
        user_id=user.id.encode("utf-8"),
        user_display_name=user.display_name,
        challenge=challenge,
        timeout=TIMEOUT_MS,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=existing,
    )
    return json.loads(options_to_json(options))


def register(credential: dict, label: str, enrolment_code: str | None, session: Session | None) -> UserSummary:
    """Verify a registration response and store the new passkey."""

    config = _config()
    record = _take_challenge(credential, PURPOSE_REGISTER)
    user_id, enrolment = _registering_user(enrolment_code, session)
    if record.get("user_id") != user_id or record.get("enrolment") != enrolment:
        raise PasskeyError("passkey_challenge_invalid", "This registration was started for someone else. Try again.", 403)
    user = auth_service.active_user(user_id)
    if user is None:
        raise PasskeyError("user_inactive", "This user isn't active.", 403)
    try:
        parsed = parse_registration_credential_json(credential)
        verified = verify_registration_response(
            credential=parsed,
            expected_challenge=record["challenge"],
            expected_rp_id=config.rp_id,
            expected_origin=list(config.origins),
            require_user_verification=True,
        )
    except (WebAuthnException, ValueError, KeyError, TypeError) as error:
        raise PasskeyError("passkey_invalid", f"The new passkey couldn't be verified: {error}") from error
    store = auth_store()
    if enrolment_code:
        # Used up only now, once the passkey itself has been verified.
        try:
            store.consume_enrolment(enrolment_code)
        except AuthStoreError as error:
            raise PasskeyError("enrolment_invalid", str(error), 403) from error
    transports = list(getattr(parsed.response, "transports", None) or [])
    try:
        store.add_credential(
            user_id=user_id,
            credential_id=verified.credential_id,
            public_key=verified.credential_public_key,
            sign_count=verified.sign_count,
            label=label,
            transports=[getattr(t, "value", str(t)) for t in transports],
        )
    except AuthStoreError as error:
        raise PasskeyError("passkey_exists", str(error), 409) from error
    return user
