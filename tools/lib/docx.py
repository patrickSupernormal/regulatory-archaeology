"""Document conversion with cross-platform fallback chain.

Converts Word documents (.docx and legacy .doc) to plain text/markdown
using a tiered fallback strategy:

Fallback chain:
    1. **pandoc** (primary) -- handles both .docx and .doc on all platforms.
       Produces markdown output with ``--wrap=none``.
    2. **python-docx** (.docx fallback) -- pure-Python OOXML parser. Only
       handles modern .docx files, not legacy .doc (OLE compound format).
       Used when pandoc is not installed.
    3. **UnsupportedFormatError** -- raised for legacy .doc files when
       pandoc is unavailable. Includes platform-specific remediation text
       so the user knows what to install.

Note on legacy .doc files: the Federal Register of Legislation has
historical documents in the older OLE compound format (.doc). The
python-docx library cannot parse these -- it only handles Office Open XML
(.docx). On macOS, pandoc handles .doc via built-in converters. On Linux,
pandoc delegates to LibreOffice or antiword. If none of these are available,
this module raises UnsupportedFormatError with actionable guidance.
"""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path

PANDOC_TIMEOUT = 120


class ConversionError(Exception):
    """Raised when document conversion fails."""


class UnsupportedFormatError(ConversionError):
    """Raised when a .doc file cannot be converted on this platform.

    The ``remediation`` attribute contains platform-specific instructions
    for the user.
    """

    def __init__(self, path: Path, remediation: str) -> None:
        self.path = path
        self.remediation = remediation
        super().__init__(
            f"Cannot convert legacy .doc file: {path.name}. {remediation}"
        )


def is_real_docx(path: Path) -> bool:
    """Check whether a file is a real OOXML .docx (ZIP-based) vs legacy .doc.

    Modern .docx files are ZIP archives and start with the PK magic bytes.
    Legacy .doc files are OLE compound documents with a different signature.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(4)
        return head.startswith(b"PK\x03\x04")
    except Exception:  # noqa: BLE001
        return False


def _has_pandoc() -> bool:
    """Check whether pandoc is available on PATH."""
    return shutil.which("pandoc") is not None


def _convert_with_pandoc(source: Path) -> str:
    """Convert a document to markdown using pandoc.

    Works with both .docx and .doc files (pandoc handles both).

    Raises:
        ConversionError: If pandoc exits non-zero or times out.
    """
    try:
        result = subprocess.run(
            ["pandoc", str(source), "-t", "markdown", "--wrap=none"],
            capture_output=True,
            text=True,
            timeout=PANDOC_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(f"pandoc timed out on {source.name}") from exc
    except FileNotFoundError as exc:
        raise ConversionError("pandoc not found on PATH") from exc

    if result.returncode != 0:
        raise ConversionError(
            f"pandoc failed on {source.name}: {result.stderr[:300]}"
        )
    return result.stdout


def _convert_docx_with_python_docx(source: Path) -> str:
    """Convert a .docx file to plain text using python-docx.

    Only handles modern OOXML .docx files. Extracts paragraph text
    separated by double newlines. Does not preserve formatting.

    Raises:
        ConversionError: If python-docx cannot parse the file.
    """
    try:
        import docx  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ConversionError(
            "python-docx is not installed. "
            "Install it with: pip install python-docx"
        ) from exc

    try:
        doc = docx.Document(str(source))
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            f"python-docx failed to parse {source.name}: {exc}"
        ) from exc

    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def _get_doc_remediation() -> str:
    """Return platform-specific remediation text for legacy .doc files."""
    system = platform.system()
    if system == "Darwin":
        return (
            "Install pandoc to convert legacy .doc files: "
            "brew install pandoc"
        )
    if system == "Linux":
        return (
            "Install pandoc and antiword to convert legacy .doc files: "
            "sudo apt-get install pandoc antiword  (Debian/Ubuntu) or "
            "sudo dnf install pandoc antiword  (Fedora/RHEL)"
        )
    # Windows or other
    return (
        "Install pandoc to convert legacy .doc files: "
        "https://pandoc.org/installing.html"
    )


def convert_one(source: Path) -> str:
    """Convert a single document file to text.

    Tries pandoc first (handles both .docx and .doc), then falls back
    to python-docx for .docx files. Raises UnsupportedFormatError for
    .doc files when pandoc is not available.

    Args:
        source: Path to the .docx or .doc file.

    Returns:
        Converted text content.

    Raises:
        UnsupportedFormatError: For .doc files when pandoc is unavailable.
        ConversionError: For other conversion failures.
    """
    docx_file = is_real_docx(source)

    # Try pandoc first -- it handles both formats
    if _has_pandoc():
        return _convert_with_pandoc(source)

    # No pandoc available
    if docx_file:
        # Fall back to python-docx for modern .docx
        return _convert_docx_with_python_docx(source)

    # Legacy .doc with no pandoc -- cannot convert
    raise UnsupportedFormatError(source, _get_doc_remediation())


def convert_documents(
    sources: list[Path],
    dest: Path,
    *,
    separator: str = "\n\n---\n\n",
    skip_existing: bool = True,
) -> tuple[bool, str | None]:
    """Convert one or more Word files to a single concatenated text file.

    Handles both modern .docx (via pandoc or python-docx) and legacy .doc
    (via pandoc only). Writes atomically via a temporary file.

    Args:
        sources: List of document file paths to convert.
        dest: Output text file path.
        separator: String inserted between documents when concatenating.
        skip_existing: If True, skip conversion when dest already exists
            and has non-zero size.

    Returns:
        Tuple of (success, error_message). error_message is None on success.
    """
    if skip_existing and dest.exists() and dest.stat().st_size > 0:
        return True, None

    dest.parent.mkdir(parents=True, exist_ok=True)
    parts: list[str] = []

    for src in sources:
        try:
            text = convert_one(src)
        except (ConversionError, UnsupportedFormatError) as exc:
            return False, str(exc)
        parts.append(text)

    tmp = dest.with_suffix(".tmp")
    tmp.write_text(separator.join(parts), encoding="utf-8")
    tmp.replace(dest)
    return True, None
