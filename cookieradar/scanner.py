"""
CookieRadar — Playwright scanner.
Three clean sessions: pre-consent, post-accept, post-reject+reload.
"""
import re
import time
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum
from functools import partial
from urllib.parse import parse_qs, urlparse

from playwright.async_api import APIRequest, BrowserContext, Cookie, Page, async_playwright
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from cookieradar.trackerdb import Tracker, TrackerDB

DEFAULT_TIMEOUT_MS = 30000


@dataclass
class TrackerRequest:
    url: str
    domain: str
    resource_type: str
    timestamp: float  # epoch seconds when the request was captured


@dataclass
class ExternalRequest:
    """A request to a host outside the site, recognised or not.

    `TrackerRequest` above still holds only the recognised ones, and everything
    consuming it stays as it was. This list is the denominator that was missing:
    without it, "9 trackers" does not say out of how many hosts those nine were
    chosen, and an unknown host disappears like one never contacted.
    """
    url: str
    host: str
    resource_type: str
    timestamp: float
    # The domain from the built-in list that matched, if one did.
    domain: str | None = None
    # The enrichment from a trackerdb, when the operator supplied one. None
    # means "not loaded" or "not present in that database": two different things
    # the summary keeps apart by looking at `domain`.
    tracker: Tracker | None = None


@dataclass
class ExternalSummary:
    hosts: int
    identified: int
    unknown: list[str]
    organizations: dict[str, int]
    categories: dict[str, int]


def is_same_site(page_host: str, request_host: str) -> bool:
    """Does `request_host` belong to the same site as `page_host`?

    Equality counts, and so does the subdomain relation in both directions, so
    that `example.it`, `www.example.it` and `static.cdn.example.it` are one site.
    No public suffix list is needed, which would be a dependency and a data file
    more to cover a case — `x.co.uk` against `y.co.uk` — that this rule already
    treats as external, correctly.

    An empty host — `data:` and `blob:` requests have none — is neither the
    site's nor a third party's, and is counted nowhere.

    A leading `www.` is stripped from the page's host before the comparison.
    Without that, a scan of `www.tim.it` declared `api.tim.it` a stranger:
    neither is a subdomain of the other, both are subdomains of `tim.it`.
    Measured on tim.it on 2026-09-27, where `api.tim.it` appeared among the
    unknown hosts next to the real trackers.

    The case of two sibling subdomains when the page is not on `www.` stays out:
    scanning `shop.example.com`, `blog.example.com` comes out external. Removing
    that would require knowing where the registrable domain ends, that is a
    public suffix list — a dependency and a data file — and getting that boundary
    wrong would produce the opposite and worse error: `x.co.uk` and `y.co.uk`
    declared the same site.
    """
    a = (page_host or "").strip().rstrip(".").lower()
    b = (request_host or "").strip().rstrip(".").lower()
    if not a or not b:
        return False
    if a.startswith("www.") and a.count(".") >= 2:
        a = a[4:]
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def _ascii_host(host: str) -> str:
    """`host` spelled the way Chromium writes it in requests: IDNA, not Unicode.

    The address typed is `müller.de` and every request the page makes goes to
    `xn--mller-kva.de`; compared as written, the site's own resources all came
    out as unknown external hosts. A host the codec refuses — a label over 63
    characters, say — is returned as it was: no worse than before.
    """
    host = (host or "").rstrip(".")
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


def summarise_external(session: "SessionResult") -> ExternalSummary:
    """The summary per host, not per request.

    Twenty requests to the same host are one host: the report speaks of who was
    contacted, not of how many times.
    """
    by_host: dict[str, ExternalRequest] = {}
    for request in session.external:
        by_host.setdefault(request.host, request)

    unknown: list[str] = []
    organizations: dict[str, int] = {}
    categories: dict[str, int] = {}
    identified = 0
    for host, request in by_host.items():
        if request.tracker is None and request.domain is None:
            unknown.append(host)
            continue
        identified += 1
        tracker = request.tracker
        if tracker is None:
            continue
        categories[tracker.category] = categories.get(tracker.category, 0) + 1
        # 437 real patterns carry no organization. Counting them as identified
        # and saying nothing about the company is right; dropping them is not.
        if tracker.organization is not None:
            name = tracker.organization.name
            organizations[name] = organizations.get(name, 0) + 1

    return ExternalSummary(
        hosts=len(by_host),
        identified=identified,
        unknown=sorted(unknown),
        organizations=organizations,
        categories=categories,
    )


@dataclass
class SessionResult:
    session: str  # pre-consent, post-accept, post-reject
    trackers: list[TrackerRequest] = field(default_factory=list)
    # playwright's context.cookies() returns list[Cookie], a TypedDict; the
    # annotation said list[dict], which is not the same type.
    cookies: list[Cookie] = field(default_factory=list)
    # Every external host contacted, recognised or not. `trackers` above stays
    # the recognised subset, so nothing that reads it has to change.
    external: list[ExternalRequest] = field(default_factory=list)
    banner_found: bool = False
    # The status of the main document. None when the navigation produced no
    # response at all — a timeout, which the session already reports as an
    # error — and not to be read as a failure in its own right.
    status: int | None = None
    error: str | None = None
    consent_clicked: bool = False  # accept/reject button found and clicked
    # How many other things there were to click on the banner beside the accept
    # button, counted just before it was clicked; None when not counted. "No
    # refusal" is cited only on 0: a banner with other controls, none of which
    # this tool recognises, has not been shown to lack a refusal.
    other_controls: int | None = None
    # The label of a refusal offered only together with a subscription ("Rifiuta
    # e abbonati"), seen and deliberately not clicked; empty when there was none.
    pay_to_refuse: str = ""
    # The document's own identity, kept so that `bot_challenge` can tell a
    # challenge page from the site. A challenge answering 200 is invisible to
    # everything that only reads counts: it has no trackers and no banner, which
    # is exactly what a compliant site looks like.
    title: str = ""
    text: str = ""
    # The host the main document came from, after any redirect: the site, for
    # telling its own cookies from a tracker's. Empty when not recorded.
    host: str = ""
    # The refusal was clicked and the reload after it failed with anything but
    # a timeout: the session measured the seconds after the click and not the
    # page the refusal was meant to change (`verdict`).
    reload_failed: bool = False


