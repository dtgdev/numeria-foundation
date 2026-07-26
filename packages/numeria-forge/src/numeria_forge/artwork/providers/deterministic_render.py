"""`DeterministicRenderProvider` -- the one `ArtworkProvider` adapter
shipped in v0.67.0 ("Artwork Generation Pipeline").

Why local and not a cloud image-generation API: this sandbox has no
outbound network access and no API key for any image-generation
vendor is configured anywhere in this repo -- the exact same
constraint `LocalToneSynthesizerProvider` (v0.64.0) documents for
audio, applied here to images. Building the pipeline's real production
step -- real generated image bytes, real dimension/format/integrity
validation, a real generate/review/approve/publish/regenerate
workflow -- against a provider that could never actually run here
would leave the entire release unverifiable. `ArtworkProvider`
(`base.py`) is provider-agnostic; a real cloud adapter can be added
later behind the same interface without touching `pipeline.py`, the
CLI, or the compiler.

Not real image generation. A deterministic geometric pattern rendered
as a raw PNG, using only the standard library (`zlib` for DEFLATE
compression and CRC32, `struct` for binary packing -- no Pillow or any
other imaging dependency, which matters because `pip install` fails in
this sandbox, the same reasoning that keeps every other new dependency
out of this project). The prompt's own text, combined with an integer
`seed` from `generation_params`, is hashed to derive a base color and
a tile pattern, so two different prompts -- or two takes generated
from the *same* prompt with different seeds -- reliably render
visibly different images, and -- critically for reproducibility and
testing, matching `LocalToneSynthesizerProvider`'s own guarantee -- the
exact same prompt, seed, and generation_params always produce the
exact same image bytes, never a random draw.

v0.68.0 -- "Artwork Studio Redesign" added the `seed` input. Before
this, `_render_pixels()` hashed only `prompt.text`, so two takes
generated back-to-back for the same unchanged Artwork slot (identical
governed prompt both times) rendered byte-identical images despite
being logged as separate "attempts" -- confirmed directly against the
two real Detective Derivative takes generated in the v0.67.0 proof of
concept, which were in fact sha256-identical. `pipeline.generate_take()`
now defaults `generation_params["seed"]` to the take's own
`attempt_number` when the caller doesn't supply one, so "regenerate"
produces a genuinely different image by default while a caller who
wants byte-for-byte reproducibility can still pin an explicit seed.
"""

from __future__ import annotations

import hashlib
import struct
import zlib

from numeria_forge.artwork.prompt import ArtworkPrompt
from numeria_forge.artwork.providers.base import ArtworkProvider, GeneratedImage

DEFAULT_WIDTH_PX = 256
DEFAULT_HEIGHT_PX = 256
TILE_SIZE_PX = 32

PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def _encode_png(*, width: int, height: int, pixels: bytes) -> bytes:
    """`pixels` is `height * width * 3` raw RGB bytes, row-major,
    top-to-bottom. Wraps them into a minimal valid PNG: signature,
    IHDR (8-bit RGB truecolor, no interlace), one IDAT chunk (DEFLATE
    of the scanlines, each prefixed with filter-type-0/"None"), IEND.
    """

    ihdr = struct.pack(
        ">IIBBBBB",
        width,
        height,
        8,  # bit depth
        2,  # color type: truecolor (RGB, no alpha)
        0,  # compression method
        0,  # filter method
        0,  # interlace method
    )

    row_stride = width * 3
    scanlines = bytearray()

    for row in range(height):
        scanlines.append(0)  # filter type 0 ("None") for every row
        scanlines.extend(pixels[row * row_stride : (row + 1) * row_stride])

    idat_data = zlib.compress(bytes(scanlines), level=9)

    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat_data)
        + _png_chunk(b"IEND", b"")
    )


def _color_from_hash(seed_bytes: bytes, offset: int) -> tuple[int, int, int]:
    digest = hashlib.sha256(seed_bytes + bytes([offset])).digest()
    # Keep colors away from pure black/white so tiles stay visually
    # distinguishable from the image border and from each other.
    return (
        32 + digest[0] % 192,
        32 + digest[1] % 192,
        32 + digest[2] % 192,
    )


def _render_pixels(
    *, seed_text: str, seed_value: int, width: int, height: int
) -> bytes:
    # Mixing the integer seed into the hashed bytes (not just the
    # prompt text) is what makes two takes of the same prompt render
    # differently by default -- see the module docstring's v0.68.0
    # note.
    seed = hashlib.sha256(
        seed_text.encode("utf-8") + struct.pack(">q", seed_value)
    ).digest()

    background = _color_from_hash(seed, 0)
    foreground = _color_from_hash(seed, 1)
    accent = _color_from_hash(seed, 2)

    # A stable per-tile "on/off" pattern derived from the seed, so the
    # rendered image visibly encodes the prompt without needing real
    # image generation -- each tile's color is chosen from a 3-hash
    # palette based on a deterministic hash of its own row/column.
    pixels = bytearray(width * height * 3)
    palette = (background, foreground, accent)

    tiles_x = (width + TILE_SIZE_PX - 1) // TILE_SIZE_PX
    tiles_y = (height + TILE_SIZE_PX - 1) // TILE_SIZE_PX

    # Precompute one color per tile (not per pixel) -- a tile is at
    # most TILE_SIZE_PX^2 pixels, so hashing once per tile rather than
    # once per pixel keeps this fast even at 4096x4096 (the validation
    # ceiling) while still being fully deterministic.
    tile_colors: dict[tuple[int, int], tuple[int, int, int]] = {}
    for tile_y in range(tiles_y):
        for tile_x in range(tiles_x):
            tile_digest = hashlib.sha256(
                seed + struct.pack(">II", tile_x, tile_y)
            ).digest()
            tile_colors[(tile_x, tile_y)] = palette[tile_digest[0] % 3]

    for y in range(height):
        tile_y = y // TILE_SIZE_PX
        row_offset = y * width * 3
        for x in range(width):
            tile_x = x // TILE_SIZE_PX
            color = tile_colors[(tile_x, tile_y)]

            index = row_offset + x * 3
            pixels[index] = color[0]
            pixels[index + 1] = color[1]
            pixels[index + 2] = color[2]

    return bytes(pixels)


class DeterministicRenderProvider(ArtworkProvider):
    @property
    def provider_id(self) -> str:
        return "deterministic-render"

    @property
    def provider_version(self) -> str:
        return "1.0"

    def generate(
        self, prompt: ArtworkPrompt, generation_params: dict
    ) -> GeneratedImage:
        width = int(generation_params.get("width", DEFAULT_WIDTH_PX))
        height = int(generation_params.get("height", DEFAULT_HEIGHT_PX))
        # `pipeline.generate_take()` always supplies a concrete int
        # seed (defaulting to the take's attempt_number); `0` here is
        # only reached when this provider is exercised directly,
        # bypassing the pipeline (e.g. a unit test).
        seed_value = int(generation_params.get("seed", 0))

        pixels = _render_pixels(
            seed_text=prompt.text,
            seed_value=seed_value,
            width=width,
            height=height,
        )
        png_bytes = _encode_png(width=width, height=height, pixels=pixels)

        return GeneratedImage(
            image_bytes=png_bytes,
            format="png",
            width=width,
            height=height,
        )
