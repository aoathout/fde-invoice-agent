"""Tiny PDF writer and reader for the synthetic sample invoices.

The reader only recovers the text this writer embeds. It is not a general parser.
"""

import re

PDF_ESCAPE_MAP = {"\\": "\\\\", "(": "\\(", ")": "\\)"}
TEXT_PATTERN = re.compile(r"\((?:\\.|[^\\)])*\)")
PAGE_WIDTH = 612
PAGE_HEIGHT = 792
FONT_SIZE = 11
LINE_GAP = 14
START_X = 50
START_Y = 760


def _escape(text: str) -> str:
    return "".join(PDF_ESCAPE_MAP.get(character, character) for character in text)


def _unescape(text: str) -> str:
    return text.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")


def render_pdf(lines: list[str]) -> bytes:
    """Build a one-page PDF whose text operators are exactly `lines`."""

    commands = ["BT", f"/F1 {FONT_SIZE} Tf", f"{START_X} {START_Y} Td"]
    for index, line in enumerate(lines):
        if index:
            commands.append(f"0 -{LINE_GAP} Td")
        commands.append(f"({_escape(line)}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("ascii")
    content = f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
    objects = [
        _object(1, "<< /Type /Catalog /Pages 2 0 R >>"),
        _object(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        _object(
            3,
            "<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        ),
        b"4 0 obj\n" + content + b"\nendobj\n",
        _object(5, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ]
    header = b"%PDF-1.4\n"
    chunks = [header]
    offsets = [0]
    cursor = len(header)
    for item in objects:
        offsets.append(cursor)
        chunks.append(item)
        cursor += len(item)
    xref_lines = ["xref", "0 6", "0000000000 65535 f "]
    xref_lines.extend(f"{offset:010d} 00000 n " for offset in offsets[1:])
    trailer = (f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{cursor}\n%%EOF\n").encode("ascii")
    xref = ("\n".join(xref_lines) + "\n").encode("ascii")
    return b"".join([*chunks, xref, trailer])


def _object(number: int, body: str) -> bytes:
    return f"{number} 0 obj\n{body}\nendobj\n".encode("ascii")


def pdf_plain_text(data: bytes) -> str:
    """Return the parenthesized strings embedded by `render_pdf`, one per line."""

    decoded = data.decode("latin-1")
    lines = [_unescape(match[1:-1]) for match in TEXT_PATTERN.findall(decoded)]
    return "\n".join(lines)


def plain_text(filename: str, data: bytes) -> str:
    if filename.lower().endswith(".pdf"):
        return pdf_plain_text(data)
    return data.decode("utf-8")
