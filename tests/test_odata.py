"""Tests for tools.lib.odata -- mock OData response handling."""

from __future__ import annotations

import json
import urllib.error
from io import BytesIO
from unittest import mock

import pytest

from tools.lib.odata import ODataError, odata_get


class FakeResponse:
    """Minimal mock for urllib response context manager."""

    def __init__(self, data: dict, status: int = 200) -> None:
        self._data = json.dumps(data).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def _make_http_error(code: int, url: str = "http://test") -> urllib.error.HTTPError:
    """Create an HTTPError with the given status code."""
    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg=f"HTTP {code}",
        hdrs=None,  # type: ignore[arg-type]
        fp=BytesIO(b""),
    )


class TestOdataGetSuccess:
    """Test successful OData requests."""

    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_basic_get(self, mock_urlopen, mock_sleep):
        payload = {"value": [{"id": "C2004A03712", "name": "Privacy Act 1988"}]}
        mock_urlopen.return_value = FakeResponse(payload)

        result = odata_get(
            "https://api.example.com/v1",
            "Titles",
            crawl_delay=0,
        )

        assert result == payload
        assert mock_urlopen.call_count == 1

    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_with_params(self, mock_urlopen, mock_sleep):
        payload = {"value": []}
        mock_urlopen.return_value = FakeResponse(payload)

        result = odata_get(
            "https://api.example.com/v1",
            "Titles",
            params={"$filter": "collection eq 'Act'", "$top": "10"},
            crawl_delay=0,
        )

        assert result == payload
        # Check that the URL was constructed with query params
        # Note: $ is URL-encoded as %24 by urllib.parse.quote
        call_args = mock_urlopen.call_args
        req = call_args[0][0]
        assert "filter=" in req.full_url
        assert "top=" in req.full_url

    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_crawl_delay_applied(self, mock_urlopen, mock_sleep):
        mock_urlopen.return_value = FakeResponse({"value": []})

        odata_get(
            "https://api.example.com/v1",
            "Titles",
            crawl_delay=1.5,
        )

        mock_sleep.assert_called_once_with(1.5)


class TestOdataGetRetry:
    """Test retry behavior on 5xx errors."""

    @mock.patch("tools.lib.odata.random.uniform", return_value=0)
    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_retries_on_500(self, mock_urlopen, mock_sleep, mock_random):
        payload = {"value": []}
        mock_urlopen.side_effect = [
            _make_http_error(500),
            _make_http_error(503),
            FakeResponse(payload),
        ]

        result = odata_get(
            "https://api.example.com/v1",
            "Titles",
            crawl_delay=0,
            max_retries=3,
        )

        assert result == payload
        assert mock_urlopen.call_count == 3

    @mock.patch("tools.lib.odata.random.uniform", return_value=0)
    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_raises_after_max_retries(self, mock_urlopen, mock_sleep, mock_random):
        mock_urlopen.side_effect = _make_http_error(500)

        with pytest.raises(ODataError, match="HTTP 500"):
            odata_get(
                "https://api.example.com/v1",
                "Titles",
                crawl_delay=0,
                max_retries=2,
            )

        # 1 initial + 2 retries = 3 total
        assert mock_urlopen.call_count == 3


class TestOdataGetNonRetryable:
    """Test non-retryable error handling."""

    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_404_not_retried(self, mock_urlopen, mock_sleep):
        mock_urlopen.side_effect = _make_http_error(404)

        with pytest.raises(ODataError, match="HTTP 404"):
            odata_get(
                "https://api.example.com/v1",
                "Titles",
                crawl_delay=0,
            )

        assert mock_urlopen.call_count == 1

    @mock.patch("tools.lib.odata.time.sleep")
    @mock.patch("tools.lib.odata.urllib.request.urlopen")
    def test_400_not_retried(self, mock_urlopen, mock_sleep):
        mock_urlopen.side_effect = _make_http_error(400)

        with pytest.raises(ODataError, match="HTTP 400"):
            odata_get(
                "https://api.example.com/v1",
                "Titles",
                crawl_delay=0,
            )

        assert mock_urlopen.call_count == 1