@dataclass
class ScanResult:
    url: str
    pre_consent: SessionResult = field(default_factory=lambda: SessionResult("pre-consent"))
    post_accept: SessionResult = field(default_factory=lambda: SessionResult("post-accept"))
    post_reject: SessionResult = field(default_factory=lambda: SessionResult("post-reject"))
    # When the audit was made, in UTC. The README calls the report "evidence of
    # what the site did on a given day", and until 2026-10-09 the file saved
    # said no day at all: the only dates in it were the "Version of:" lines
    # under the legal citations, which appear only when something is cited.
    scanned_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    # The User-Agent every session announced: which browser the site believed
    # it was talking to is part of the evidence. Empty when not recorded.
    user_agent: str = ""
    # The status a plain request got for the same URL from the same address,
    # with no browser and the browser's User-Agent (`check_refusal`). Asked only
    # when a session got an error page; None when not asked or not answered.
    plain_status: int | None = None


@dataclass
class Violations:
    persistent: set[str]  # loaded before consent and still loaded after rejection
    new: set[str]  # loaded only after rejection
    # Loaded after rejection and not cited, with the reason: every request to
    # the domain was a tag manager's library or a Consent Mode ping with storage
    # denied (`not_cited_after_rejection`). Neither in `persistent` nor in `new`.
    not_cited: dict[str, str] = field(default_factory=dict)

    @property
    def all(self) -> set[str]:
        return self.persistent | self.new


def page_not_served(result: ScanResult) -> bool:
    """The site answered with an error status, so nothing else describes it.

    Measured on canon.it, 2026-09-26: 403 Access Denied from the Akamai edge,
    364 bytes, identical with and without a browser User-Agent. A headless
    browser loads that page like any other and finds no trackers, no banner and
    one cookie — and every one of those is a fact about an error page.

    Reporting it as "0 trackers before consent" is the strongest claim this
    tool can make, assembled entirely out of never having seen the site.

    A status of None is not a failure: the navigation produced no response,
    which is a timeout, and the session already carries that as an error.

    Any of the three sessions, not the first alone. Measured on www.zalando.it
    on 2026-10-09, in a batch run: the pre-consent session got no response at
    all, the post-reject session got the edge's 403 page with a banner on it,
    and the verdict came out as VIOLATION "new after rejection" — assembled
    from one session that saw nothing and one that saw an error page. The
    verdict rests on session 3; an error page there leaves it nothing to rest on.
    """
    return not_served(result) is not None


PLAIN_TIMEOUT_MS = 15000


async def plain_status(request: APIRequest, url: str, user_agent: str) -> int | None:
    """The status a request with no browser gets for `url`, after redirects.

    Sent with Playwright's own HTTP client, which runs in the driver and loads no
    page: no browser, no JavaScript, no cookies from the sessions. Not httpx: the
    NIS2 document says only the law sources are fetched with it, and
    tests/test_nis2_evidence.py holds the package to that.

    The browser's own User-Agent, so that what differs from the sessions is the
    browser and nothing else. None when nothing answered: no status is not a
    refusal, and reading it as one would state a cause nobody measured.
    """
    context = await request.new_context(
        user_agent=user_agent or None,
        extra_http_headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
        timeout=PLAIN_TIMEOUT_MS,
    )
    try:
        response = await context.get(url)
        return response.status
    except PlaywrightError:
        return None
    finally:
        await context.dispose()


async def check_refusal(result: ScanResult, fetch) -> None:
    """When a session got an error page, ask once without a browser.

    An error status says the site was not seen; it does not say whether the edge
    refused this address or the browser, and the two need opposite actions. Measured
    on msi.com on 2026-09-29: `httpx` got the same 403 as the browser, so the
    address was refused. Measured on 2026-12-20 on a public site behind Akamai,
    from the same address: headless Chromium got 403 "Access Denied", a plain
    request and Chromium with a window both got the site with 200. The report
    said "no browser setting changes it" in both cases; it now says what this
    request got.

    Nothing is sent when every session got the site.
    """
    if not_served(result) is None:
        return
    result.plain_status = await fetch(result.url, result.user_agent)


def not_served(result: ScanResult) -> tuple[str, int] | None:
    """The first session whose document was an error page, as (name, status)."""
    for session in (result.pre_consent, result.post_accept, result.post_reject):
        if session.status is not None and session.status >= 400:
            return session.session, session.status
    return None


def unreachable(session: SessionResult) -> bool:
    """The session's page never loaded: the navigation failed before any
    document answered.

    An error, no status, and nothing a document would have left: no title, no
    text, no banner, no click, no request, no cookie. That is a name that does
    not resolve, a connection refused or reset, or a timeout before the first
    byte. Measured on 2026-11-17: www.gnu.org's pre-consent session got
    net::ERR_CONNECTION_RESET while the other two loaded, and the verdict was
    OK, built on a session that had measured nothing.

    A timeout after the page had answered is not this: the status is recorded
    (`served`), and the session is incomplete, not empty.
    """
    return bool(session.error) and session.status is None and not (
        session.title or session.text or session.banner_found or session.consent_clicked
        or session.trackers or session.external or session.cookies
    )


def not_reached(result: ScanResult) -> str | None:
    """The error of a site no session could load, or None.

    Every session unreachable is a site never seen, the same as an error page:
    NOT MEASURED, not UNVERIFIED. An unresolvable host used to exit with 2 and
    "reject button not found", a statement about a banner nobody saw.
    """
    sessions = (result.pre_consent, result.post_accept, result.post_reject)
    if all(unreachable(session) for session in sessions):
        return result.pre_consent.error
    return None


# A bot-management edge refuses in two ways, and only one of them looks like a
# refusal. `page_not_served` catches the status; these catch the other, where the
# challenge answers 200 and the browser loads it like any other page.
#
# 202 is what AWS WAF returns with its JavaScript challenge: a success status
# carrying something that is not the page, which is why it needs naming here.
#
# 429 and 503 are deliberately *not* in this set, although a challenge often uses
# them. They are above 400, so `page_not_served` already reports "this is not the
# site" — which is true — and calling a bare 503 a bot challenge would put a cause
# on it that nobody established. A 503 that also says "Just a moment" is a
# challenge, and the text is what says so.
CHALLENGE_STATUSES = frozenset({202})

