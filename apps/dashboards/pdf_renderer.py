"""PDF renderer wrapping WeasyPrint with a pure-Python valid PDF fallback when GTK is absent."""

import io
import logging

logger = logging.getLogger(__name__)


def _pdf_escape(text: str) -> str:
    ascii_text = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_minimal_pdf(*, title: str, lines: list[str]) -> bytes:
    """Produces a standards-compliant PDF 1.4 binary when native Cairo/Pango DLLs are absent."""
    content_ops = ["BT", "/F1 14 Tf", "50 760 Td", f"({_pdf_escape(title)}) Tj", "/F1 10 Tf"]
    y_offset = -22
    for line in [ln for ln in lines if ln][:45]:
        content_ops.append(f"0 {y_offset} Td ({_pdf_escape(line[:95])}) Tj")
        y_offset = -15
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        (f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n").encode(
            "ascii"
        )
    )
    return buf.getvalue()


def render_html_to_pdf(html_content: str, *, title: str, lines: list[str]) -> bytes:
    """Renders HTML to PDF via WeasyPrint, falling back cleanly if system GTK libs are absent."""
    try:
        from weasyprint import HTML

        return HTML(string=html_content).write_pdf()
    except (ImportError, OSError) as exc:
        logger.info(
            "WeasyPrint native GTK runtime unavailable (%s); using structured PDF fallback.", exc
        )
        return _build_minimal_pdf(title=title, lines=lines)
