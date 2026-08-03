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