# Enough for a challenge's words, which are always in the first screenful, and not
# enough to carry someone else's article around in a report.
_TEXT_SNIFF = 4000

# The page's own words. Deliberately narrow: this tool audits cookie banners, so
# the words "cookies" and "please enable" appear on almost every compliant site
# in the corpus, and a marker that fired on a consent notice would make
# cookieradar refuse to audit exactly the sites doing it right.
CHALLENGE_TEXT = (
    re.compile(r"just a moment", re.I),
    re.compile(r"checking your browser", re.I),
    re.compile(r"attention required.{0,3}\|\s*cloudflare", re.I),
    re.compile(r"verify(ing)? (that )?you are (human|a human)", re.I),
    re.compile(r"review(ing)? the security of your connection", re.I),
    re.compile(r"pardon our interruption", re.I),
    re.compile(r"incapsula incident", re.I),
    re.compile(r"request unsuccessful", re.I),
    re.compile(r"enable javascript and cookies to continue", re.I),
    re.compile(r"ddos protection by", re.I),
    re.compile(r"(cf-browser-verification|__cf_chl|challenge-platform)", re.I),
)

# Corroboration only, never a verdict on their own. `__cf_bm` is set on a large
# share of ordinary sites that serve their own pages perfectly well: reading it as
# a block would lose coverage silently, which is the failure that looks like
# caution. Once the page has already said it is a challenge, naming the vendor is
# what lets an operator ask the right party for access.
CHALLENGE_COOKIES = (
    "__cf_bm", "cf_clearance", "__cf_chl",        # Cloudflare
    "aws-waf-token",                               # AWS WAF
    "datadome",                                    # DataDome
    "_px", "_pxhd", "_pxvid",                      # HUMAN / PerimeterX
    "ak_bmsc", "bm_sv", "bm_sz", "bm_mi",          # Akamai Bot Manager
    "incap_ses", "visid_incap", "nlbi_",           # Imperva
    "reese84",                                     # Kasada
)

CHALLENGE_HOSTS = (
    "challenges.cloudflare.com",
    "captcha-delivery.com",
    "perimeterx.net",
    "px-cloud.net",
    "hcaptcha.com",
    "recaptcha.net",
)


@dataclass(frozen=True)
class Challenge:
    """Why the document in hand is not the site, in words a reader can check."""

    signals: tuple[str, ...] = ()

    @property
    def seen(self) -> bool:
        return bool(self.signals)

    def describe(self) -> str:
        return "; ".join(self.signals)


def bot_challenge(result: ScanResult) -> Challenge:
    """Whether a bot-management challenge stood between us and the site.

    Measured on msi.com on 2026-09-29, this is *not* what a headless browser
    normally meets: msi.com answers 403 with a 363-byte Access Denied page, and
    `httpx` with no browser at all gets the identical answer with and without a
    Chrome User-Agent. That is an edge refusing a network address, which
    `page_not_served` already reports, and no browser setting changes it.

    What this catches is the other shape: a challenge served with a status the
    scanner reads as success. The page identity decides — its title or its text —
    or a status that means "not the page you asked for". Cookies and vendor hosts
    are added to the explanation once one of those has fired, and never decide on
    their own.

    An error page is left alone: 403 and a challenge both mean "the site was not
    seen", but they need different actions from whoever reads the report, so
    merging them would tell an operator to change their browser when the answer is
    to ask for access from this address.

    Any of the three sessions, as `not_served`: the verdict rests on the
    post-reject visit, and a challenge served there, with the other two normal,
    left the audit citing "no refusal offered" about a page that was not the
    site. A session after the first is named in the signals.
    """
    for session in (result.pre_consent, result.post_accept, result.post_reject):
        signals = _challenge_signals(session)
        if signals:
            if session is not result.pre_consent:
                signals[0] = f"in the {session.session} session, {signals[0]}"
            return Challenge(signals=tuple(signals))
    return Challenge()


def _challenge_signals(session: SessionResult) -> list[str]:
    """What in one session says it got a challenge and not the page; [] if nothing."""
    status = session.status
    signals: list[str] = []
    haystack = f"{session.title}\n{session.text}"
    for pattern in CHALLENGE_TEXT:
        found = pattern.search(haystack)
        if found:
            where = "title" if pattern.search(session.title) else "page text"
            signals.append(f"the {where} says {found.group(0)!r}")
            break
    if status in CHALLENGE_STATUSES:
        signals.append(f"the site answered HTTP {status}, which is a challenge "
                       f"and not a page")
    if not signals:
        return []

    named = [c["name"] for c in session.cookies
             if any(str(c.get("name", "")).startswith(p) for p in CHALLENGE_COOKIES)]
    if named:
        signals.append("bot-management cookies set: " + ", ".join(sorted(named)))
    vendors = sorted({r.host for r in session.external
                      if any(r.host == h or r.host.endswith(f".{h}")
                             for h in CHALLENGE_HOSTS)})
    if vendors:
        signals.append("challenge hosts contacted: " + ", ".join(vendors))
    return signals


def find_violations(result: ScanResult) -> Violations:
    """Every tracker loaded after rejection is a violation, but for the requests
    that show nothing stored or read (`not_cited_after_rejection`)."""
    pre = {t.domain for t in result.pre_consent.trackers}
    session = result.post_reject
    rej: set[str] = set()
    reasons: dict[str, list[str]] = {}
    for request in session.trackers:
        reason = _not_cited_reason(request, session.cookies) if session.consent_clicked else None
        if reason is None:
            rej.add(request.domain)
        elif reason not in reasons.setdefault(request.domain, []):
            reasons[request.domain].append(reason)
    not_cited = {domain: ", ".join(r) for domain, r in sorted(reasons.items()) if domain not in rej}
    return Violations(persistent=rej & pre, new=rej - pre, not_cited=not_cited)


