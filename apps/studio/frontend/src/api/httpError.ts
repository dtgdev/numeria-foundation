/** v4.8.4 -- shared by every `api/*.ts` module's `request()`/`postJson()`/
 * `patchJson()` fetch wrapper. FastAPI's default validation-error response
 * shape is `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` --
 * an ARRAY of objects, not a string. Every one of these wrappers either
 * passed that array straight into `new Error()` (which silently
 * stringifies a one-item array of an object to the literal, useless
 * string "[object Object]" -- the exact message a real user saw on a
 * genuine validation failure) or discarded it and fell back to a generic
 * "Request failed" message. This extracts a real, readable message from
 * whichever shape the backend actually sent: a plain string `detail`
 * (every handwritten `HTTPException(..., detail="...")` in this backend),
 * a FastAPI validation-error array, or nothing at all. */
export function extractErrorMessage(payload: unknown, response: Response): string {
  const fallback = `Request failed: ${response.status} ${response.statusText}`;

  if (!payload || typeof payload !== "object" || !("detail" in payload)) {
    return fallback;
  }

  const detail = (payload as { detail?: unknown }).detail;

  if (typeof detail === "string" && detail) {
    return detail;
  }

  // Canon Write Integrity (F1, Studio Draft Lane Phase 0): integrity
  // errors -- 409 `ambiguous_id`, 404 `not_found`, 422
  // `canon_write_rejected`, 503 `canon_scan_incomplete` and
  // `canon_write_unavailable` -- send an OBJECT `detail`
  // (`{code, message, paths?, findings?}`), which used to fall through to
  // the generic "Request failed" text. Show its own message, plus the
  // affected files or the specific findings when the backend lists them.
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const message = describeObjectDetail(detail as Record<string, unknown>);
    if (message) {
      return message;
    }
  }

  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          const rawLoc = (item as { loc?: unknown }).loc;
          const loc = Array.isArray(rawLoc)
            ? rawLoc.filter((part) => part !== "body").join(".")
            : "";
          const msg = String((item as { msg: unknown }).msg);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return null;
      })
      .filter((message): message is string => Boolean(message));

    if (messages.length > 0) {
      return messages.join("; ");
    }
  }

  return fallback;
}

const MAX_LISTED = 3;

function listWithMore(items: string[]): string {
  const shown = items.slice(0, MAX_LISTED).join(", ");
  const more = items.length - MAX_LISTED;
  return more > 0 ? `${shown} and ${more} more` : shown;
}

function describeObjectDetail(detail: Record<string, unknown>): string | null {
  const message = typeof detail.message === "string" ? detail.message.trim() : "";
  if (!message) {
    return null;
  }

  const parts = [message];

  // 422 canon_write_rejected: the findings say exactly what failed.
  if (Array.isArray(detail.findings)) {
    const findings = detail.findings
      .map((finding) =>
        finding && typeof finding === "object" && typeof (finding as { message?: unknown }).message === "string"
          ? ((finding as { message: string }).message).trim()
          : "",
      )
      .filter((text) => text && text !== message);
    if (findings.length > 0) {
      parts.push(listWithMore(findings));
    }
  }

  // 409 ambiguous_id / 503 canon_scan_incomplete: the files involved.
  if (Array.isArray(detail.paths)) {
    const paths = detail.paths.filter((path): path is string => typeof path === "string" && path.length > 0);
    if (paths.length > 0) {
      parts.push(`Files: ${listWithMore(paths)}`);
    }
  }

  return parts.join(" — ");
}
