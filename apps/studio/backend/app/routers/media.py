"""`/api/media/{entity_type}/{entity_id}` (v0.66.0 -- "Static Media
Serving"). The only way any binary asset under `knowledge/` is ever
served to a browser -- there is deliberately no `StaticFiles` mount
anywhere in this app exposing that directory directly. Every request
resolves through `media_service.resolve_media`, which only ever reads
a file a real `VoiceTake`/`Artwork` Canon record's own `audio.path`/
`image_path` field names, inside that record's own directory.

Supports a single-range `Range` request (`bytes=start-end`, `start-`,
or `-suffix`), the subset real `<audio>`/`<img>` elements and seek
bars actually send, and conditional `GET` via `If-None-Match` against
a SHA-256 content-hash `ETag`. Files this app serves are small
(synthetic tone-per-word WAVs, hand-sized character art), so reading
the whole file into memory per request is a deliberate, documented
simplification rather than an oversight -- streaming a chunked read
would be the right call for large media, which this Foundation
doesn't have yet.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.services.media_service import (
    MediaAssetMissingOnDiskError,
    MediaAssetUnavailableError,
    MediaEntityNotFoundError,
    MediaPathTraversalError,
    resolve_media,
)

router = APIRouter(prefix="/api/media", tags=["media"])

_RANGE_PATTERN = re.compile(r"^bytes=(\d*)-(\d*)$")


@router.get("/{entity_type}/{entity_id}")
def get_media(entity_type: str, entity_id: str, request: Request) -> Response:
    try:
        resolved = resolve_media(entity_type, entity_id)
    except MediaEntityNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except MediaAssetUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except MediaPathTraversalError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except MediaAssetMissingOnDiskError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    etag = f'"{resolved.content_hash}"'

    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=status.HTTP_304_NOT_MODIFIED,
            headers={"ETag": etag, "X-Numeria-Entity-Id": resolved.resolved_entity_id},
        )

    data = resolved.path.read_bytes()
    total_length = len(data)

    base_headers = {
        "Accept-Ranges": "bytes",
        "ETag": etag,
        "Cache-Control": "public, max-age=3600",
        "X-Numeria-Entity-Id": resolved.resolved_entity_id,
    }

    range_header = request.headers.get("range")

    if range_header:
        match = _RANGE_PATTERN.match(range_header.strip())

        if not match:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail=f"Malformed Range header: '{range_header}'.",
            )

        start_text, end_text = match.groups()

        if not start_text and not end_text:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail="Range header must specify a start or a suffix length.",
            )

        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else total_length - 1
        else:
            # A "-suffix" range (e.g. `bytes=-500`): the last N bytes.
            suffix_length = int(end_text)
            start = max(0, total_length - suffix_length)
            end = total_length - 1

        end = min(end, total_length - 1)

        if total_length == 0 or start > end or start >= total_length:
            return Response(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                headers={**base_headers, "Content-Range": f"bytes */{total_length}"},
            )

        chunk = data[start : end + 1]

        return Response(
            content=chunk,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=resolved.media_type,
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{total_length}",
                "Content-Length": str(len(chunk)),
            },
        )

    return Response(
        content=data,
        media_type=resolved.media_type,
        headers={**base_headers, "Content-Length": str(total_length)},
    )
