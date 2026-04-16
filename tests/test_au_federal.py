"""Tests for tools.sources.au_federal -- AU Federal Register adapter."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest
import yaml

from tools.sources.au_federal import AUFederalRegisterSource
from tools.sources.base import ActMetadata

# -- Fixtures ---------------------------------------------------------------


@pytest.fixture()
def config_dir(tmp_path: Path) -> Path:
    """Create a minimal AU Federal config YAML in a temp directory."""
    config = {
        "api_base": "https://api.example.com/v1",
        "crawl_delay": 0,
        "query_filter": "collection eq 'Act' and isInForce eq true and isPrincipal eq true",
        "url_template": (
            "https://www.example.com/{act_id}/{effective}/{effective}"
            "/text/{segment}/{format}"
        ),
        "page_size": 100,
        "exclude_ids": ["C2004A04826"],
        "principal_allowlist": ["C2004A03712"],
        "noise_patterns": ["Amendment (", "Amendment Act"],
        "title_keyword_tiers": {
            1: ["Privacy"],
            2: ["Competition and Consumer"],
        },
        "keyword_tiers_ref": "ai_governance.yaml",
    }
    config_path = tmp_path / "au_federal.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return config_path


@pytest.fixture()
def source(config_dir: Path) -> AUFederalRegisterSource:
    """Create an AUFederalRegisterSource with test config."""
    return AUFederalRegisterSource(config_path=config_dir)


def _fake_odata_response(value: list[dict]) -> dict:
    """Wrap a list of records in an OData response envelope."""
    return {"value": value}


# -- Test URL template assembly ---------------------------------------------


class TestUrlTemplateAssembly:
    """Verify that download URLs are built correctly from the template."""

    def test_single_volume_url(self, source: AUFederalRegisterSource):
        """Single-volume act gets /text/original/word URL."""
        docs = [{"volumeNumber": 0, "pageCount": 100, "sizeInBytes": 50000}]
        urls = source._build_urls("C2004A03712", "2024-01-15T00:00:00", docs)

        assert len(urls) == 1
        assert urls[0] == (
            "https://www.example.com/C2004A03712/2024-01-15/2024-01-15"
            "/text/original/word"
        )

    def test_multi_volume_urls(self, source: AUFederalRegisterSource):
        """Multi-volume act gets /text/original/word/{N} URLs."""
        docs = [
            {"volumeNumber": 1, "pageCount": 500, "sizeInBytes": 200000},
            {"volumeNumber": 2, "pageCount": 600, "sizeInBytes": 250000},
            {"volumeNumber": 3, "pageCount": 400, "sizeInBytes": 180000},
        ]
        urls = source._build_urls("C2001A00386", "2024-03-01T00:00:00", docs)

        assert len(urls) == 3
        assert urls[0] == (
            "https://www.example.com/C2001A00386/2024-03-01/2024-03-01"
            "/text/original/word/1"
        )
        assert urls[1] == (
            "https://www.example.com/C2001A00386/2024-03-01/2024-03-01"
            "/text/original/word/2"
        )
        assert urls[2] == (
            "https://www.example.com/C2001A00386/2024-03-01/2024-03-01"
            "/text/original/word/3"
        )

    def test_date_truncation(self, source: AUFederalRegisterSource):
        """ISO timestamp is truncated to YYYY-MM-DD for the URL."""
        docs = [{"volumeNumber": 0}]
        urls = source._build_urls(
            "C2004A03712", "2024-06-15T14:30:00+10:00", docs
        )

        assert "2024-06-15" in urls[0]
        assert "T14:30" not in urls[0]


# -- Test list_acts with mocked OData responses ------------------------------


class TestListActs:
    """Test list_acts() with mocked API responses."""

    @mock.patch("tools.sources.au_federal.odata_get")
    def test_basic_enumeration(self, mock_odata, source):
        """list_acts yields ActMetadata for each act from the API."""
        # First call: Titles pagination
        mock_odata.side_effect = [
            # Titles page (only 1 act, so no second page)
            _fake_odata_response([
                {"id": "C2004A03712", "name": "Privacy Act 1988", "year": 1988},
            ]),
            # Documents enrichment for C2004A03712
            _fake_odata_response([
                {
                    "start": "2024-01-15T00:00:00",
                    "format": "Word",
                    "pageCount": 250,
                    "sizeInBytes": 120000,
                    "volumeNumber": 0,
                    "compilationNumber": "C42",
                },
            ]),
        ]

        acts = list(source.list_acts())

        assert len(acts) == 1
        act = acts[0]
        assert act.id == "C2004A03712"
        assert act.title == "Privacy Act 1988"
        assert act.status == "in_force"
        assert act.volumes == 1
        assert len(act.urls) == 1
        assert "C2004A03712" in act.urls[0]
        assert act.metadata["year"] == 1988
        assert act.metadata["page_count"] == 250
        assert act.metadata["compilation_number"] == "C42"

    @mock.patch("tools.sources.au_federal.odata_get")
    def test_excludes_filtered(self, mock_odata, source):
        """Acts in exclude_ids are skipped."""
        mock_odata.return_value = _fake_odata_response([
            {"id": "C2004A04826", "name": "Excluded Act", "year": 1994},
            {"id": "C2004A03712", "name": "Privacy Act 1988", "year": 1988},
        ])
        # Override side_effect for the enrichment call
        mock_odata.side_effect = [
            _fake_odata_response([
                {"id": "C2004A04826", "name": "Excluded Act", "year": 1994},
                {"id": "C2004A03712", "name": "Privacy Act 1988", "year": 1988},
            ]),
            # Only Privacy Act gets enriched (excluded one is skipped)
            _fake_odata_response([
                {
                    "start": "2024-01-15T00:00:00",
                    "format": "Word",
                    "pageCount": 250,
                    "sizeInBytes": 120000,
                    "volumeNumber": 0,
                    "compilationNumber": "C42",
                },
            ]),
        ]

        acts = list(source.list_acts())
        act_ids = [a.id for a in acts]

        assert "C2004A04826" not in act_ids
        assert "C2004A03712" in act_ids

    @mock.patch("tools.sources.au_federal.odata_get")
    def test_noise_filtered_but_allowlist_kept(self, mock_odata, source):
        """Amendment acts are dropped; allowlisted acts survive noise filter."""
        mock_odata.side_effect = [
            _fake_odata_response([
                {"id": "C2004A03712", "name": "Privacy Act 1988", "year": 1988},
                {"id": "C2020AAAAA", "name": "Privacy Amendment (Something) 2020", "year": 2020},
            ]),
            # Privacy Act enrichment
            _fake_odata_response([
                {
                    "start": "2024-01-15T00:00:00",
                    "format": "Word",
                    "pageCount": 250,
                    "sizeInBytes": 120000,
                    "volumeNumber": 0,
                    "compilationNumber": "C42",
                },
            ]),
        ]

        acts = list(source.list_acts())
        act_ids = [a.id for a in acts]

        # Privacy Act is allowlisted, so it passes despite "Privacy" being in title
        assert "C2004A03712" in act_ids
        # Amendment act gets caught by noise filter "Amendment ("
        assert "C2020AAAAA" not in act_ids


# -- Test noise pattern matching --------------------------------------------


class TestNoiseFiltering:
    """Test the _is_noise() helper."""

    def test_amendment_is_noise(self, source):
        assert source._is_noise("Something Amendment (Blah) 2020", "C9999X")

    def test_amendment_act_is_noise(self, source):
        assert source._is_noise("Something Amendment Act 2020", "C9999X")

    def test_plain_title_not_noise(self, source):
        assert not source._is_noise("Privacy Act 1988", "C9999X")

    def test_allowlisted_not_noise(self, source):
        """Allowlisted acts bypass noise check."""
        assert not source._is_noise(
            "Privacy Amendment (Something) 1988", "C2004A03712"
        )


# -- Test multi-volume enrichment -------------------------------------------


class TestMultiVolumeEnrichment:
    """Test that multi-volume acts produce correct metadata."""

    @mock.patch("tools.sources.au_federal.odata_get")
    def test_seven_volume_act(self, mock_odata, source):
        """Corporations Act-style act with 7 volumes."""
        docs = [
            {
                "start": "2024-03-01T00:00:00",
                "format": "Word",
                "pageCount": 500 + i * 100,
                "sizeInBytes": 200000 + i * 50000,
                "volumeNumber": i,
                "compilationNumber": "C55",
            }
            for i in range(1, 8)
        ]
        mock_odata.return_value = _fake_odata_response(docs)

        act = source._enrich("C2001A00386", "Corporations Act 2001", 2001)

        assert act.volumes == 7
        assert len(act.urls) == 7
        # All URLs should use /text/original/word/{N} pattern
        for i, url in enumerate(act.urls, 1):
            assert f"/word/{i}" in url
        # Pages and bytes summed across volumes
        assert act.metadata["page_count"] == sum(500 + i * 100 for i in range(1, 8))


# -- Test url_for_document ---------------------------------------------------


class TestUrlForDocument:
    """Test url_for_document() method."""

    def test_returns_first_url_from_cache(self, source):
        """url_for_document returns the first URL from cached metadata."""
        source._act_cache["C2004A03712"] = ActMetadata(
            id="C2004A03712",
            title="Privacy Act 1988",
            urls=["https://example.com/first", "https://example.com/second"],
            volumes=2,
        )

        url = source.url_for_document("C2004A03712")
        assert url == "https://example.com/first"

    def test_raises_on_no_urls(self, source):
        """url_for_document raises when act has no URLs."""
        source._act_cache["C9999X"] = ActMetadata(
            id="C9999X",
            title="Empty Act",
            urls=[],
        )

        with pytest.raises(FileNotFoundError, match="No download URLs"):
            source.url_for_document("C9999X")


# -- Test config loading ----------------------------------------------------


class TestConfigLoading:
    """Test config file loading and validation."""

    def test_missing_config_raises(self, tmp_path: Path):
        """Missing config file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError, match="AU Federal config"):
            AUFederalRegisterSource(config_path=tmp_path / "nonexistent.yaml")

    def test_invalid_config_raises(self, tmp_path: Path):
        """Non-dict YAML raises ValueError."""
        bad = tmp_path / "bad.yaml"
        bad.write_text("just a string", encoding="utf-8")

        with pytest.raises(ValueError, match="Expected a YAML dict"):
            AUFederalRegisterSource(config_path=bad)
