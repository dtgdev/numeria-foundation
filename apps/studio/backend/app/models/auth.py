"""Pydantic models for `/api/auth/*` (v0.83.0 -- "Authentication").

Deliberately thin: there's no password, no OAuth profile, nothing to
model beyond "which known `User` is this." `UserSummary` mirrors the
handful of `User` fields the sign-in picker and "Signed in as ..."
control actually need -- not a full `User` entity dump.
"""

from __future__ import annotations

from pydantic import BaseModel


class UserSummary(BaseModel):
    id: str
    display_name: str
    email: str


class LoginRequest(BaseModel):
    #: A `NUM-USR-######` id or an email -- matches `resolve_user()`'s
    #: own accepted shapes, the same as every other `user`-identifying
    #: field across this project (`--as-user`, `AddMemberRequest.user`,
    #: ...). No password field exists here at all: this release's
    #: confirmed scope is "no passwords anywhere."
    identifier: str
