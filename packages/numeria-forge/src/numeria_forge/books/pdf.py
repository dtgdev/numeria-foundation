"""`build_book_pdf()` -- RenderBookPdfStage: a real, valid, hand-rolled
PDF built from the exact same `ComposedBookPage` tuple `renderer.py`
uses for HTML -- one composition source, two output formats. Not a
literal "render the compiled HTML in a browser" conversion (no
headless-browser or wkhtmltopdf-style tool can be installed in this
sandbox -- `pip install` fails here, the same constraint documented in
`artwork/providers/deterministic_render.py` and
`voice/providers/local_tone_synthesizer.py`); instead, PDF page
content streams are composed directly from the same resolved page data
the HTML renderer reads, using only `zlib`/`struct`/`hashlib` -- no
PDF library dependency, mirroring `DeterministicRenderProvider`'s own
hand-rolled-bytes approach for PNG.

Deterministic: no `CreationDate`/`ModDate`, no `/ID` (optional per the
PDF spec; omitted rather than derived from wall-clock time), stable
sequential object numbering, and page order matches
`compose_book()`'s own sort. The same Canon compiled twice produces
byte-identical PDF bytes.

Typography is intentionally basic (one standard font, Helvetica, no
embedding needed since it's one of the 14 fonts every PDF viewer must
support; approximate proportional-width text wrapping rather than
real font metrics) -- this composes real, readable pages, not
pixel-perfect print typesetting.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from numeria_forge.books.models import ComposedBookPage

PAGE_WIDTH_PT = 612.0
PAGE_HEIGHT_PT = 792.0
MARGIN_PT = 48.0
TITLE_FONT_SIZE = 20.0
BODY_FONT_SIZE = 14.0
LINE_HEIGHT_PT = 20.0
# Average glyph width as a fraction of font size -- a standard
# approximation for proportional fonts when real AFM metrics aren't
# available (no font library in this sandbox); good enough for real,
# readable line-wrapping, not pixel-perfect typesetting.
AVG_CHAR_WIDTH_FRACTION = 0.52


def _png_scanlines_to_rgb(image_bytes: bytes) -> tuple[int, int, bytes]:
    """Decode a PNG produced by
    `artwork.providers.deterministic_render._encode_png()` back to raw
    `width * height * 3` RGB bytes. Deliberately not a general PNG
    decoder -- it only needs to handle the exact format that encoder
    writes (8-bit truecolor RGB, no interlace, filter-type-0 on every
    scanline, single IDAT chunk), the same "control both ends, so the
    minimal necessary subset is enough" reasoning the encoder itself
    documents for why hand-rolled bytes are acceptable here."""

    if image_bytes[:8] != bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]):
        raise ValueError("not a PNG (bad signature)")

    offset = 8
    width = height = None
    idat_chunks: list[bytes] = []

    while offset < len(image_bytes):
        length = struct.unpack(">I", image_bytes[offset : offset + 4])[0]
        chunk_type = image_bytes[offset + 4 : offset + 8]
        data = image_bytes[offset + 8 : offset + 8 + length]

        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
            if bit_depth != 8 or color_type != 2:
                raise ValueError(
                    f"unsupported PNG format (bit_depth={bit_depth}, "
                    f"color_type={color_type}) -- only 8-bit RGB truecolor "
                    "is supported"
                )
        elif chunk_type == b"IDAT":
            idat_chunks.append(data)
        elif chunk_type == b"IEND":
            break

        offset += 8 + length + 4  # length + type + data + crc

    if width is None or height is None:
        raise ValueError("PNG missing IHDR")

    raw = zlib.decompress(b"".join(idat_chunks))
    row_stride = width * 3
    pixels = bytearray(width * height * 3)

    # v4.40.0: real provider-generated artwork (OpenAI takes published
    # through the Studio) uses the standard PNG row filters, not just
    # filter 0 like our own deterministic encoder -- so all five
    # standard reverse filters are implemented here (still 8-bit RGB
    # truecolor only). Pure byte arithmetic, fully deterministic.
    bpp = 3

    for row in range(height):
        row_start = row * (row_stride + 1)
        filter_type = raw[row_start]
        current = bytearray(
            raw[row_start + 1 : row_start + 1 + row_stride]
        )
        previous_start = (row - 1) * row_stride

        if filter_type == 0:
            pass
        elif filter_type == 1:  # Sub
            for i in range(bpp, row_stride):
                current[i] = (current[i] + current[i - bpp]) & 0xFF
        elif filter_type == 2:  # Up
            if row > 0:
                for i in range(row_stride):
                    current[i] = (
                        current[i] + pixels[previous_start + i]
                    ) & 0xFF
        elif filter_type == 3:  # Average
            for i in range(row_stride):
                left = current[i - bpp] if i >= bpp else 0
                up = pixels[previous_start + i] if row > 0 else 0
                current[i] = (current[i] + ((left + up) >> 1)) & 0xFF
        elif filter_type == 4:  # Paeth
            for i in range(row_stride):
                left = current[i - bpp] if i >= bpp else 0
                up = pixels[previous_start + i] if row > 0 else 0
                up_left = (
                    pixels[previous_start + i - bpp]
                    if (row > 0 and i >= bpp)
                    else 0
                )
                estimate = left + up - up_left
                distance_left = abs(estimate - left)
                distance_up = abs(estimate - up)
                distance_up_left = abs(estimate - up_left)
                if (
                    distance_left <= distance_up
                    and distance_left <= distance_up_left
                ):
                    predictor = left
                elif distance_up <= distance_up_left:
                    predictor = up
                else:
                    predictor = up_left
                current[i] = (current[i] + predictor) & 0xFF
        else:
            raise ValueError(
                f"unsupported PNG filter type {filter_type} on row {row}"
            )

        pixels[row * row_stride : (row + 1) * row_stride] = current

    return width, height, bytes(pixels)


def _pdf_escape(text: str) -> str:
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def _wrap_text(text: str, *, max_width_pt: float, font_size: float) -> list[str]:
    max_chars = max(1, int(max_width_pt / (font_size * AVG_CHAR_WIDTH_FRACTION)))
    words = text.split()
    lines: list[str] = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines or [""]


@dataclass(frozen=True, slots=True)
class _PdfObject:
    number: int
    body: bytes


class _PdfWriter:
    """Minimal indirect-object PDF assembler: objects are appended in
    order, each gets the next sequential object number, and `render()`
    serializes the header, every object body, the xref table, and the
    trailer -- all byte offsets computed from what was actually
    written, never assumed."""

    def __init__(self) -> None:
        self._objects: list[_PdfObject] = []

    def add(self, body: bytes) -> int:
        number = len(self._objects) + 1
        self._objects.append(_PdfObject(number=number, body=body))
        return number

    def patch(self, object_number: int, body: bytes) -> None:
        """Replace an already-`add()`ed object's body in place -- used
        for forward references (a Page needs its Pages-tree parent's
        object number before that Pages object's own Kids array can be
        written, since Kids needs every Page's number first). Object
        *number* and *position in the output* never change, only the
        bytes written for that object -- xref offsets are always
        computed from the final `render()` pass, never assumed."""

        self._objects[object_number - 1] = _PdfObject(
            number=object_number, body=body
        )

    def render(self, *, root_object_number: int) -> bytes:
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: dict[int, int] = {}

        for obj in self._objects:
            offsets[obj.number] = len(out)
            out.extend(f"{obj.number} 0 obj\n".encode("ascii"))
            out.extend(obj.body)
            out.extend(b"\nendobj\n")

        xref_offset = len(out)
        count = len(self._objects) + 1
        out.extend(f"xref\n0 {count}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")

        for number in range(1, count):
            out.extend(f"{offsets[number]:010d} 00000 n \n".encode("ascii"))

        out.extend(
            f"trailer\n<< /Size {count} /Root {root_object_number} 0 R >>\n".encode(
                "ascii"
            )
        )
        out.extend(f"startxref\n{xref_offset}\n%%EOF".encode("ascii"))

        return bytes(out)


def build_book_pdf(pages: tuple[ComposedBookPage, ...]) -> bytes:
    writer = _PdfWriter()

    font_number = writer.add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    )

    page_refs: list[int] = []
    pages_placeholder_number = writer.add(b"")  # patched below

    for page in pages:
        width_px, height_px, rgb_bytes = _png_scanlines_to_rgb(
            page.artwork_image_path.read_bytes()
        )
        compressed = zlib.compress(rgb_bytes, level=9)

        image_number = writer.add(
            (
                f"<< /Type /XObject /Subtype /Image /Width {width_px} "
                f"/Height {height_px} /ColorSpace /DeviceRGB "
                f"/BitsPerComponent 8 /Filter /FlateDecode "
                f"/Length {len(compressed)} >>\nstream\n"
            ).encode("ascii")
            + compressed
            + b"\nendstream"
        )

        image_area_width = PAGE_WIDTH_PT - 2 * MARGIN_PT
        image_area_height = (PAGE_HEIGHT_PT - 2 * MARGIN_PT) * 0.55
        image_x = MARGIN_PT
        image_y = PAGE_HEIGHT_PT - MARGIN_PT - image_area_height - TITLE_FONT_SIZE - 12

        text_top = image_y - 24
        text_width = PAGE_WIDTH_PT - 2 * MARGIN_PT

        lines = _wrap_text(
            page.narration_text, max_width_pt=text_width, font_size=BODY_FONT_SIZE
        )

        content_lines = [
            "q",
            f"{image_area_width:.2f} 0 0 {image_area_height:.2f} {image_x:.2f} {image_y:.2f} cm",
            "/Im0 Do",
            "Q",
            "BT",
            f"/F1 {TITLE_FONT_SIZE:.0f} Tf",
            f"{MARGIN_PT:.2f} {PAGE_HEIGHT_PT - MARGIN_PT:.2f} Td",
            f"({_pdf_escape(page.title)}) Tj",
            "ET",
            "BT",
            f"/F1 {BODY_FONT_SIZE:.0f} Tf",
            f"{MARGIN_PT:.2f} {text_top:.2f} Td",
        ]

        for index, line in enumerate(lines):
            if index == 0:
                content_lines.append(f"({_pdf_escape(line)}) Tj")
            else:
                content_lines.append(f"0 {-LINE_HEIGHT_PT:.2f} Td")
                content_lines.append(f"({_pdf_escape(line)}) Tj")

        content_lines.append("ET")

        content_bytes = ("\n".join(content_lines) + "\n").encode("latin-1", "replace")

        content_number = writer.add(
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode("ascii")
            + content_bytes
            + b"\nendstream"
        )

        page_number = writer.add(b"")  # patched below, needs Parent ref first
        page_refs.append(page_number)

        writer.patch(
            page_number,
            (
                f"<< /Type /Page /Parent {pages_placeholder_number} 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH_PT:.0f} {PAGE_HEIGHT_PT:.0f}] "
                f"/Resources << /Font << /F1 {font_number} 0 R >> "
                f"/XObject << /Im0 {image_number} 0 R >> >> "
                f"/Contents {content_number} 0 R >>"
            ).encode("ascii"),
        )

    kids = " ".join(f"{ref} 0 R" for ref in page_refs)
    writer.patch(
        pages_placeholder_number,
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_refs)} >>".encode("ascii"),
    )

    catalog_number = writer.add(
        f"<< /Type /Catalog /Pages {pages_placeholder_number} 0 R >>".encode("ascii")
    )

    return writer.render(root_object_number=catalog_number)
