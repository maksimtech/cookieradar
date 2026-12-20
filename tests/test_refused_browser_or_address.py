"""A 403 to the browser: was the browser refused, or the address?

The report used to answer the same way every time: "a refusal at this status is
the edge declining the request, not a browser check ... no browser setting
changes it". That was measured once, on 2026-09-29: `httpx` with no browser got
the same 403 as headless Chromium, so the address was refused.

Measured again on 2026-12-20, on a public site behind Akamai, from the same
address: headless Chromium got 403 "Access Denied", while a plain request with
no browser, and Chromium with a window, both got the site with 200. There the
browser was refused, `--no-headless` gets through, and the report told the
reader the opposite.

So the scanner now asks once, without a browser, whenever a session got an
error page, and the report says what that request got instead of assuming it.
The request goes through Playwright's own HTTP client (`playwright.request`),
not httpx: the NIS2 document states that only the law sources are fetched with
httpx, and tests/test_nis2_evidence.py holds the package to it. Here it is
sent to a local server; the report tests use a fake scan.
"""

from __future__ import annotations

import http.server
import socket
import threading
from unittest.mock import patch

import pytest
from rich.console import Console
from typer.testing import CliRunner

import cookieradar.cli as cli
import cookieradar.scanner as scanner
from cookieradar.cli import app
from cookieradar.scanner import ScanResult, check_refusal, plain_status

runner = CliRunner()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/159.0.0.0"


def _audit(plain: int | None, status: int = 403):
    async def fake(url, **kwargs):
        r = ScanResult(url=url)
        for session in (r.pre_consent, r.post_accept, r.post_reject):
            session.status = status
        r.plain_status = plain
        return r
    with patch.object(scanner, "scan", fake), patch.object(cli, "console", Console(width=250)):
        return runner.invoke(app, ["audit", "example.com"])


# ─── The report ─────────────────────────────────────────────────────────────

def test_a_plain_request_that_got_the_site_means_the_browser_was_refused():
    res = _audit(plain=200)

    assert "NOT MEASURED" in res.output
    assert "HTTP 200" in res.output
    assert "--no-headless" in res.output
    assert "no browser setting changes it" not in res.output
    assert "not a browser check" not in res.output


def test_a_plain_request_refused_too_means_the_address_was_refused():
    res = _audit(plain=403)

    assert "NOT MEASURED" in res.output
    assert "no browser setting changes it" in res.output
    assert "--no-headless" not in res.output


def test_without_an_answer_to_the_plain_request_the_report_does_not_guess():
    """No answer at all (a timeout, a reset): nothing was measured either way,
    so neither cause is stated as a fact."""
    res = _audit(plain=None)

    assert "NOT MEASURED" in res.output
    assert "not a browser check" not in res.output
    assert "no browser setting changes it" not in res.output
    assert "--no-headless" in res.output


def test_a_redirect_to_an_error_is_still_an_error():
    """A plain request that ends on 404 was refused too: anything from 400 up."""
    res = _audit(plain=404)

    assert "no browser setting changes it" in res.output
    assert "--no-headless" not in res.output


# ─── The plain request ──────────────────────────────────────────────────────

class _Edge(http.server.BaseHTTPRequestHandler):
    """/moved redirects to /site, /site answers 200, /refused answers 403."""

    seen: list[tuple[str, str | None]] = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        type(self).seen.append((self.path, self.headers.get("User-Agent")))
        if self.path == "/moved":
            self.send_response(301)
            self.send_header("Location", "/site")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status, body = (200, b"<html>the site</html>") if self.path == "/site" else (403, b"Access Denied")
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def edge():
    _Edge.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Edge)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture
async def api_request():
    """Playwright's HTTP client: the driver only, no browser binary."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        yield p.request


async def test_the_plain_request_follows_redirects_to_the_last_status(edge, api_request):
    status = await plain_status(api_request, f"{edge}/moved", UA)

    assert status == 200
    assert [path for path, _ in _Edge.seen] == ["/moved", "/site"]
    # The browser's own User-Agent: the comparison is browser against no
    # browser, not one User-Agent against another.
    assert all(ua == UA for _, ua in _Edge.seen)


async def test_the_plain_request_reports_an_error_status_as_it_is(edge, api_request):
    assert await plain_status(api_request, f"{edge}/refused", UA) == 403


async def test_a_plain_request_with_no_answer_is_none(api_request):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # Nothing listens there any more: the connection is refused.

    assert await plain_status(api_request, f"http://127.0.0.1:{port}/", UA) is None


# ─── When the scanner asks ──────────────────────────────────────────────────

async def test_the_plain_request_is_made_when_a_session_got_an_error_page():
    asked = []

    async def fetch(url, user_agent):
        asked.append((url, user_agent))
        return 200

    result = ScanResult(url="https://example.com", user_agent=UA)
    result.post_reject.status = 403

    await check_refusal(result, fetch=fetch)

    assert asked == [("https://example.com", UA)]
    assert result.plain_status == 200


async def test_no_plain_request_when_every_session_got_the_site():
    """An audit of a site that answered sends nothing beyond the browser's own
    visits."""
    asked = []

    async def fetch(url, user_agent):
        asked.append(url)
        return 200

    result = ScanResult(url="https://example.com", user_agent=UA)
    for session in (result.pre_consent, result.post_accept, result.post_reject):
        session.status = 200

    await check_refusal(result, fetch=fetch)

    assert asked == []
    assert result.plain_status is None