def not_cited_after_rejection(result: ScanResult) -> dict[str, str]:
    """The tracker domains loaded after a refusal and not cited, with the reason.

    The rule the report already applied before any choice ("a request alone does
    not show that anything was stored"), after the refusal and narrower. Two
    kinds of request, and only when every request to the domain was one of them:

    - a tag manager's own library, fetched as a script (`_tag_manager_library`):
      code downloaded, nothing stored on the device or read from it. What the
      code then does is a beacon or a cookie, and those are cited;
    - a Google Consent Mode ping whose `gcs` is G100: ad_storage and
      analytics_storage both denied, the cookieless ping a refusal leaves.

    Neither when the session holds a tracking cookie by name (`_ga`, `_fbp`,
    ...) or a cookie on that domain: something wrote it, and it may have been
    this code. Measured on 2026-11-17 after a clicked refusal: www.köln.de
    loaded gtm.js, gtag/js and a G100 collect and nothing else, and
    www.comune.milano.it nine scripts from assets.adobedtm.com and no Adobe
    beacon. Both were VIOLATION, cited under four provisions.
    """
    return find_violations(result).not_cited


# Google's hosts on the list, where a Consent Mode ping goes.
GOOGLE_DOMAINS = frozenset({"google-analytics.com", "googletagmanager.com", "doubleclick.net",
                            "googlesyndication.com"})


def _tag_manager_library(url: str) -> bool:
    """A tag manager's own code, by host and path: Google Tag Manager's gtm.js
    and gtag/js, Adobe Launch (assets.adobedtm.com, the library, its extensions
    and its rules), Tealium iQ's utag, TagCommander's containers. Its beacons
    go to other paths and hosts (googletagmanager.com/td, omtrdc.net, ...)."""
    parts = urlparse(url)
    host = (parts.hostname or "").rstrip(".").lower()
    path = parts.path
    if host in ("www.googletagmanager.com", "googletagmanager.com"):
        return path in ("/gtm.js", "/gtag/js")
    if host == "assets.adobedtm.com":
        return path.endswith(".js")
    if host == "tags.tiqcdn.com":
        return path.startswith("/utag/") and path.endswith(".js")
    if host == "cdn.tagcommander.com":
        return path.endswith(".js")
    return False


def _storage_denied_ping(request: TrackerRequest) -> bool:
    """A Google Consent Mode request saying both storages are denied (gcs=G100)."""
    return request.domain in GOOGLE_DOMAINS and parse_qs(urlparse(request.url).query).get("gcs") == ["G100"]


def _cookie_of(domain: str, cookies: list[Cookie]) -> bool:
    """A tracking cookie by name, or any cookie set on `domain`."""
    for cookie in cookies:
        name = cookie.get("name") or ""
        if name in TRACKING_COOKIE_NAMES or name.startswith(TRACKING_COOKIE_PREFIXES):
            return True
        if tracker_domain(f"https://{(cookie.get('domain') or '').lstrip('.')}/") == domain:
            return True
    return False


def _not_cited_reason(request: TrackerRequest, cookies: list[Cookie]) -> str | None:
    if _cookie_of(request.domain, cookies):
        return None
    if request.resource_type == "script" and _tag_manager_library(request.url):
        return "tag manager library"
    if _storage_denied_ping(request):
        return "Consent Mode ping, storage denied"
    return None


class Verdict(IntEnum):
    """The outcome of an audit. The values are the command line's exit codes."""
    OK = 0
    VIOLATION = 1
    UNVERIFIED = 2
    ERROR = 3


def verdict(result: ScanResult) -> Verdict:
    """The one place the verdict is decided, for the command line and for callers.

    Public because a caller that re-derived it got it narrower: APKRadar's
    `--full` counted only trackers seen both before consent and after rejection,
    and printed "none persist" for the other three ways a site is not OK.
    """
    if page_not_served(result) or bot_challenge(result).seen or not_reached(result):
        # Not UNVERIFIED: that means the site was seen and the refusal could
        # not be exercised. Here the site was never seen — either the edge
        # refused it outright, or what came back was a challenge and not the
        # page, or no session got a page at all. A challenge answering 200
        # would otherwise reach the checks below and be reported as a site
        # with no trackers and no banner.
        return Verdict.ERROR
    # Before the refusal is considered: tracking stored on the device before any
    # choice is a violation whatever the banner did afterwards (art. 122(1)
    # Codice privacy). Same exit code, its own cause in the report.
    if stored_before_choice(result):
        return Verdict.VIOLATION
    if not result.post_reject.consent_clicked:
        return Verdict.UNVERIFIED
    if find_violations(result).all:
        return Verdict.VIOLATION
    # A clean session 3 says nothing about session 1 if session 1 never loaded:
    # the storage before any choice was not measured, and OK would vouch for it.
    # Nor about the page after the refusal if the reload after the click failed.
    if (unreachable(result.pre_consent) or unreachable(result.post_reject)
            or result.post_reject.reload_failed):
        return Verdict.UNVERIFIED
    return Verdict.OK


TRACKER_DOMAINS = [
    "google-analytics.com",
    "googletagmanager.com",
    "googlesyndication.com",
    "doubleclick.net",
    "facebook.com",
    "facebook.net",
    "adform.net",
    "adobedtm.com",
    "omtrdc.net",
    "demdex.net",
    "everesttech.net",
    "adsrvr.org",
    "casalemedia.com",
    "rubiconproject.com",
    "pubmatic.com",
    "openx.net",
    "3lift.com",
    "tapad.com",
    "id5-sync.com",
    "newrelic.com",
    "nr-data.net",
    "go-mpulse.net",
    "scorecardresearch.com",
    "amazon-adsystem.com",
    "flashtalking.com",
    "bing.com",
    "linkedin.com",
    "tiktok.com",
    "hotjar.com",
    "clarity.ms",
    "mouseflow.com",
    "contentsquare.net",
    "tagcommander.com",
    "tiqcdn.com",
    "klaviyo.com",
    "ekonsilio.io",
]


def tracker_domain(url: str) -> str | None:
    """
    Registrable domain of a tracker URL, or None if the host is not a tracker.
    TRACKER_DOMAINS entries are registrable domains, so the matching entry is
    the eTLD+1: region1.google-analytics.com → google-analytics.com.
    """
    host = (urlparse(url).hostname or "").rstrip(".")
    for domain in TRACKER_DOMAINS:
        if host == domain or host.endswith("." + domain):
            return domain
    return None


