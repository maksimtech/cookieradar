"""
CookieRadar — Cookie compliance auditor.
GDPR art.5/6/7 — pre-consent, post-reject, GTM analysis
"""
import asyncio
import html
import io
import re
import sys
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from enum import IntEnum
from pathlib import Path
from urllib.parse import urlparse

import typer
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

import cookieradar
from cookieradar.scanner import (
    Violations,
    bot_challenge,
    find_violations,
    not_reached,
    not_served,
    stored_before_choice,
    unreachable,
    verdict,
)


def enable_utf8_output() -> None:
    """Make stdout and stderr accept characters the console cannot encode.

    On Windows the console code page is cp1252, and Python encodes output with
    it: the first emoji — the one in this CLI's own help text — ended the
    program with UnicodeEncodeError before any command had run. It was never
    the command failing, only the printing of its output.

    errors="replace" rather than "strict": a glyph the terminal cannot show
    should come out as a question mark, never as a traceback.

    Streams that cannot be reconfigured are left alone. pytest's capture and
    anything wrapping a pipe are not TextIOWrapper, and replacing them would
    break whatever is reading them; a cosmetic setting is not worth raising
    over, so this gives up quietly.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding == "utf8":
            continue
        with suppress(ValueError, OSError):
            reconfigure(encoding="utf-8", errors="replace")

enable_utf8_output()



class ExitCode(IntEnum):
    """Process exit status: the verdict, so scripts and CI can act on it."""
    OK = 0
    VIOLATION = 1
    UNVERIFIED = 2
    ERROR = 3


def _worst(codes) -> ExitCode:
    """A violation found matters most; a URL not audited outweighs an unverified one."""
    for code in (ExitCode.VIOLATION, ExitCode.ERROR, ExitCode.UNVERIFIED):
        if code in codes:
            return code
    return ExitCode.OK


class _Group(TyperGroup):
    """Command-line usage errors exit with ERROR, not Click's 2 (= UNVERIFIED)."""

    def make_context(self, *args, **kwargs):
        with _usage_error_is_error():
            return super().make_context(*args, **kwargs)

    def invoke(self, ctx):
        with _usage_error_is_error():
            return super().invoke(ctx)


# Click's UsageError: bundled inside Typer by recent versions, so reach it
# through the public BadParameter instead of importing click.
_UsageError = next(c for c in typer.BadParameter.__mro__ if c.__name__ == "UsageError")


@contextmanager
def _usage_error_is_error():
    try:
        yield
    except _UsageError as e:
        e.exit_code = ExitCode.ERROR
        raise


app = typer.Typer(
    name="cookieradar",
    help="🍪 Cookie compliance auditor — GDPR art.5/6/7",
    add_completion=False,
    cls=_Group,
)

console = Console()


def _version_callback(value: bool):
    if value:
        import cookieradar  # read at call time, never a hardcoded copy

        typer.echo(f"CookieRadar {cookieradar.__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True, help="Show the version and exit",
    ),
):
    pass

_SCHEME_URL = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*)://")
# "about:blank", "javascript:…" — but not "localhost:8080" (colon + port)
_SCHEME_ONLY = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(?!\d)")


def normalize_url(url: str) -> str:
    """Add https:// when no scheme is given; only http(s) URLs are allowed."""
    url = url.strip()
    if not url:
        raise ValueError("Empty URL")
    match = _SCHEME_URL.match(url) or _SCHEME_ONLY.match(url)
    if not match:
        url = f"https://{url}"
    elif match.group(1).lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {match.group(1)}")
    # "https://" alone used to pass: the browser then refused to navigate, and
    # an invalid address came out as UNVERIFIED (2) instead of an error (3).
    if not urlparse(url).hostname:
        raise ValueError(f"No host in URL: {url}")
    return url


@contextmanager
def _status(message: str):
    """console.status() that flushes output before the spinner stops.

    While the spinner runs Rich wraps sys.stdout/sys.stderr in a FileProxy and
    does not flush it when restoring them: a partial line left in its buffer
    is printed only when the proxy is garbage-collected, possibly during
    interpreter shutdown ("ImportError: sys.meta_path is None").
    """
    # Both flushes in a `finally`, including the outer one. It sat after the
    # `with` block until 2026-09-29, where an exception leaving the body skipped
    # it — the path where a library's partial line matters most, because it is the
    # run about to print a traceback. SonarCloud's python:S9152 found it; no test
    # did, because every test exercised the success path.
    try:
        with console.status(message):
            try:
                yield
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
    finally:
        console.file.flush()


