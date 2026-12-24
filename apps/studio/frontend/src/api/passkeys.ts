/** Passkey sign-in and registration (Canon Write Access Hardening B1).
 *
 * Uses the browser's own WebAuthn API (`navigator.credentials`), with
 * the small conversions it needs between the JSON the backend sends and
 * the `ArrayBuffer`s the browser wants (plan decision P6: no extra
 * dependency). The backend does all the checking; this only carries the
 * challenge to the authenticator and the signed answer back.
 *
 * Passkeys belong to the site `localhost`, so the Studio and its API both
 * run on `localhost` (not `127.0.0.1`). */

import { extractErrorMessage } from "./httpError";
import type { UserSummary } from "./auth";

const API_BASE_URL: string = import.meta.env.VITE_NUMERIA_API_BASE_URL ?? "http://localhost:8001";

export class PasskeyError extends Error {
  readonly code: string | null;

  constructor(message: string, code: string | null = null) {
    super(message);
    this.code = code;
  }
}

export interface AuthConfig {
  mode: "id-only" | "passkey";
  id_only_sign_in: boolean;
  passkeys: boolean;
  rp_id: string;
}

export interface PasskeySummary {
  credential_id: string;
  label: string;
  created_at: number;
  last_used_at: number | null;
  counter_warning: boolean;
}

export interface SessionSummary {
  session_id: string;
  signed_in_with: "passkey" | "id-only";
  created_at: number;
  last_seen_at: number;
  current: boolean;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (response.status === 204) return undefined as T;
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? (payload as { detail: unknown }).detail
        : null;
    const code =
      detail && typeof detail === "object" && "code" in detail
        ? String((detail as { code: unknown }).code)
        : null;
    throw new PasskeyError(extractErrorMessage(payload, response), code);
  }
  return payload as T;
}

// ------------------------------------------------------------ encoding

export function base64urlToBuffer(value: string): ArrayBuffer {
  const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

export function bufferToBase64url(buffer: ArrayBuffer | ArrayBufferView): string {
  const bytes =
    buffer instanceof ArrayBuffer
      ? new Uint8Array(buffer)
      : new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

type Json = Record<string, unknown>;

function descriptors(list: unknown): PublicKeyCredentialDescriptor[] | undefined {
  if (!Array.isArray(list)) return undefined;
  return list.map((item: Json) => ({
    type: "public-key",
    id: base64urlToBuffer(String(item.id)),
    transports: item.transports as AuthenticatorTransport[] | undefined,
  }));
}

function creationOptions(json: Json): PublicKeyCredentialCreationOptions {
  const user = json.user as Json;
  return {
    ...(json as unknown as PublicKeyCredentialCreationOptions),
    challenge: base64urlToBuffer(String(json.challenge)),
    user: { ...(user as unknown as PublicKeyCredentialUserEntity), id: base64urlToBuffer(String(user.id)) },
    excludeCredentials: descriptors(json.excludeCredentials),
  };
}

function requestOptions(json: Json): PublicKeyCredentialRequestOptions {
  return {
    ...(json as unknown as PublicKeyCredentialRequestOptions),
    challenge: base64urlToBuffer(String(json.challenge)),
    allowCredentials: descriptors(json.allowCredentials),
  };
}

function registrationJson(credential: PublicKeyCredential): Json {
  const response = credential.response as AuthenticatorAttestationResponse;
  return {
    id: credential.id,
    rawId: bufferToBase64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: bufferToBase64url(response.clientDataJSON),
      attestationObject: bufferToBase64url(response.attestationObject),
      transports: typeof response.getTransports === "function" ? response.getTransports() : [],
    },
    clientExtensionResults: credential.getClientExtensionResults(),
    authenticatorAttachment: credential.authenticatorAttachment ?? undefined,
  };
}

function assertionJson(credential: PublicKeyCredential): Json {
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    id: credential.id,
    rawId: bufferToBase64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: bufferToBase64url(response.clientDataJSON),
      authenticatorData: bufferToBase64url(response.authenticatorData),
      signature: bufferToBase64url(response.signature),
      userHandle: response.userHandle ? bufferToBase64url(response.userHandle) : undefined,
    },
    clientExtensionResults: credential.getClientExtensionResults(),
    authenticatorAttachment: credential.authenticatorAttachment ?? undefined,
  };
}

/** The browser said no (cancelled, timed out, or no passkey here). */
function browserRefusal(error: unknown): PasskeyError {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "AbortError") {
    return new PasskeyError("The passkey request was cancelled or timed out.", "cancelled");
  }
  if (name === "SecurityError") {
    return new PasskeyError(
      "This page can't use passkeys. Open the Studio at http://localhost (not 127.0.0.1).",
      "insecure_origin",
    );
  }
  if (name === "InvalidStateError") {
    return new PasskeyError("This device already has a passkey for this account.", "passkey_exists");
  }
  return new PasskeyError(error instanceof Error ? error.message : "Passkeys aren't available here.");
}

export function passkeysSupported(): boolean {
  return typeof window !== "undefined" && typeof window.PublicKeyCredential === "function";
}

// ------------------------------------------------------------- calls

export function getAuthConfig(): Promise<AuthConfig> {
  return call<AuthConfig>("/api/auth/config");
}

export async function signInWithPasskey(): Promise<UserSummary> {
  const options = await call<Json>("/api/auth/passkey/options", { method: "POST" });
  let credential: Credential | null;
  try {
    credential = await navigator.credentials.get({ publicKey: requestOptions(options) });
  } catch (error) {
    throw browserRefusal(error);
  }
  if (!credential) throw new PasskeyError("No passkey was chosen.", "cancelled");
  return call<UserSummary>("/api/auth/passkey/verify", {
    method: "POST",
    body: JSON.stringify(assertionJson(credential as PublicKeyCredential)),
  });
}

/** Register a passkey: with a CLI set-up code, or (no code) from a session
 * that signed in with a passkey in the last few minutes. */
export async function registerPasskey(label: string, enrolmentCode: string | null): Promise<UserSummary> {
  const options = await call<Json>("/api/auth/passkey/register/options", {
    method: "POST",
    body: JSON.stringify({ enrolment_code: enrolmentCode }),
  });
  let credential: Credential | null;
  try {
    credential = await navigator.credentials.create({ publicKey: creationOptions(options) });
  } catch (error) {
    throw browserRefusal(error);
  }
  if (!credential) throw new PasskeyError("No passkey was created.", "cancelled");
  return call<UserSummary>("/api/auth/passkey/register/verify", {
    method: "POST",
    body: JSON.stringify({
      credential: registrationJson(credential as PublicKeyCredential),
      label,
      enrolment_code: enrolmentCode,
    }),
  });
}

export function listPasskeys(): Promise<PasskeySummary[]> {
  return call<PasskeySummary[]>("/api/auth/passkeys");
}

export function removePasskey(credentialId: string): Promise<void> {
  return call<void>(`/api/auth/passkeys/${encodeURIComponent(credentialId)}`, { method: "DELETE" });
}

export function listSessions(): Promise<SessionSummary[]> {
  return call<SessionSummary[]>("/api/auth/sessions");
}

export function endSession(sessionId: string): Promise<void> {
  return call<void>(`/api/auth/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
}