def is_tracker(url: str) -> bool:
    """Check if the URL host is a known tracker domain or one of its subdomains."""
    return tracker_domain(url) is not None


# Cookies that are tracking storage by their name wherever they are set, measured
# before any choice on 2026-10-17: Google Analytics' `_ga` (repubblica.it,
# subito.it) and GA4's per-property `_ga_<id>`, Meta's `_fbp` (subito.it), Google
# Ads' `_gcl_au`. A tracker domain's own cookie (`IDE` on doubleclick.net) counts
# by its domain.
TRACKING_COOKIE_NAMES = {"_ga", "_fbp", "_gcl_au"}
TRACKING_COOKIE_PREFIXES = ("_ga_",)


def stored_before_choice(result: ScanResult) -> list[str]:
    """The tracking cookies present at the end of the pre-consent session.

    Nothing is clicked in that session, so each one was written before any
    choice: storage on the user's device without consent, which is what art.
    122(1) of the Codice privacy and ePrivacy art. 5(3) are about. A request to
    a tracker's host is not counted here — it does not by itself show that
    anything was stored or read.
    """
    # A cookie counts by its domain only when that domain is not the site's: a
    # site that is itself on the list (linkedin.com) has its own cookies, and its
    # own requests were already left out as first-party (`is_same_site`). By its
    # name it counts wherever it is: `_ga` is always written on the site's domain.
    site = result.pre_consent.host or _ascii_host(urlparse(result.url).hostname or "")
    found = set()
    for cookie in result.pre_consent.cookies:
        name = cookie.get("name") or ""
        domain = (cookie.get("domain") or "").lstrip(".")
        if (name in TRACKING_COOKIE_NAMES or name.startswith(TRACKING_COOKIE_PREFIXES)
                or (tracker_domain(f"https://{domain}/") and not is_same_site(site, domain))):
            found.add(f"cookie {name} ({domain})")
    return sorted(found)


ACCEPT_SELECTORS = [
    "#onetrust-accept-btn-handler",
    "button[id*='accept-all']",
    "button[class*='accept-all']",
    # A substring match, so "disagree" has to be excluded by name: Didomi puts
    # `didomi-notice-agree-button` and `didomi-notice-disagree-button` side by
    # side, and the selectors are tried before the labels.
    "button[id*='agree']:not([id*='disagree'])",
    # Usercentrics renders its banner inside a shadow root with no ids on the
    # buttons; `data-testid` is the one stable handle. Playwright's selectors
    # pierce open shadow roots. Measured on zalando.it, 2026-10-09.
    "[data-testid='uc-accept-all-button']",
    # Cookiebot's ids do not change with the language: "Allow all" in English,
    # "Accetta tutti" in Italian (cookiebot.com, 2026-10-17).
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
    # Google Funding Choices: the publisher picks the words, the class stays
    # (ilmeteo.it, 2026-11-27: "accetta").
    ".fc-cta-consent",
]
REJECT_SELECTORS = [
    "#onetrust-reject-all-handler",
    ".ot-pc-refuse-all-handler",
    "button[id*='reject-all']",
    "button[class*='refuse-all']",
    # TrustArc's "required cookies only": `#truste-consent-required` on enel.it
    # ("Continua senza accettare"), `#truste-consent-required2` on poste.it ("Non
    # accetto", with the close icon `#truste-consent-required` after it in the
    # DOM, an <a> without href). Prefix match, any tag, first visible in DOM
    # order: the button a person would click comes first on both. Measured
    # 2026-10-09, when both sites were reported as offering no refusal.
    "[id^='truste-consent-required']",
    "[data-testid='uc-deny-all-button']",
    # Cookiebot's "Deny" / "Rifiuta", same id in both (cookiebot.com, 2026-10-17).
    "#CybotCookiebotDialogBodyButtonDecline",
    # Google Funding Choices' refusal, whatever the publisher calls it:
    # "continua senza accettare" on ilmeteo.it (2026-11-27), "Non acconsento"
    # elsewhere (#97).
    ".fc-cta-do-not-consent",
]

# The close "×" of a consent platform, tried only after every explicit refusal.
# iubenda's banner says what its X does — "Chiudi questa informativa per
# continuare senza accettare" (aranzulla.it, 2026-10-17) — and the Garante's 2021
# cookie guidelines describe closing the banner as keeping the default, which is
# no consent. Selectors and not labels: "Chiudi" alone would also close a
# newsletter pop-up, and that is not a refusal of anything. Visible only, as
# everywhere: repubblica.it keeps an X in the page with `display: none`.
CLOSE_SELECTORS = [
    ".iubenda-cs-close-btn",
    "#didomi-notice-x-button",
    ".onetrust-close-btn-handler",
    "#CybotCookiebotBannerCloseButton",
]

# A refusal that costs a subscription: seen, named in the report, never clicked.
# Measured on repubblica.it, 2026-10-17 (iubenda, `.iubenda-cs-reject-btn`).
#
# Every step that clicks checks a candidate against these first: on ansa.it on
# 2026-11-17 iubenda's close X, `.iubenda-cs-close-btn`, was labelled "Rifiuta e
# abbonati", the close step clicked it, and Piano's checkout opened.
PAY_TO_REFUSE_LABELS = [
    re.compile(r"^\s*rifiuta\s+e\s+abbonati\s*$", re.I),
    # The same wall in English: "Reject all and subscribe", "Decline and subscribe"
    re.compile(r"^\s*(reject|decline|refuse)(\s+all)?\s+and\s+subscribe\s*$", re.I),
]