def _read_urls(path: str) -> list[str]:
    """Non-empty lines of the file, skipping comments (also indented ones)."""
    with open(path, encoding="utf-8-sig") as f:  # -sig: skip a Windows BOM
        lines = [line.strip() for line in f]
    return [line for line in lines if line and not line.startswith("#")]


def _print_session(out: Console, title: str, session, unmeasured: str | None = None):
    """Print session results.

    `unmeasured` is the reason this session never took place. It exists because
    an empty table is not one result: "the page loaded nothing" and "the thing
    this session is named after never happened" are different answers, and only
    the first deserves a tick.
    """
    table = Table(
        title=title,
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Tracker Domain", style="red")
    table.add_column("URL", style="dim", max_width=60)
    table.add_column("Type", style="yellow")

    seen = set()
    for t in session.trackers:
        if t.domain not in seen:
            seen.add(t.domain)
            table.add_row(Text(t.domain), Text(t.url[:60]), Text(t.resource_type))

    if not session.trackers:
        if unmeasured:
            table.add_row(f"[yellow]⚠️  {unmeasured}[/yellow]", "", "")
        else:
            table.add_row("[green]✅ No trackers detected[/green]", "", "")

    out.print(table)
    out.print(f"[dim]Banner found: {'✅' if session.banner_found else '❌'}[/dim]")
    out.print(f"[dim]Cookies: {len(session.cookies)}[/dim]")
    if session.cookies:
        _print_cookies(out, session.cookies)
    _print_external(out, session)
    if session.error:
        out.print(f"[yellow]⚠️  Error: {escape(session.error)}[/yellow]")
    out.print()


def _load_trackers(path):
    """Load a trackerdb from `path`, or None when none was asked for.

    A bad path raises instead of carrying on without the enrichment: whoever
    typed --trackers expects a richer report, and one quietly impoverished is
    indistinguishable from a complete one.

    CookieRadar does not distribute Ghostery's data: ghostery/trackerdb is
    CC-BY-NC-SA-4.0, incompatible with MIT, and the path points at a copy the
    operator obtained themselves.
    """
    if path is None:
        return None
    from cookieradar.trackerdb import TrackerDB

    return TrackerDB.from_directory(path)


def _print_external(out: Console, session) -> None:
    """Out of how many external hosts the counts were chosen, and how many got away.

    Without this line "9 trackers" has no denominator: an unrecognised host
    disappeared exactly like one never contacted. The count holds without a
    trackerdb too — with the 34 built-in domains alone — because the distinction
    does not come from a longer list but from deciding to measure it.
    """
    from cookieradar.scanner import summarise_external

    summary = summarise_external(session)
    if summary.hosts == 0:
        # Zero external hosts does not deserve a line: the rest of the report
        # says so already.
        return

    unknown = len(summary.unknown)
    # The unit is the host, and it has to be named: the line above counts the
    # *domains* of the built-in list, and on tim.it that is 5 domains against 10
    # hosts. Two different measurements of the same fact, which without the noun
    # read as an error.
    out.print(
        f"[dim]External hosts contacted: {summary.hosts} — "
        f"recognised {summary.identified}, unknown {unknown}[/dim]"
    )
    if summary.categories:
        parts = ", ".join(f"{escape(c)} {n}" for c, n in
                          sorted(summary.categories.items(), key=lambda kv: -kv[1]))
        out.print(f"[dim]  purposes: {parts}[/dim]")
    if summary.organizations:
        parts = ", ".join(f"{escape(o)} {n}" for o, n in
                          sorted(summary.organizations.items(), key=lambda kv: -kv[1])[:6])
        out.print(f"[dim]  companies: {parts}[/dim]")
    if summary.unknown:
        # Truncated, but the total stays: hiding how many there are would hide
        # the very measurement this line exists for.
        shown = ", ".join(escape(h) for h in summary.unknown[:8])
        more = f" and {unknown - 8} more" if unknown > 8 else ""
        out.print(f"[dim]  unknown ({unknown}): {shown}{more}[/dim]")


def _cookie_expiry(cookie: dict) -> str:
    expires = cookie.get("expires", -1)
    if expires is None or expires < 0:
        return "session"
    return datetime.fromtimestamp(expires, tz=UTC).strftime("%Y-%m-%d")


def _print_cookies(out: Console, cookies: list[dict]):
    table = Table(box=box.SIMPLE, show_header=True, header_style="dim")
    table.add_column("Cookie")
    table.add_column("Domain", style="dim")
    table.add_column("Expires", style="dim")
    for c in sorted(cookies, key=lambda c: (c.get("domain", ""), c.get("name", ""))):
        table.add_row(Text(c.get("name", "")), Text(c.get("domain", "")), Text(_cookie_expiry(c)))
    out.print(table)


def _session_errors(result) -> list:
    sessions = [result.pre_consent, result.post_accept, result.post_reject]
    return [s for s in sessions if s.error]


ACCEPT_NOT_APPLIED = "accept button not found: this session shows the page without consent"
REJECT_NOT_APPLIED = "reject button not found: this session is equivalent to pre-consent"

# What an empty table means when the consent step never ran. The page was still
# loaded, so something was measured — just not the thing the session is named
# after, which is the only thing a reader is looking at that table for.
NOTHING_ACCEPTED = "nothing was accepted, so nothing was measured after acceptance"
NOTHING_REJECTED = "nothing was rejected, so nothing was measured after rejection"
RELOAD_FAILED = "the page could not be reloaded after the refusal, so nothing was measured after it"


def _not_served(status: int | None) -> str:
    """What every table says when the site never answered with a page.

    An error page has no trackers, and printing that as a clean result is the
    same mistake as a tick under a rejection that never happened — one screen
    higher and for all three sessions at once.

    The wording names the edge rather than the browser, and that sentence exists
    because of a real wrong turn: on 2026-09-29 msi.com answered 403 here, the
    report said only "this is an error page", and the natural reading was that
    headless Chromium had been detected. It had not. `httpx` with no browser at
    all gets the identical 403 from that edge, with and without a Chrome
    User-Agent, so nothing about the browser was going to change it — and an hour
    could have gone into making Chromium look more human for no reason. The
    opposite has happened too, so which of the two it was is measured on each
    audit and said once, under the tables (`_who_was_refused`).
    """
    return f"the site answered HTTP {status}: this is an error page, not the site"


def _who_was_refused(plain: int | None) -> str:
    """Whether the edge refused this address or the browser, from what a request
    with no browser got (`check_refusal`).

    Both have happened. On msi.com on 2026-09-29 `httpx` got the same 403 as the
    browser: the address was refused, and making Chromium look more human would
    have been an hour for nothing. On 2026-12-20, on a public site behind Akamai,
    a plain request and Chromium with a window both got the site with 200 while
    headless Chromium got 403: there the browser was refused, and the report's
    old sentence, "no browser setting changes it", sent the reader the wrong way.
    """
    if plain is not None and plain < 400:
        return (f"The browser was refused, not this address: a request from here "
                f"with no browser got HTTP {plain}. The site's bot management turned "
                f"the headless browser away; try again with --no-headless.")
    if plain is not None:
        return (f"This address was refused, not the browser: a request from here "
                f"with no browser got HTTP {plain} too, so no browser setting changes "
                f"it. An audit needs access from an address the site allows.")
    return ("A request from here with no browser got no answer, so this report cannot "
            "tell whether the edge refused this address or the browser. If it was the "
            "browser, --no-headless may get through; if it was the address, an audit "
            "needs access from an address the site allows.")


def _challenged(challenge) -> str:
    """What every table says when a challenge stood in front of the site.

    Separate from `_not_served` on purpose. Both mean "the site was not seen" and
    they ask different things of whoever reads the report: a challenge can often be
    passed by running the scan with a visible browser (`--no-headless`), where an
    edge that refuses an address cannot.
    """
    return "a bot-management challenge answered instead of the site"


def _why_not_the_site(result) -> str | None:
    """The one note the tables carry, or None when the site really answered.

    Order matters: an error status is checked first because it is the stronger
    statement and the one an operator can act on differently. `bot_challenge`
    already declines to call a bare 4xx or 5xx a challenge, so the two cannot
    both fire — but reading the status first means that if they ever could, the
    report would not suggest changing the browser for a refused address.
    """
    unserved = not_served(result)
    if unserved:
        return _not_served_in(result.pre_consent, *unserved)
    challenge = bot_challenge(result)
    if challenge.seen:
        return _challenged(challenge)
    error = not_reached(result)
    return f"the site could not be reached: {error}" if error else None


def _not_served_in(session, where: str, status: int) -> str:
    """What this session's table says when a session — this one or another —
    got an error page instead of the site.

    The session that got it is told so in its own words; the others are told
    which session did, because a table of trackers measured on the site next to
    a verdict withheld for an error page needs the link spelled out. Measured on
    www.zalando.it, 2026-10-09: the post-reject session alone answered 403."""
    if session.status is not None and session.status >= 400:
        return _not_served(session.status)
    return (f"the site answered HTTP {status} in the {where} session: "
            f"no verdict rests on this one")


def _unique_domains(session) -> set[str]:
    return {t.domain for t in session.trackers}


def _what_was_measured(result) -> str:
    """The sessions that did happen, in the order they happened.

    Only those: naming a session that never ran would put a number next to it,
    and a number next to a session that did not take place is the thing this
    whole report is careful not to print.
    """
    if unreachable(result.pre_consent):
        # A session that never loaded measured nothing, not zero
        parts = ["none before consent (the page never loaded)"]
    else:
        parts = [f"{len(_unique_domains(result.pre_consent))} before consent"]
    if result.post_accept.consent_clicked:
        parts.append(f"{len(_unique_domains(result.post_accept))} after accepting")
    if result.post_reject.reload_failed and not result.post_reject.trackers:
        parts.append("none after rejecting (the page could not be reloaded)")
    elif result.post_reject.consent_clicked:
        parts.append(f"{len(_unique_domains(result.post_reject))} after rejecting")
    return ", ".join(parts)


def _print_consent_header(out: Console, label: str, style: str, session, not_applied: str):
    unique = len(_unique_domains(session))
    status = "" if session.consent_clicked else " NOT APPLIED"
    out.print(f"[bold {style}]{label}{status} ({unique} unique trackers)[/bold {style}]")
    if not session.consent_clicked:
        out.print(f"[yellow]⚠️  {not_applied}[/yellow]")


def _not_cited_line(violations: Violations) -> str:
    """The trackers loaded after the refusal and not cited, and why: the rule the
    report applies before any choice, after the refusal and narrower."""
    loaded = ", ".join(f"{domain} ({reason})" for domain, reason in sorted(violations.not_cited.items()))
    return (f"ℹ️  Loaded after rejection, not cited: {loaded} — a tag manager's library, or a ping "
            f"that says storage is denied, does not show that anything was stored on the device "
            f"or read from it.")


def _print_violations(out: Console, violations: Violations, indent: str):
    for d in sorted(violations.persistent):
        out.print(f"{indent}[red]→ {escape(d)}[/red] [dim](persists from pre-consent)[/dim]")
    for d in sorted(violations.new):
        out.print(f"{indent}[red]→ {escape(d)}[/red] [dim](new after rejection)[/dim]")


def _verdict(result) -> ExitCode:
    """The scanner's verdict as an exit code. Decided in `scanner.verdict`, not here."""
    return ExitCode(verdict(result).value)


def _render_report(out: Console, url: str, result, law=None):
    """Full report of the three sessions and the verdict, then the provisions
    applied when `law` (a law_checker result) is given."""
    out.print(f"\n[bold]📊 CookieRadar Report — {escape(url)}[/bold]")
    # Who made this file and when. A report is kept and forwarded; without
    # these two facts it cannot be placed in time or reproduced with the same
    # tool. The hour matters too: a site changes its banner during the day.
    out.print(
        f"[dim]Audited on {result.scanned_at.astimezone(UTC):%Y-%m-%d %H:%M} UTC "
        f"with CookieRadar {cookieradar.__version__}[/dim]"
        + ("" if result.user_agent else "\n")
    )
    if result.user_agent:
        # The browser the site was shown: a banner some platforms mount only for
        # one that does not say it is headless is part of what was measured.
        out.print(Text(f"User-Agent: {result.user_agent}\n", style="dim"))

    # Pre-consent
    pre = result.pre_consent
    out.print(f"[bold red]🔴 Session 1 — Pre-consent ({len(_unique_domains(pre))} unique trackers)[/bold red]")
    _print_session(
        out, "Pre-consent trackers", pre,
        _why_not_the_site(result),
    )

    # Post-accept
    post_acc = result.post_accept
    _print_consent_header(out, "🟡 Session 2 — Post-accept", "yellow", post_acc, ACCEPT_NOT_APPLIED)
    unserved = not_served(result)
    _print_session(
        out, "Post-accept trackers", post_acc,
        _not_served_in(post_acc, *unserved) if unserved
        else None if post_acc.consent_clicked else NOTHING_ACCEPTED,
    )

    # Post-reject
    post_rej = result.post_reject
    _print_consent_header(out, "🟢 Session 3 — Post-reject", "green", post_rej, REJECT_NOT_APPLIED)
    _print_session(
        out, "Post-reject trackers", post_rej,
        _not_served_in(post_rej, *unserved) if unserved
        else RELOAD_FAILED if post_rej.reload_failed
        else None if post_rej.consent_clicked else NOTHING_REJECTED,
    )

    # Summary
    violations = find_violations(result)
    outcome = _verdict(result)

    contacted = sorted({t.domain for t in result.pre_consent.trackers})
    if contacted and not stored_before_choice(result) and not _why_not_the_site(result):
        # Before the verdict, which is about other evidence. Reported, not cited:
        # Tag Manager loading, or Consent Mode's pings with storage denied, can be
        # lawful, and a request alone is not storage.
        out.print(Text(
            f"ℹ️  Contacted before any choice: {', '.join(contacted)} — not cited: a request "
            f"alone does not show that anything was stored on the device or read from it.",
            style="dim",
        ))

    challenge = bot_challenge(result)
    if unserved:
        where, status = unserved
        out.print(
            f"[bold red]⛔ NOT MEASURED — the site answered HTTP {status} in the "
            f"{where} session, so nothing above describes it[/bold red]"
        )
        out.print(
            "[red]   No trackers, no banner and no cookies on an error page are "
            "facts about the error page. This audit did not happen.[/red]"
        )
        # Said here and not in the tables, where a 60-column cell cuts it off and
        # repeats it three times. The distinction is what an operator acts on,
        # and it is measured, not assumed (`check_refusal`).
        out.print(f"[dim]   {escape(_who_was_refused(result.plain_status))}[/dim]")
    elif challenge.seen:
        out.print(
            "[bold red]⛔ NOT MEASURED — a bot-management challenge answered "
            "instead of the site[/bold red]"
        )
        out.print(f"[red]   {escape(challenge.describe())}[/red]")
        out.print(
            "[dim]   Nothing above describes the site: a challenge page has no "
            "trackers and no banner, which is also what a compliant site looks "
            "like. Unlike a refused address, this one is sometimes served to a "
            "visible browser — try again with --no-headless.[/dim]"
        )
    elif not_reached(result):
        out.print(
            "[bold red]⛔ NOT MEASURED — the site could not be reached in any "
            "session, so nothing above describes it[/bold red]"
        )
        out.print(f"[red]   {escape(not_reached(result) or '')}[/red]")
    elif outcome is ExitCode.UNVERIFIED and result.post_reject.consent_clicked:
        # The refusal was applied and nothing was cited after it, but a session
        # the verdict rests on never loaded, or the page after the refusal never
        # came: OK would vouch for what it missed.
        missed = next((s for s in (result.pre_consent, result.post_reject) if unreachable(s)), None)
        if missed is None:
            missed = result.post_reject
            out.print(
                "[bold yellow]⚠️  UNVERIFIED — the post-reject session could not reload the page "
                "after the refusal, so nothing was measured after it[/bold yellow]"
            )
        else:
            out.print(
                f"[bold yellow]⚠️  UNVERIFIED — the {missed.session} session never loaded, "
                "so this audit is incomplete[/bold yellow]"
            )
        out.print(f"[yellow]   {escape(missed.error or '')}[/yellow]")
        out.print(f"[yellow]   Trackers measured: {_what_was_measured(result)}.[/yellow]")
    elif outcome is ExitCode.UNVERIFIED:
        out.print(
            "[bold yellow]⚠️  UNVERIFIED — no refusal could be applied, so nothing "
            "was tested after one[/bold yellow]"
        )
        # Half the report is what could not be concluded. The other half is what
        # the visit did establish, and on the site that prompted this it was the
        # better half — nothing loaded before consent. Left to be inferred by
        # scrolling back, it reads either as nothing or, worse, as a pass.
        out.print(f"[yellow]   Trackers measured: {_what_was_measured(result)}.[/yellow]")
        out.print(
            "[yellow]   That is what this visit established, not a verdict on the "
            "site.[/yellow]"
        )
        from cookieradar.law_checker import refusal_not_offered

        if refusal_not_offered(result):
            # The banner was found and half of it worked. That is not the same
            # report as a banner nobody could locate, and it used to end in the
            # same two lines.
            out.print(
                "[bold red]   Accept was applied and no refusal control was found "
                "on the banner.[/bold red]"
            )
            out.print(
                "[red]   Refusing has to be offered for consent to be consent. "
                "Whether the control is absent or merely unfound, this audit "
                "cannot say — only that acceptance was reachable and refusal was "
                "not.[/red]"
            )
    elif outcome is ExitCode.VIOLATION:
        stored = stored_before_choice(result)
        if stored:
            out.print("[bold red]⚠️  VIOLATION — tracking data stored on the device before any "
                      "choice:[/bold red]")
            for item in stored:
                out.print(f"  [red]• {escape(item)}[/red]")
        # Only after a refusal that happened: with a cookie before any choice
        # the verdict is VIOLATION whether or not the reject button was found,
        # and session 3's trackers then describe a page where nothing was
        # refused (repubblica.it, 2026-11-17, a pay-to-refuse wall)
        if violations.all and result.post_reject.consent_clicked:
            out.print(f"[bold red]⚠️  VIOLATION — {len(violations.all)} tracker(s) loaded after "
                      f"rejection:[/bold red]")
            _print_violations(out, violations, "  ")
    elif violations.not_cited:
        # Something was loaded after the refusal, and none of it is cited: "no
        # trackers loaded" would be false, and the line below says what it was
        out.print("[bold green]✅ Nothing cited after rejection[/bold green]")
    else:
        out.print("[bold green]✅ No trackers loaded after rejection[/bold green]")
    if violations.not_cited and outcome in (ExitCode.OK, ExitCode.VIOLATION):
        out.print(Text(_not_cited_line(violations), style="dim"))

    if _session_errors(result):
        out.print("[yellow]⚠️  Result may be incomplete: some sessions reported errors[/yellow]")

    if law is not None:
        out.print()
        _print_law_check(law, out)


def _save_report(url: str, result, path: Path, law=None):
    """Write the report as HTML (.html/.htm) or plain text; raises OSError."""
    recorder = Console(file=io.StringIO(), record=True, width=120, force_terminal=True)
    _render_report(recorder, url, result, law)
    if path.suffix.lower() in (".html", ".htm"):
        recorder.save_html(str(path), code_format=_html_format(url))
    else:
        recorder.save_text(str(path))


# Rich's own export template with one addition, a <title>. Without it a browser
# tab, a bookmark and a mail client's attachment preview all show the file name,
# and ten reports open side by side are ten tabs called "report.html".
_HTML_FORMAT = """\
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>CookieRadar — {title}</title>
<style>
{{stylesheet}}
body {{{{
    color: {{foreground}};
    background-color: {{background}};
}}}}
</style>
</head>
<body>
    <pre style="font-family:Menlo,'DejaVu Sans Mono',consolas,'Courier New',monospace"><code \
style="font-family:inherit">{{code}}</code></pre>
</body>
</html>
"""


def _html_format(url: str) -> str:
    """The HTML page template for a report of `url`, titled with its host.

    The host and not the whole address: the title is read in a tab a few
    centimetres wide. HTML-escaped, since the address is whatever was typed."""
    title = urlparse(url).hostname or url
    return _HTML_FORMAT.format(title=html.escape(title, quote=True))


def _report_filename(url: str, used: set[str]) -> str:
    """Filesystem-safe, unique report name for a URL: https://a.com/b?x=1 → a.com_b_x_1.txt"""
    base = _SCHEME_URL.sub("", url)
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")[:100] or "report"
    name, n = base, 2
    # Compared without case: on Windows and macOS Example.com.txt and
    # example.com.txt are one file, and the second report overwrote the first.
    while name.casefold() in used:
        name, n = f"{base}-{n}", n + 1
    used.add(name.casefold())
    return f"{name}.txt"



def _law_check(subject, out=None, **context):
    """Run the law check; any failure is reported and never fails the command."""
    from cookieradar import law_checker

    try:
        return law_checker.check(subject, **context)
    except Exception as e:
        (out or console).print(f"[yellow]⚠️  Law check failed: {escape(str(e))}[/yellow]\n")
        return None


def _print_law_check(law, out=None) -> None:
    """Cite the provisions applied to the findings, with their SHA-256."""
    from cookieradar.law_checker import FINDING_TITLES, format_citation

    out = out or console
    if law is None or not (law.citations or law.notes):
        return

    out.print("[bold]⚖️  Provisions applied[/bold]")
    for status in law.acts:
        act = status.act
        name = escape(act.name)
        # Which source was tried, and whether it was unreachable or answered
        # without the text cited: "EUR-Lex unreachable" whatever happened was
        # how a reached page with a moved point used to be reported
        reason = escape(status.reason or "")
        if status.source == "verified":
            origin = escape(status.origin or act.source)
            out.print(f"[dim]{name}: verified against {origin} ({act.id_label} {escape(act.celex)})[/dim]")
        elif status.source == "cache":
            out.print(
                f"[yellow]{name}: {reason}, "
                "text from the cached copy, not re-verified[/yellow]"
            )
        else:
            # The missing SHA-256 below is the consequence of this line, and
            # the two used to sit apart: a reader who saw the gap went looking
            # for a bug in the hashing. There is no verified text to hash, and
            # printing one anyway would assert a verification never made.
            out.print(
                f"[yellow]{name}: {reason} and nothing cached, "
                "text not verifiable: the citations below have no SHA-256[/yellow]"
            )
        if act.note:
            out.print(f"[dim]  {escape(act.note)}[/dim]")
        if status.error:
            out.print(f"[dim]  {escape(status.error)}[/dim]")
    for provision, previous in law.changed.items():
        out.print(f"[yellow]⚠️  Il testo di {escape(provision)} è cambiato dall'ultimo audit[/yellow]")
        out.print(f"[dim]   precedente: {previous}[/dim]")
    for note in law.notes:
        out.print(f"[yellow]⚠️  {escape(note)}[/yellow]")

    out.print()
    finding = None
    for citation in law.citations:
        if citation.finding != finding:
            finding = citation.finding
            out.print(f"[bold]{escape(FINDING_TITLES[finding])}[/bold]")
            if law.evidence.get(finding):
                out.print(f"[dim]{escape(', '.join(law.evidence[finding]))}[/dim]")
        out.print(format_citation(citation), markup=False, highlight=False)
        out.print()


@app.command()
def audit(
    url: str = typer.Argument(..., help="URL to audit (e.g. https://tim.it)"),
    headless: bool = typer.Option(True, "--headless/--no-headless", help="Run browser headless"),
    output: Path = typer.Option(None, "--output", "-o", help="Save report to file (.html for HTML, text otherwise)"),
    trackers: Path = typer.Option(
        None, "--trackers",
        help="Percorso a una copia di ghostery/trackerdb (non distribuita: CC-BY-NC-SA)",
    ),
):
    """
    Audit a website for cookie compliance.
    Runs 3 sessions: pre-consent, post-accept, post-reject+reload.
    """
    from cookieradar.scanner import scan

    try:
        url = normalize_url(url)
    except ValueError as e:
        console.print(f"[red]❌ {escape(str(e))}[/red]")
        raise typer.Exit(ExitCode.ERROR) from None

    try:
        trackerdb = _load_trackers(trackers)
    except (ValueError, OSError) as e:
        # OSError too: a .eno that cannot be read escaped as a traceback, and
        # its exit status 1 reads as VIOLATION to a pipeline.
        console.print(f"[red]{escape(str(e))}[/red]")
        raise typer.Exit(ExitCode.ERROR) from None

    console.print(f"\n[dim]Auditing [bold]{escape(url)}[/bold]...[/dim]")
    if trackerdb is not None:
        # How large the database being used is. A report enriched from an old or
        # partial trackerdb looks exactly like one enriched from a good copy,
        # unless it says which it was.
        console.print(
            f"[dim]trackerdb: {trackerdb.trackers} tracker, "
            f"{trackerdb.domains} domains, "
            f"{trackerdb.organizations} organizations[/dim]"
        )

    try:
        with _status("[cyan]Running 3 browser sessions: pre-consent, post-accept, post-reject...[/cyan]"):
            result = asyncio.run(scan(url, headless=headless, trackers=trackerdb))
    except Exception as e:
        console.print(f"[red]❌ Error: {escape(str(e))}[/red]")
        raise typer.Exit(ExitCode.ERROR) from None

    law = _law_check(result)
    _render_report(console, url, result, law)
    codes = {_verdict(result)}

    if output:
        try:
            _save_report(url, result, output, law)
        except OSError as e:
            console.print(f"[red]❌ Cannot write report {escape(str(output))}: {escape(e.strerror or str(e))}[/red]")
            codes.add(ExitCode.ERROR)
        else:
            console.print(f"\n[dim]Report saved to {escape(str(output))}[/dim]")

    raise typer.Exit(_worst(codes))


@app.command()
def batch(
    file: str = typer.Argument(..., help="File with URLs to audit (one per line)"),
    output: Path = typer.Option(None, "--output", "-o", help="Save one text report per URL in this directory"),
):
    """
    Audit multiple URLs from a file.
    """
    from cookieradar.scanner import scan

    try:
        urls = _read_urls(file)
    except UnicodeDecodeError:
        console.print(f"[red]❌ Cannot read {escape(file)}: not valid UTF-8[/red]")
        raise typer.Exit(ExitCode.ERROR) from None
    except OSError as e:
        console.print(f"[red]❌ Cannot read {escape(file)}: {escape(e.strerror or str(e))}[/red]")
        raise typer.Exit(ExitCode.ERROR) from None

    if output:
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            console.print(f"[red]❌ Cannot create {escape(str(output))}: {escape(e.strerror or str(e))}[/red]")
            raise typer.Exit(ExitCode.ERROR) from None
    used_names: set[str] = set()
    codes: set[ExitCode] = set()

    console.print(f"\n[dim]Loaded {len(urls)} URLs from {escape(file)}[/dim]\n")

    for url in urls:
        try:
            url = normalize_url(url)
        except ValueError as e:
            console.print(f"[red]❌ {escape(url)}: {escape(str(e))}[/red]\n")
            codes.add(ExitCode.ERROR)
            continue
        console.print(f"[cyan]Auditing {escape(url)}...[/cyan]")
        try:
            result = asyncio.run(scan(url))
            pre = _unique_domains(result.pre_consent)
            rej = _unique_domains(result.post_reject)
            outcome = _verdict(result)
            codes.add(outcome)
            status = {
                ExitCode.OK: "✅ OK",
                ExitCode.VIOLATION: "🔴 VIOLATION",
                ExitCode.UNVERIFIED: "⚠️  UNVERIFIED",
                ExitCode.ERROR: "⛔ NOT MEASURED",
            }[outcome]
            # A site never seen gets no counts, as in `audit`: zero trackers on
            # an error page or a challenge are facts about that page.
            reason = _why_not_the_site(result)
            if reason:
                console.print(f"  {status}")
                console.print(f"    [yellow]{escape(reason)}[/yellow]")
            else:
                # A session that never loaded measured nothing, not zero; nor did
                # a refusal whose reload failed, unless it caught something first
                counts = [
                    f"{label}: not measured"
                    if unreachable(session) or (session.reload_failed and not count)
                    else f"{label}: {count} trackers"
                    for label, session, count in (("pre", result.pre_consent, len(pre)),
                                                  ("post-reject", result.post_reject, len(rej)))
                ]
                console.print(f"  {status} — {', '.join(counts)}")
                for item in stored_before_choice(result):
                    console.print(f"    [red]stored before any choice: {escape(item)}[/red]")
                if not result.post_reject.consent_clicked:
                    # Not "reject button not found" when there was no page to look
                    # on: the session's error below says why
                    if not unreachable(result.post_reject):
                        console.print(f"    [yellow]{REJECT_NOT_APPLIED}[/yellow]")
                else:
                    if result.post_reject.reload_failed:
                        console.print("    [yellow]the page could not be reloaded after the refusal: "
                                      "nothing was measured after it[/yellow]")
                    violations = find_violations(result)
                    _print_violations(console, violations, "    ")
                    if violations.not_cited:
                        console.print(Text(f"    {_not_cited_line(violations)}", style="dim"))
            for s in _session_errors(result):
                console.print(f"    [yellow]⚠️  {s.session}: {escape(s.error)}[/yellow]")
            if output:
                path = output / _report_filename(url, used_names)
                _save_report(url, result, path)
                console.print(f"    [dim]report: {escape(str(path))}[/dim]")
        except Exception as e:
            console.print(f"  [red]❌ Error: {escape(str(e))}[/red]")
            codes.add(ExitCode.ERROR)
        console.print()

    raise typer.Exit(_worst(codes))
