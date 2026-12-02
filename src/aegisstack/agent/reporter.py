"""
Report Exporter - Turn agent reports into shareable artefacts.

Supports three output formats:
  • Markdown (.md)   — portable, diff friendly
  • HTML (.html)     — self contained page, no external assets
  • PDF (.pdf)       — generated with a dependency-free minimal PDF writer
"""

import html
import logging
import os
import re
from datetime import datetime

LOG = logging.getLogger("aegis.reporter")

DEFAULT_OUTPUT_DIR = "reports"
SUPPORTED_FORMATS = ("md", "html", "pdf")

PAGE_WIDTH = 612
PAGE_HEIGHT = 792
MARGIN = 40
FONT_SIZE = 9
LINE_HEIGHT = 12
LINES_PER_PAGE = int((PAGE_HEIGHT - 2 * MARGIN) / LINE_HEIGHT)
MAX_CHARS_PER_LINE = 95

#: Permissions for the report directory and the files inside it. Reports
#: contain findings about the host, so they are readable by the owner only.
DIR_MODE = 0o700
FILE_MODE = 0o600


def _log_safe(value: object) -> str:
    """Return a value that cannot forge additional log entries."""
    return str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


class ReportExporter:
    """Export textual reports to Markdown, HTML and PDF."""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.output_dir = os.path.abspath(os.path.expanduser(output_dir or DEFAULT_OUTPUT_DIR))

    def _ensure_output_dir(self) -> None:
        """Create the report directory with restrictive permissions."""
        os.makedirs(self.output_dir, mode=DIR_MODE, exist_ok=True)
        try:
            os.chmod(self.output_dir, DIR_MODE)
        except OSError:
            pass

    def export(
        self,
        content: str,
        title: str = "Security Report",
        report_type: str = "report",
        formats: list[str] | None = None,
        basename: str = "",
    ) -> list[dict]:
        """Write a report in every requested format and return file descriptions."""
        if not content or not content.strip():
            return [{"error": "Report content is empty."}]

        formats = [f.lower().lstrip(".") for f in (formats or ["md"])]
        invalid = [f for f in formats if f not in SUPPORTED_FORMATS]
        if invalid:
            return [{"error": f"Unsupported format(s): {', '.join(invalid)}. Use: {', '.join(SUPPORTED_FORMATS)}"}]

        self._ensure_output_dir()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_title = re.sub(r"[^A-Za-z0-9_.-]+", "-", title.strip()).strip("-").lower() or "report"
        base = basename or f"{safe_title}-{stamp}"
        prefix = os.path.join(self.output_dir, "")

        results = []
        for fmt in formats:
            path = os.path.abspath(os.path.join(self.output_dir, f"{base}.{fmt}"))
            if path.startswith(prefix):
                try:
                    if fmt == "md":
                        self._write(path, self.to_markdown(content, title, report_type))
                    elif fmt == "html":
                        self._write(path, self.to_html(content, title, report_type))
                    else:
                        self._write(path, self.to_pdf(content, title, report_type), binary=True)

                    results.append(
                        {
                            "format": fmt,
                            "path": path,
                            "size": os.path.getsize(path),
                        }
                    )
                except Exception:
                    LOG.exception("exporting the %s report failed", _log_safe(fmt))
                    results.append({"format": fmt, "error": "The report could not be written."})
            else:
                results.append(
                    {
                        "format": fmt,
                        "error": "Refusing to write outside the report directory.",
                    }
                )

        return results

    def export_report(
        self,
        content: str,
        title: str = "Security Report",
        report_type: str = "report",
        formats: list[str] | None = None,
        basename: str = "",
    ) -> str:
        """Export a report and return a human readable summary of the result."""
        results = self.export(
            content,
            title=title,
            report_type=report_type,
            formats=formats,
            basename=basename,
        )
        return self.describe(results)

    def list_reports(self) -> list[dict]:
        """List previously exported report files."""
        if not os.path.isdir(self.output_dir):
            return []

        reports = []
        for name in sorted(os.listdir(self.output_dir)):
            path = os.path.join(self.output_dir, name)
            if not os.path.isfile(path):
                continue
            stat = os.stat(path)
            reports.append(
                {
                    "name": name,
                    "path": path,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                }
            )
        return reports

    def describe(self, results: list[dict]) -> str:
        """Render export results as a human readable summary."""
        if not results:
            return "❌ Nothing was exported."

        lines = ["Export results:"]
        for item in results:
            if "error" in item:
                lines.append(f"  ❌ {item.get('format', 'file')}: {item['error']}")
            else:
                size_kb = item["size"] / 1024
                lines.append(f"  ✅ {item['format'].upper():<4} → {item['path']} ({size_kb:.1f} KB)")
        return "\n".join(lines)

    def to_markdown(self, content: str, title: str = "Security Report", report_type: str = "report") -> str:
        """Render a report as Markdown."""
        body = self._to_markdown_body(content)
        return (
            f"# {title}\n\n"
            f"- **Type:** {report_type}\n"
            f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- **Tool:** AegisStack\n\n"
            f"---\n\n{body}\n"
        )

    def to_html(self, content: str, title: str = "Security Report", report_type: str = "report") -> str:
        """Render a report as a self-contained HTML page."""
        return (
            "<!DOCTYPE html>\n"
            '<html lang="en">\n<head>\n'
            '<meta charset="utf-8">\n'
            f"<title>{html.escape(title)}</title>\n"
            "<style>\n"
            "body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;"
            "margin:0;padding:2rem;background:#0f172a;color:#e2e8f0;line-height:1.5}\n"
            ".wrap{max-width:960px;margin:0 auto}\n"
            "h1{color:#38bdf8;margin-top:0}\n"
            "pre{background:#111827;border:1px solid #1f2937;border-radius:8px;"
            "padding:1rem;overflow-x:auto;white-space:pre-wrap;word-break:break-word}\n"
            ".meta{color:#94a3b8;font-size:.9rem}\n"
            '</style>\n</head>\n<body>\n<div class="wrap">\n'
            f"<h1>{html.escape(title)}</h1>\n"
            f'<p class="meta">{html.escape(report_type)} — generated '
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} by AegisStack</p>\n"
            f"<pre>{html.escape(content)}</pre>\n"
            "</div>\n</body>\n</html>\n"
        )

    def to_pdf(self, content: str, title: str = "Security Report", report_type: str = "report") -> bytes:
        """Render a report as a PDF document using a minimal built-in writer."""
        header = [
            title,
            f"{report_type} — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} — AegisStack",
            "=" * MAX_CHARS_PER_LINE,
            "",
        ]
        lines = header + content.splitlines()
        pages = self._paginate(lines)

        return self._build_pdf(pages, title)

    def _write(self, path: str, data, binary: bool = False):
        """Write data to disk, creating parent directories when needed."""
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, mode=DIR_MODE, exist_ok=True)
        if binary:
            with open(path, "wb") as f:
                f.write(data)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(data)
        try:
            os.chmod(path, FILE_MODE)
        except OSError:
            pass

    def _to_markdown_body(self, content: str) -> str:
        """Wrap plain text report output in a fenced code block."""
        return f"```text\n{content.rstrip()}\n```"

    def _to_html_body(self, content: str) -> str:
        """Return escaped HTML body for the given content."""
        return html.escape(content)

    def _paginate(self, lines: list[str]) -> list[list[str]]:
        """Split report lines into PDF pages."""
        pages = []
        current = []
        for line in lines:
            current.extend(self._wrap_line(line))
            if len(current) >= LINES_PER_PAGE:
                pages.append(current[:LINES_PER_PAGE])
                current = current[LINES_PER_PAGE:]
        if current:
            pages.append(current)
        return pages or [[""]]

    @staticmethod
    def _wrap_line(line: str) -> list[str]:
        """Wrap a single long line so it fits the page width."""
        if len(line) <= MAX_CHARS_PER_LINE:
            return [line]

        wrapped = []
        remaining = line
        while len(remaining) > MAX_CHARS_PER_LINE:
            cut = remaining.rfind(" ", 0, MAX_CHARS_PER_LINE)
            if cut <= 0:
                cut = MAX_CHARS_PER_LINE
            wrapped.append(remaining[:cut])
            remaining = remaining[cut:].lstrip()
        if remaining:
            wrapped.append(remaining)
        return wrapped

    def _build_pdf(self, pages: list[list[str]], title: str) -> bytes:
        """Assemble a minimal single-font PDF document."""
        objects: list[bytes] = []

        page_count = len(pages)
        first_page_obj = 5
        kids = " ".join(f"{first_page_obj + index * 2} 0 R" for index in range(page_count))

        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode("latin-1"))
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        for index, page_lines in enumerate(pages):
            content_obj_num = first_page_obj + index * 2 + 1
            stream = self._content_stream(page_lines)

            objects.append(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                    f"/Contents {content_obj_num} 0 R >>"
                ).encode("latin-1")
            )
            objects.append(
                b"<< /Length " + str(len(stream)).encode("latin-1") + b" >>\nstream\n" + stream + b"\nendstream"
            )

        return self._assemble_pdf(objects, title)

    def _content_stream(self, lines: list[str]) -> bytes:
        """Build the text drawing operators for one page."""
        parts = [b"BT", f"/F1 {FONT_SIZE} Tf".encode("latin-1"), f"{LINE_HEIGHT} TL".encode("latin-1")]
        y = PAGE_HEIGHT - MARGIN

        for index, line in enumerate(lines):
            font = "/F2" if index == 0 else "/F1"
            escaped = self._escape_pdf_text(line)
            # Warn if non-Latin-1 characters were replaced
            if "?" in escaped and "?" not in line:
                LOG.warning("PDF export: non-Latin-1 characters replaced with '?'")
            parts.append(f"{font} {FONT_SIZE} Tf".encode("latin-1"))
            parts.append(f"1 0 0 1 {MARGIN} {y} Tm".encode("latin-1"))
            parts.append(f"({escaped}) Tj".encode("latin-1"))
            y -= LINE_HEIGHT

        parts.append(b"ET")
        return b"\n".join(parts)

    @staticmethod
    def _escape_pdf_text(text: str) -> str:
        """Escape a string for use inside a PDF literal string.

        Note: This minimal PDF writer uses Latin-1 encoding. Non-Latin-1 characters
        are replaced with '?' to avoid corrupting the PDF. For full Unicode support,
        a proper PDF library should be used.
        """
        # Track if we lose characters
        encoded = text.encode("latin-1", "replace")
        sanitized = encoded.decode("latin-1")
        sanitized = sanitized.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        return sanitized

    def _assemble_pdf(self, objects: list[bytes], title: str) -> bytes:
        """Concatenate PDF objects with a cross-reference table and trailer."""
        out = bytearray()
        out += b"%PDF-1.4\n"
        out += b"%\xe2\xe3\xcf\xd3\n"

        offsets = []
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{number} 0 obj\n".encode("latin-1")
            out += body
            out += b"\nendobj\n"

        xref_offset = len(out)
        out += f"xref\n0 {len(objects) + 1}\n".encode("latin-1")
        out += b"0000000000 65535 f \n"
        for offset in offsets:
            out += f"{offset:010d} 00000 n \n".encode("latin-1")

        safe_title = self._escape_pdf_text(title)
        out += (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R "
            f"/Info << /Title ({safe_title}) /Producer (AegisStack) >> >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")

        return bytes(out)