# Whole accessible names, case-insensitive: "OK" must not match "Cookie settings",
# "Accept" must not match "Don't accept".
ACCEPT_LABELS = [
    re.compile(r"^\s*accett[ao](\s+tutt[oi])?(\s+i\s+cookie)?\s*$", re.I),
    re.compile(r"^\s*accept(\s+all)?(\s+cookies)?\s*$", re.I),
    re.compile(r"^\s*ok\s*$", re.I),
    # Measured on 2026-10-17: "Allow all" (Cookiebot, cookiebot.com, en-US) and
    # "ACCETTA E CONTINUA" (corriere.it). "Allow selection" stays out: on a
    # fresh visit it accepts what the switches say, the necessary only.
    re.compile(r"^\s*allow\s+all\s*$", re.I),
    re.compile(r"^\s*accetta\s+e\s+continua\s*$", re.I),
    # Measured on 2026-11-27 (#97): "Accetta e chiudi" (giallozafferano.it,
    # iubenda), "Accept additional cookies" (gov.uk), "TILLAD ALLE" (dr.dk,
    # Danish for "allow all"; its "Tillad udvalgte" is "Allow selection" again).
    re.compile(r"^\s*accetta\s+e\s+chiudi\s*$", re.I),
    re.compile(r"^\s*accept\s+additional\s+cookies\s*$", re.I),
    re.compile(r"^\s*tillad\s+alle\s*$", re.I),
]
REJECT_LABELS = [
    # "Rifiuta i cookie non tecnici": inps.it, #refuseAnalyticsBtn, 2026-11-27 (#97)
    re.compile(r"^\s*rifiuta(\s+tutt[oi])?(\s+i\s+cookie(\s+non\s+tecnici)?)?\s*$", re.I),
    # gov.uk, 2026-11-27 (#97)
    re.compile(r"^\s*reject\s+additional\s+cookies\s*$", re.I),
    re.compile(r"^\s*reject(\s+all)?(\s+cookies)?\s*$", re.I),
    re.compile(r"^\s*decline(\s+all)?\s*$", re.I),
    # Cookiebot's refusal in English (cookiebot.com, 2026-10-17).
    re.compile(r"^\s*deny\s*$", re.I),
    # The refusals Italian banners actually carry, measured on 2026-10-09:
    # "Non accetto" (poste.it), "Continua senza accettare" (enel.it, whose
    # banner says it leaves only technical cookies), "Solo gli essenziali"
    # (zalando.it). Whole names, so "accetto" inside "non accetto" cannot be
    # read as acceptance — ACCEPT_LABELS anchor on "accett" at the start.
    re.compile(r"^\s*non\s+accett[ao]\s*$", re.I),
    re.compile(r"^\s*continua\s+senza\s+accettare\s*$", re.I),
    re.compile(r"^\s*continue\s+without\s+accepting\s*$", re.I),
    re.compile(r"^\s*solo\s+(i\s+|gli\s+)?(cookie\s+)?(tecnici|necessari|essenziali)\s*$", re.I),
    re.compile(r"^\s*(only\s+)?(the\s+)?(essential|necessary)(\s+cookies)?(\s+only)?\s*$", re.I),
]


def _scopes(page: Page) -> list:
    """Where a banner can be: the page's main frame first, then every frame in it.

    Sourcepoint renders its message in an iframe (theguardian.com, bbc.co.uk,
    2026-11-27), and a search of the main frame alone saw no banner, no refusal and
    no paywall there (#96). A Frame answers query_selector_all and get_by_role as
    the page does."""
    main = page.main_frame
    return [main, *(frame for frame in page.frames if frame is not main)]


async def _first_visible(page: Page, selector: str):
    """First visible element matching selector (the first match may be hidden), in any frame."""
    for scope in _scopes(page):
        try:
            for element in await scope.query_selector_all(selector):
                if await element.is_visible():
                    return element
        except PlaywrightError:
            # A frame that detached while it was read: the others still count
            continue
    return None


async def _sold_with_a_subscription(control) -> bool:
    """Whether a control is named as a refusal that costs a subscription.

    Its aria-label, its text, its value and its title: what makes up the name a
    person or a screen reader is given. A close X can carry the name, as on
    ansa.it, and a selector cannot tell.
    """
    names = []
    for read in (lambda: control.get_attribute("aria-label"), control.inner_text,
                 lambda: control.get_attribute("value"), lambda: control.get_attribute("title")):
        with suppress(PlaywrightError):
            names.append(await read())
    return any(
        label.search(" ".join(name.split()))
        for name in names if isinstance(name, str)
        for label in PAY_TO_REFUSE_LABELS
    )


async def _first_clickable(page: Page, selector: str):
    """First visible match, in any frame, that is not a refusal sold with a subscription."""
    for scope in _scopes(page):
        try:
            for element in await scope.query_selector_all(selector):
                if await element.is_visible() and not await _sold_with_a_subscription(element):
                    return element
        except PlaywrightError:
            continue
    return None


async def _click_consent_button(page: Page, selectors: list[str], labels: list[re.Pattern],
                                before_click=None) -> bool:
    """Click the first visible match: CSS selectors first, then buttons by accessible name.

    `before_click`, when given, is awaited with the element about to be clicked:
    what surrounds a button has to be read before the click takes the banner away.
    """
    for selector in selectors:
        try:
            btn = await _first_clickable(page, selector)
            if btn:
                if before_click:
                    await before_click(btn)
                await btn.click()
                return True
        except PlaywrightError:
            pass
    for label in labels:
        for scope in _scopes(page):
            try:
                buttons = scope.get_by_role("button", name=label)
                for i in range(await buttons.count()):
                    btn = buttons.nth(i)
                    if await btn.is_visible() and not await _sold_with_a_subscription(btn):
                        if before_click:
                            await before_click(btn)
                        await btn.click()
                        return True
            except PlaywrightError:
                pass
    return False


async def _visible_label(page: Page, labels: list[re.Pattern]) -> str:
    """The text of the first visible button or link whose accessible name matches, or "".

    Links too: corriere.it's "Rifiuta e abbonati" is an `<a href="#">` (2026-10-17),
    and among buttons alone that wall showed no refusal of any kind.
    """
    for label in labels:
        for scope in _scopes(page):
            for role in ("button", "link"):
                try:
                    controls = scope.get_by_role(role, name=label)
                    for i in range(await controls.count()):
                        control = controls.nth(i)
                        if await control.is_visible():
                            return " ".join((await control.inner_text()).split())
                except PlaywrightError:
                    pass
    return ""


