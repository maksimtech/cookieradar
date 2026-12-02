"""
A refusal whose reload was answered with an error page measured an error page (#134).

Session 3 clicks "Reject", then reloads the page and records what the reloaded
page contacts. A reload that fails outright is `reload_failed`, and UNVERIFIED.
A reload *answered* with 403 or 503 was not recorded at all: the session kept
the 200 of the first load, the error page loaded no tracker, and the verdict
was OK, "No trackers loaded after rejection", about a page that was never
served.

persist.html loads doubleclick.net on every load. The second load of the page
is answered by `context.route` with an error, against the conftest site, so
nothing leaves the machine.
"""
from __future__ import annotations

import re

import pytest

from cookieradar.scanner import ScanResult, SessionResult, Verdict, _run_session, not_served, verdict

TRACKERS = re.compile(r"^https?://[^/]*(doubleclick\.net|facebook\.com)/")


ERROR_PAGE = "<html><head><title>Error</title></head><body>Error</body></html>"
# An error page whose script keeps the network busy, so the reload never
# reaches `networkidle` and times out after the document has answered.
BUSY_ERROR_PAGE = ("<html><head><title>Error</title></head><body>Error"
                   "<script>setInterval(() => fetch('/busy?' + Math.random()), 100)</script>"
                   "</body></html>")


async def _post_reject_with_reload_answered(browser, url, status, body=ERROR_PAGE):
    """Session 3 against `url`, whose second load (the reload) is answered `status`."""
    ctx = await browser.new_context()
    await ctx.route(TRACKERS, lambda route: route.fulfill(status=200, body="ok"))
    await ctx.route("**/busy*", lambda route: route.fulfill(status=200, body="ok"))
    loads = []

    async def first_load_only(route):
        loads.append(route.request.url)
        if len(loads) == 1:
            await route.continue_()
        else:
            await route.fulfill(status=status, content_type="text/html", body=body)

    await ctx.route(url, first_load_only)
    session = await _run_session(ctx, url, "post-reject", accept=False, timeout_ms=5000)
    await ctx.close()
    return session, loads


def _with_post_reject(session: SessionResult) -> ScanResult:
    return ScanResult(
        "https://example.com",
        pre_consent=SessionResult("pre-consent", status=200, title="Example", banner_found=True),
        post_accept=SessionResult("post-accept", status=200, consent_clicked=True, banner_found=True),
        post_reject=session,
    )


@pytest.mark.integration
@pytest.mark.parametrize("status", [403, 503])
async def test_the_session_records_the_status_of_the_reload(browser, site_url, status):
    session, loads = await _post_reject_with_reload_answered(browser, f"{site_url}/persist.html", status)

    assert len(loads) == 2, loads                      # the reload was attempted
    assert session.consent_clicked is True
    assert session.reload_failed is False              # it was answered
    assert session.status == status                    # the reloaded document's


@pytest.mark.integration
@pytest.mark.parametrize("status", [403, 503])
async def test_a_reload_answered_with_an_error_is_not_an_ok_verdict(browser, site_url, status):
    session, _ = await _post_reject_with_reload_answered(browser, f"{site_url}/persist.html", status)
    result = _with_post_reject(session)

    assert not_served(result) == ("post-reject", status)
    assert verdict(result) is Verdict.ERROR


@pytest.mark.integration
async def test_a_reload_that_answered_and_never_went_idle_has_the_status_it_answered(browser, site_url):
    """The timeout is recorded, but the document did answer: the session is
    measured, and the status is the reload's, not the first load's 200."""
    session, loads = await _post_reject_with_reload_answered(
        browser, f"{site_url}/persist.html", 503, body=BUSY_ERROR_PAGE)

    assert len(loads) == 2, loads
    assert "Timeout" in (session.error or ""), session.error
    assert session.reload_failed is False
    assert session.status == 503
    assert verdict(_with_post_reject(session)) is Verdict.ERROR


@pytest.mark.integration
async def test_a_reload_that_worked_keeps_its_status(browser, site_url):
    ctx = await browser.new_context()
    await ctx.route(TRACKERS, lambda route: route.fulfill(status=200, body="ok"))
    session = await _run_session(ctx, f"{site_url}/persist.html", "post-reject", accept=False, timeout_ms=5000)
    await ctx.close()

    assert session.status == 200
    assert verdict(_with_post_reject(session)) is Verdict.VIOLATION
