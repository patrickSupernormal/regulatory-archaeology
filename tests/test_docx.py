"""Tests for tools.lib.docx -- document conversion fallback chain."""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest import mock

import pytest

from tools.lib.docx import (
    ConversionError,
    UnsupportedFormatError,
    convert_documents,
    convert_one,
    is_real_docx,
)


@pytest.fixture()
def tmp_dir(tmp_path: Path) -> Path:
    """Provide a clean temporary directory."""
    return tmp_path


def _make_fake_docx(path: Path) -> None:
    """Create a minimal valid .docx file (ZIP with PK header)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        # Minimal OOXML structure
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            "<w:p><w:r><w:t>Test paragraph one</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Test paragraph two</w:t></w:r></w:p>"
            "</w:body>"
            "</w:document>",
        )


def _make_fake_doc(path: Path) -> None:
    """Create a file that looks like a legacy .doc (OLE compound)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # OLE compound document magic bytes
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)


class TestIsRealDocx:
    """Test DOCX vs DOC detection."""

    def test_real_docx(self, tmp_dir: Path):
        path = tmp_dir / "test.docx"
        _make_fake_docx(path)
        assert is_real_docx(path) is True

    def test_legacy_doc(self, tmp_dir: Path):
        path = tmp_dir / "test.doc"
        _make_fake_doc(path)
        assert is_real_docx(path) is False

    def test_nonexistent_file(self, tmp_dir: Path):
        path = tmp_dir / "missing.docx"
        assert is_real_docx(path) is False


class TestConvertOne:
    """Test single-file conversion."""

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    def test_docx_fallback_to_python_docx(self, mock_pandoc, tmp_dir: Path):
        """When pandoc is absent, python-docx handles .docx files."""
        path = tmp_dir / "test.docx"
        _make_fake_docx(path)

        result = convert_one(path)

        assert "Test paragraph one" in result
        assert "Test paragraph two" in result

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    def test_doc_without_pandoc_raises_unsupported(self, mock_pandoc, tmp_dir: Path):
        """Legacy .doc without pandoc raises UnsupportedFormatError."""
        path = tmp_dir / "legacy.doc"
        _make_fake_doc(path)

        with pytest.raises(UnsupportedFormatError) as exc_info:
            convert_one(path)

        # Check that remediation text is present
        assert exc_info.value.remediation
        assert "pandoc" in exc_info.value.remediation.lower()

    @mock.patch("tools.lib.docx._has_pandoc", return_value=True)
    @mock.patch("tools.lib.docx.subprocess.run")
    def test_pandoc_success(self, mock_run, mock_pandoc, tmp_dir: Path):
        """When pandoc is available, it is used first."""
        path = tmp_dir / "test.docx"
        _make_fake_docx(path)

        mock_run.return_value = mock.Mock(
            returncode=0,
            stdout="# Converted content\n\nSome text.",
            stderr="",
        )

        result = convert_one(path)
        assert result == "# Converted content\n\nSome text."
        mock_run.assert_called_once()

    @mock.patch("tools.lib.docx._has_pandoc", return_value=True)
    @mock.patch("tools.lib.docx.subprocess.run")
    def test_pandoc_failure_raises(self, mock_run, mock_pandoc, tmp_dir: Path):
        path = tmp_dir / "test.docx"
        _make_fake_docx(path)

        mock_run.return_value = mock.Mock(
            returncode=1,
            stdout="",
            stderr="pandoc: some error",
        )

        with pytest.raises(ConversionError, match="pandoc failed"):
            convert_one(path)


class TestConvertDocuments:
    """Test multi-document conversion."""

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    def test_concatenates_multiple_files(self, mock_pandoc, tmp_dir: Path):
        path1 = tmp_dir / "vol1.docx"
        path2 = tmp_dir / "vol2.docx"
        _make_fake_docx(path1)
        _make_fake_docx(path2)

        dest = tmp_dir / "output.md"
        ok, err = convert_documents([path1, path2], dest)

        assert ok is True
        assert err is None
        content = dest.read_text(encoding="utf-8")
        assert "---" in content  # separator between volumes

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    def test_skip_existing(self, mock_pandoc, tmp_dir: Path):
        dest = tmp_dir / "already.md"
        dest.write_text("existing content", encoding="utf-8")

        ok, err = convert_documents([], dest, skip_existing=True)
        assert ok is True
        assert dest.read_text() == "existing content"


class TestUnsupportedFormatRemediation:
    """Test that remediation text is platform-appropriate."""

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    @mock.patch("tools.lib.docx.platform.system", return_value="Linux")
    def test_linux_remediation(self, mock_sys, mock_pandoc, tmp_dir: Path):
        path = tmp_dir / "old.doc"
        _make_fake_doc(path)

        with pytest.raises(UnsupportedFormatError) as exc_info:
            convert_one(path)

        assert "antiword" in exc_info.value.remediation

    @mock.patch("tools.lib.docx._has_pandoc", return_value=False)
    @mock.patch("tools.lib.docx.platform.system", return_value="Darwin")
    def test_macos_remediation(self, mock_sys, mock_pandoc, tmp_dir: Path):
        path = tmp_dir / "old.doc"
        _make_fake_doc(path)

        with pytest.raises(UnsupportedFormatError) as exc_info:
            convert_one(path)

        assert "brew" in exc_info.value.remediation