# Counted in the page, around the accept button. The banner is the outermost
# ancestor that a consent platform marks as one — a dialog role, or an id or
# class naming cookies, consent or the platform — and None when there is none,
# since a count over an unknown area says nothing. Counted: visible buttons,
# elements with role=button, input buttons, and links that stay on the page
# (empty href, "#…", javascript:); a link that leaves, to the cookie policy, is
# something to read and not a choice. An <a> with no href is not a control at
# all. A control wrapping another is counted once, as the inner one.
_OTHER_CONTROLS_JS = """
accept => {
  const marker = /cookie|consent|gdpr|banner|cmp|privacy|iubenda|didomi|onetrust|truste|cybot|usercentrics/i;
  let banner = null;
  for (let n = accept.parentElement; n && n !== document.body; n = n.parentElement) {
    const role = n.getAttribute('role');
    if (role === 'dialog' || role === 'alertdialog' || n.getAttribute('aria-modal') === 'true'
        || marker.test(n.id) || marker.test(n.getAttribute('class') || '')) {
      banner = n;
    }
  }
  if (!banner) return null;
  const selector = 'button, [role=button], input[type=button], input[type=submit], a[href]';
  const isControl = el => {
    if (el.tagName !== 'A' || el.getAttribute('role') === 'button') return true;
    const href = el.getAttribute('href').trim();
    return href === '' || href.startsWith('#') || /^javascript:/i.test(href);
  };
  const visible = el => el.getClientRects().length > 0
    && el.checkVisibility({visibilityProperty: true, checkVisibilityCSS: true});
  let count = 0;
  for (const el of banner.querySelectorAll(selector)) {
    if (el === accept || el.contains(accept) || accept.contains(el)) continue;
    if (!isControl(el) || !visible(el)) continue;
    if ([...el.querySelectorAll(selector)].some(inner => isControl(inner) && visible(inner))) continue;
    count++;
  }
  return count;
}
"""


async def _other_controls(button) -> int | None:
    try:
        return await button.evaluate(_OTHER_CONTROLS_JS)
    except PlaywrightError:
        return None


def _is_main_document(request) -> bool:
    """A navigation of the page itself, as opposed to one of its frames."""
    # `request.frame` raises on a service worker's request, which has no frame,
    # but none gets here: Playwright hands them to the context alone, never to
    # `page.on("request")`, and none is a navigation, so the `and` would stop
    # first anyway. Measured with 1.63 on Windows and Linux; the integration test
    # with a fetching service worker keeps it so.
    return bool(request.is_navigation_request()) and request.frame.parent_frame is None


def _add_error(result: SessionResult, error: Exception) -> None:
    message = str(error).splitlines()[0] if str(error) else type(error).__name__
    result.error = f"{result.error}; {message}" if result.error else message


async def _run_session(
    context: BrowserContext,
    url: str,
    session_name: str,
    accept: bool | None = None,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    trackers: TrackerDB | None = None,
) -> SessionResult:
    """
    Run a single browser session and collect trackers.
    Playwright errors are recorded in result.error instead of being raised;
    a navigation timeout does not stop the analysis of the loaded page.
    """
    result = SessionResult(session=session_name)
    page = await context.new_page()
    page_host = _ascii_host(urlparse(url).hostname or "")

    # Intercept requests
    def handle_request(request):
        nonlocal page_host
        now = time.time()
        host = (urlparse(request.url).hostname or "").rstrip(".")
        if host and _is_main_document(request):
            # The site is where the navigation lands, not what was typed: when
            # example.com redirected to example.it, every resource of
            # example.it came out as an unknown external host.
            page_host = host
        if is_same_site(page_host, host):
            # The site's own requests are first-party, which the README puts out
            # of scope. Without this, auditing linkedin.com found linkedin.com a
            # tracker of itself — its own document, in every session, so always
            # a VIOLATION "persists from pre-consent".
            return

        domain = tracker_domain(request.url)
        if domain:
            result.trackers.append(TrackerRequest(
                url=request.url,
                domain=domain,
                resource_type=request.resource_type,
                timestamp=now,
            ))

        # Every external host, recognised or not. Before this line everything
        # that was not among the 34 built-in domains disappeared, and the report
        # could not say out of how many hosts its counts had been chosen.
        if host:
            result.external.append(ExternalRequest(
                url=request.url,
                host=host,
                resource_type=request.resource_type,
                timestamp=now,
                domain=domain,
                tracker=trackers.lookup(host) if trackers is not None else None,
            ))

    page.on("request", handle_request)

    # The main document's status as it arrives, independently of `goto`.
    # `goto` returns the response only when the wait for `networkidle` succeeds;
    # when the page keeps the network busy it raises instead, and the status that
    # had arrived in the first second was lost with it. Measured on 2026-10-09:
    # zalando.it answered 403 from its edge with a page whose scripts never went
    # quiet, so the status was None, `page_not_served` saw nothing wrong, and the
    # audit said "0 trackers before consent, UNVERIFIED" about an error page.
    # enel.it and poste.it, served with 200 and never idle, lost theirs the same
    # way. A redirect answers once per hop, and the document is the last one.
    served: list[int] = []

    def handle_response(response):
        if _is_main_document(response.request):
            served.append(response.status)

    page.on("response", handle_response)

    try:
        try:
            response = await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            # Kept rather than discarded: everything measured below describes
            # whatever document came back, and on canon.it that is a 364-byte
            # Access Denied page from an edge.
            result.status = response.status if response is not None else None
        except PlaywrightTimeoutError as e:
            _add_error(result, e)
            # None only when no document ever answered: that is the timeout the
            # error already describes. A document that did answer keeps its status.
            result.status = served[-1] if served else None
        await page.wait_for_timeout(3000)

        # The document's own identity, for `bot_challenge`. Taken after the wait
        # above because a challenge either resolves or settles into its final
        # words in the first seconds, and the title before that is often empty.
        #
        # Both are best effort: a page that navigated away mid-read raises, and a
        # missing title is not worth losing a session over. The cap is because
        # only the first screenful ever carries a challenge's words, and a report
        # should not hold a megabyte of someone else's article.
        with suppress(PlaywrightError):
            result.title = await page.title()
        with suppress(PlaywrightError):
            result.text = (await page.evaluate(
                "() => document.body ? document.body.innerText : ''"
            ))[:_TEXT_SNIFF]

        # Check for cookie banner
        # Case-insensitive (` i`): Cookiebot's dialog is "CybotCookiebotDialog",
        # and `[id*='cookie']` missed it on cookiebot.com on 2026-10-17. Didomi's
        # notice names none of these words, so its own prefix is listed: on
        # subito.it that day it was `#didomi-popup` inside `#didomi-host`, and
        # the host is an empty, invisible element until the notice is mounted.
        banner_selectors = [
            "[id*='cookie' i]", "[class*='cookie' i]",
            "[id*='consent' i]", "[class*='consent' i]",
            "[id*='gdpr' i]", "[class*='gdpr' i]",
            "[id*='banner' i]", "[class*='banner' i]",
            "[id^='didomi-']",
            # Sourcepoint's iframe, whose container is `sp_message_container_<n>`
            # and names none of the words above (theguardian.com, bbc.co.uk,
            # 2026-11-27: `#sp_message_iframe_1533641`, "SP Consent Message").
            "iframe[id^='sp_message_iframe']",
        ]
        for selector in banner_selectors:
            try:
                if await _first_visible(page, selector):
                    result.banner_found = True
                    break
            except PlaywrightError:
                pass

        # Accept all
        if accept is True:
            async def count_the_rest(button):
                result.other_controls = await _other_controls(button)

            if await _click_consent_button(page, ACCEPT_SELECTORS, ACCEPT_LABELS,
                                           before_click=count_the_rest):
                result.consent_clicked = True
                await page.wait_for_timeout(2000)

        # Reject all
        elif accept is False:
            # Where the lists stood when the refusal was clicked. What came
            # before belongs to the page without a choice; what came after,
            # from the click on, belongs to the refusal. The lists used to be
            # emptied after the two seconds' wait that follows the click, and a
            # tag that fires on the consent update, 300 ms after it, was thrown
            # away with everything else.
            marks = [0, 0]

            async def mark_the_click(_control) -> None:
                marks[:] = [len(result.trackers), len(result.external)]

            # Step 1 — try rejecting outright
            rejected = await _click_consent_button(page, REJECT_SELECTORS, REJECT_LABELS,
                                                   before_click=mark_the_click)
            if rejected:
                await page.wait_for_timeout(2000)

            # Step 2 — OneTrust a due step: apri preferenze poi rifiuta
            if not rejected:
                try:
                    pc_btn = await _first_clickable(page, "#onetrust-pc-btn-handler")
                    if pc_btn:
                        await pc_btn.click()
                        await page.wait_for_timeout(2000)
                        refuse_btn = await _first_clickable(page, ".ot-pc-refuse-all-handler")
                        if refuse_btn:
                            await mark_the_click(refuse_btn)
                            await refuse_btn.click()
                            await page.wait_for_timeout(2000)
                            rejected = True
                except PlaywrightError:
                    pass

            # Step 3 — the platform's close X, which keeps the default
            if not rejected:
                rejected = await _click_consent_button(page, CLOSE_SELECTORS, [],
                                                       before_click=mark_the_click)
                if rejected:
                    await page.wait_for_timeout(2000)

            if not rejected:
                result.pay_to_refuse = await _visible_label(page, PAY_TO_REFUSE_LABELS)

            if rejected:
                result.consent_clicked = True
                # Only requests made from the rejection on count for this session.
                # `external` is cut together with `trackers`: keeping it would
                # make every host contacted before the rejection appear among
                # the post-rejection ones, and the count of unknowns would be
                # twice the truth.
                del result.trackers[:marks[0]]
                del result.external[:marks[1]]
                answered = len(served)
                try:
                    await page.reload(wait_until="networkidle", timeout=timeout_ms)
                except PlaywrightTimeoutError as e:
                    # The page answered and kept loading: measured, if incomplete
                    _add_error(result, e)
                except PlaywrightError as e:
                    # Reset, aborted, gone: no page after the refusal at all. The
                    # status and the click are the first load's, and the session
                    # used to read as a measured one with nothing in it.
                    _add_error(result, e)
                    result.reload_failed = True
                    return result
                # What follows measures the reloaded document, so the status is
                # its own: a reload answered 403 or 503 kept the first load's
                # 200, loaded no tracker, and read as OK (#134). Read from
                # `served`, as for the first load, so a reload that answered and
                # then timed out has its status too.
                if len(served) > answered:
                    result.status = served[-1]
                await page.wait_for_timeout(2000)
    except PlaywrightError as e:
        _add_error(result, e)
    finally:
        result.host = page_host
        try:
            result.cookies = await context.cookies()
        except PlaywrightError as e:
            _add_error(result, e)
        await page.close()

    return result


async def _visitor_user_agent(browser) -> str:
    """The browser's own User-Agent, as the same build says it with a window.

    Headless Chromium announces "HeadlessChrome/<version>", and some consent
    platforms answer by showing no banner: on subito.it on 2026-10-17 the Didomi
    notice was never mounted for it and was for "Chrome/<version>". Read from
    the browser rather than written here, so the version is the one that ran.
    """
    context = await browser.new_context()
    try:
        page = await context.new_page()
        native = await page.evaluate("navigator.userAgent")
    finally:
        await context.close()
    return native.replace("HeadlessChrome/", "Chrome/")


async def scan(url: str, headless: bool = True, timeout_ms: int = DEFAULT_TIMEOUT_MS,
               trackers: TrackerDB | None = None) -> ScanResult:
    """
    Scan a URL with three clean sessions.
    Session 1: pre-consent (no interaction)
    Session 2: post-accept-all
    Session 3: post-reject-all + reload
    A failing session is recorded in its error field; the others still run.
    """
    result = ScanResult(url=url)
    sessions = [
        ("pre_consent", "pre-consent", None),
        ("post_accept", "post-accept", True),
        ("post_reject", "post-reject", False),
    ]

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        try:
            result.user_agent = await _visitor_user_agent(browser)
            for attr, name, accept in sessions:
                ctx = await browser.new_context(user_agent=result.user_agent)
                try:
                    session = await _run_session(ctx, url, name, accept=accept,
                                                 timeout_ms=timeout_ms,
                                                 trackers=trackers)
                except Exception as e:
                    session = SessionResult(session=name)
                    _add_error(session, e)
                finally:
                    await ctx.close()
                setattr(result, attr, session)
        finally:
            await browser.close()
        # After the browser is gone, so that nothing of the sessions is shared.
        await check_refusal(result, partial(plain_status, p.request))

    return result
