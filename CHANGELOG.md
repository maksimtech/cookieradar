# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses **CalVer, Apple style**: `YYYY.count[.fix]`, not SemVer.
`YYYY` is the generation, shared by the five Radar; the count belongs to each of
them and moves when its code moves; the third segment is for something urgent on
what has already shipped. The line above said `YYYY.MM.N` until 2026-09-29, which
no version in this file has ever matched — 40 is not a month, and
`tests/test_version_contract.py` has been enforcing the real form all along.

## [Unreleased]

### Fixed

- **A 403 to the browser is no longer always called a refusal of the address.**
  The report said the same thing about every error status: "a refusal at this status is the edge
  declining the request, not a browser check ... no browser setting changes it". That was measured
  once, on 2026-09-29, where a request with no browser got the same 403. On 2026-12-20 a public site
  behind Akamai answered 403 "Access Denied" to headless Chromium, while a plain request and
  Chromium with a window, from the same address, both got the site with 200: the browser had been
  refused, `--no-headless` gets through, and the report advised the opposite. When a session gets an
  error page, the scanner now makes one request with no browser and the browser's User-Agent
  (`check_refusal`, recorded as `plain_status`), and the report says which was refused from what
  that request got: the browser (try `--no-headless`), the address (no browser setting changes it),
  or, with no answer, that it cannot tell. Nothing extra is sent when every session got the site
  (`tests/test_refused_browser_or_address.py`). The request goes through Playwright's own HTTP
  client, not httpx, which stays with the law sources as the NIS2 document says, and that document
  now lists it among what the audited site receives.
- **Renovate moves the Scout binary's commit and tag with docker/scout-action, in the same pull
  request.** The github-actions manager updates only the `uses: docker/scout-action@<sha> # vX.Y.Z`
  line; the commit and tag that `.github/scripts/fetch_scout_binary.sh` is called with, one step
  before it in `docker-scout.yml`, stayed at 1.29.0, and `tests/test_scout_binary.py` failed the
  Actions pull request (#155, 2026-12-10, 1.29.0 to 1.30.0). A regex manager in
  `.github/renovate.json` reads the call as the same dependency, from the same GitHub tags, and a
  rule puts it in the "GitHub Actions" group (`tests/test_renovate_config.py`), as in mailradar
  (maksimtech/mailradar#231).
- **Flashtalking and Mouseflow are recognised trackers.** On a retail site audited on 2026-12-08,
  Flashtalking's ad server wrote `flashtalkingad1` on `.flashtalking.com` before any choice, kept
  for more than a year, and was contacted again after the refusal; the report showed the cookie
  and the host among the unknown ones, and cited only the other three cookies. `flashtalking.com`
  is on the list now, so its cookie counts as storage before any choice (Codice privacy art.
  122(1), ePrivacy art. 5(3)) and its requests after the refusal as a tracker loaded after it.
  `mouseflow.com`, a session recorder like Hotjar and Clarity, loaded on the same site after
  consent, is on it too. The README gave the list as 34 services: it is 36, and
  `tests/test_scanner.py` now reads the number from the README.
- **The Docker image installs the versions in `uv.lock`, with their hashes, as in apkradar
  (maksimtech/apkradar#178).** The Dockerfile resolved the ranges in `pyproject.toml` on the day
  of the build and pinned Playwright alone: the image published for 2026.49 carried 9 of its 20
  dependencies at another version than `uv.lock`, which holds them under the 14-day rule
  (measured on 2026-12-08), among them httpx 0.29.0 for 0.28.1 and pydantic 2.14.4 for 2.14.3.
  The build now runs `uv export --frozen --no-dev --no-emit-project` and installs that list with
  `pip install --require-hashes --only-binary :all:`, before Chromium as Playwright was, so the
  browser layers stay cached while only cookieradar's code changes; cookieradar goes in after
  them with `--no-deps`, and `pip check` stops the build if the lock does not satisfy it. uv
  0.13.9 comes from its own image, pinned to its digest, as a bind mount: it is in no layer of the
  image, and Renovate moves it after the same 14 days (`tests/test_docker_lock.py`).
  - **Playwright's own pin is gone.** The `playwright==` line, the Renovate regex manager that
    read it and the rule that grouped it with the lock described a version written twice; the
    lock is now the one place. `tests/test_docker_playwright.py` still requires a locked
    Playwright whose Node has the fixes of 2026-11-11.

### Security

- **SQLite FTS5 CVE-2026-159452 is accepted: only Chromium's key store uses the library.** Debian has no fix in
  trixie. The entry names no scanner, so it covers both Docker Scout and Trivy. Review by 2027-03-31.
- **22 accepted findings are deleted, because the image does not have the flaw.** 20 are krb5, fixed by Debian; the
  others are libxml2 CVE-2026-86139, whose code is not in Debian's 2.9.14, and Xvfb CVE-2023-5574, no longer installed.
- **59 accepted findings were reviewed and renewed to 2027-01-31.** 57 were measured again in the v2026.49 image and
  2 read again in the tests (`SECURITY-EXCEPTIONS.toml`).
- **Three new findings are accepted until 2027-01-31: a scan does not reach them.** They are NSS CVE-2026-149235,
  krb5 CVE-2026-144715 and glibc CVE-2026-146838. The krb5 CVE-2026-144713 entry now covers both scanners.
- **Five flaws of the Node in Playwright's driver are accepted until 2027-01-15: an audited site did not trigger them.**
  CVE-2026-143941, CVE-2026-143942, CVE-2026-143943, CVE-2026-143948 and the Critical CVE-2026-143945. 1.66.1 fixes them.
- **Two SQLite FTS5 alerts of 2026-12-19 are accepted: nothing in the image reaches FTS5.**
  CVE-2026-154739 and CVE-2026-154740 are heap overflows in SQLite's full-text search, and
  Debian has no fix in any suite. Unlike the base-image entries of 2026-12-17, the vulnerable
  library is installed. Measured in the `latest` image on amd64 and arm64, it is loaded by
  Python's `sqlite3` module, which nothing imports, by `liblastlog2`, and by NSS's key store in
  Chromium, whose SQL holds no FTS5 query. Review by 2027-01-31, with the other sqlite entries.
- **Four base-image alerts of 2026-12-17 are accepted: the code they are about is not in the
  image.** CVE-2026-151128 and CVE-2026-151129 are in Perl's Module::Load, which ships in
  `perl-modules-5.40`; the image has only `perl-base`. CVE-2026-91094 is in `dpkg-source`
  (`dpkg-dev`, `libdpkg-perl`), which unpacks source packages; the image has only `dpkg`.
  CVE-2026-119586 is in the SQLite shell (`sqlite3`); the image has only `libsqlite3-0`. Measured
  in the `latest` image, rebuilt from v2026.49 on 2026-12-17, on amd64 and arm64: none of those
  packages is installed and none of the vulnerable files exists. Debian has no fix for any of
  them in trixie. Review by 2027-01-31, with the other base-image entries.
- **Three krb5 alerts of 2026-12-17 are accepted: they are about the KDC and Kerberos logins this
  image does not have.** CVE-2026-137717 and CVE-2026-144714 are in the KDC (`krb5-kdc`), and
  CVE-2026-144713 in the `auth_to_local` rules of krb5.conf that a service accepting Kerberos
  logins applies. The image has only the client libraries, which Chromium needs through
  libcups2t64. Measured in the `latest` image on amd64 and arm64: `krb5-kdc` is not installed,
  no krb5kdc exists, and there is no krb5.conf. Review by 2027-01-31.
- **shadow CVE-2026-150246 needed no entry.** Docker Scout reported it on 2026-12-17 against
  Debian's `shadow` 1:4.17.4-2+deb13u1; Debian fixed it in 1:4.17.5-0+deb13u1 (DSA-6714-1),
  and the `v2026.49` and `latest` images were rebuilt from scratch the same day by a dispatch of
  the image workflow, and carry it on both architectures.
- **CVE-2026-148636 is accepted: the Perl module it is about is not in the image.** Docker Scout
  reported it on 2026-12-10 against Debian's `perl` 5.40.1-6+deb13u1; the flaw is in
  CPAN::Meta::YAML, which ships in `perl-modules-5.40` and `libcpan-meta-yaml-perl`, and the image
  has only `perl-base`. Measured in the `latest` image on amd64 and arm64 on 2026-12-11: neither
  package is installed and no `CPAN/Meta/YAML.pm` exists. Debian marks it no-dsa for trixie.
  Review by 2027-01-31, with the other base-image entries.
- **No scan makes Chromium call the system's expat.** Calls were recorded in real scans of pages with XML: there was not
  one. The ten expat entries now say so; three of the flaws are fixed upstream, but in no release yet.
- **glibc CVE-2026-84243 and CVE-2026-136270, and dbus CVE-2026-143951, needed no entry.** Docker
  Scout reported them on 2026-12-10; Debian fixed glibc in 2.41-12+deb13u6 (DSA-6693-1) and dbus
  in 1.16.6-0+deb13u1 (DSA-6692-1). The `v2026.49` and `latest` images were rebuilt on 2026-12-11
  by a dispatch of the image workflow and carry both fixes on both architectures.

- **The entries due on 2026-12-08 are deleted: the published image no longer has what they excused.** CVE-2026-109908
  (libfontenc1), CVE-2026-19499 (glibc `strfmon()`) and CVE-2026-5435 (glibc's resolver printing functions) were
  accepted against the image built for 2026.48. The image published for 2026.49 has no libfontenc1 and carries libc6
  2.41-12+deb13u5 on amd64 and arm64 (measured with `dpkg` in the pulled image), and the gate lists all three as no
  longer reported by Docker Scout. Left in place they would fail the gate from 2026-12-09 as past their review date.
- **The nine OpenSSL entries are deleted: the published image has DSA-6682-1.** CVE-2026-95691,
  CVE-2026-95692, CVE-2026-88823 and CVE-2026-107496 (advisory of 2026-11-10), CVE-2026-107493 and
  CVE-2026-124709 (2026-11-17), CVE-2026-84786, CVE-2026-121482 and CVE-2026-107494 (2026-11-24)
  were accepted against openssl 3.5.7-1~deb13u3 and 3.5.9-1~deb13u1, with review on 2026-12-15
  (maksimtech/apkradar#115). The image published for 2026.49 carries libssl3t64, openssl and
  openssl-provider-legacy 3.5.10-1~deb13u1 on amd64 and arm64 (measured with `dpkg` in the pulled
  image). Docker Scout closed its OpenSSL alerts by 2026-12-07T09:52Z and its analyses of the
  published image since then report none of them; Trivy closed CVE-2026-124709 and CVE-2026-107494
  at 2026-12-05T10:31Z. The gate run on the alerts of 2026-12-08 is clean without them.
- **The zlib entry is deleted: Debian fixed it in trixie.** CVE-2026-85091 (`gz_write()` after a
  failed `write()`) was accepted as open in every Debian suite, with review on 2026-12-31.
  DSA-6613-1 (2026-11-07) fixed it in trixie at 1:1.3.dfsg+really1.3.1-1+deb13u1, which the image
  published for 2026.49 carries on amd64 and arm64 (measured with `dpkg` in the pulled image); Docker
  Scout closed its alert on 2026-11-09 and the gate had listed the entry as settled since. The perl
  and sqlite entries stay: Debian still lists both as vulnerable in trixie (no-dsa), and Trivy still
  reports sqlite and CVE-2026-9538 in perl.

## [2026.49] - 2026-12-07

### Changed

- **The Pythons cookieradar promises follow Python's own release cycle, read as data, as in apkradar
  (maksimtech/apkradar#129).** The stable matrix, the `-dev` row, the classifiers and `requires-python` were typed
  by hand and checked only against each other.
  - **The data:** `tools/python_release_cycle.json` is a copy of Python's `release-cycle.json`,
    read on 2026-11-26. `python tools/python_cycle.py --refresh` renews it.
  - **The check against the real date** (`tests/test_python_cycle.py`): an event is due 14 days
    after it happens, moved out of a Patch Tuesday week. After that, the matrix, the classifiers,
    `requires-python` and the `-dev` row must follow it.
  - **The next two events:** 3.11's end of life (due 2027-10-18) and 3.16 final (due 2027-10-20).
  - **The image:** the Python it runs must still be supported.
- **The CHANGELOG no longer reports a review that has not happened.** The Security entries gave
  the date an accepted finding is looked at again in the past tense, as if the review were done;
  it is the deadline, the same date as `review_by` in `SECURITY-EXCEPTIONS.toml`. 8 phrases (3 of them in released sections, which are corrected too: a CHANGELOG is read long after its release)
  now read "Review by DATE", or "due for review by DATE". `tests/test_changelog_dates.py` holds it:
  no review dated after today in `[Unreleased]` or after its release in a released section, and
  every "review by" in `[Unreleased]` equal to the `review_by` of the CVE it names. Wrapped
  phrases are found too, and `today` is a parameter (#106, maksimtech/apkradar#130).
- **Renovate replaces Dependabot's version updates, as in apkradar.** `.github/dependabot.yml` and
  the test that held it, `tests/test_dependabot_config.py`, are removed. `.github/renovate.json` is
  apkradar's, less its exemption for the mailradar and cookieradar packages, which is apkradar's
  own:
  - one batch every Thursday, at any hour (`* * * * 4`, Europe/Rome), and releases taken only once
    they are 14 days old;
  - a known vulnerability is updated at once, any day;
  - minor, patch and digest updates merge on their own once the required checks pass, and a major
    waits for a person;
  - the Actions arrive as one pull request, kept pinned to a commit with its full version;
  - the lower bounds in `pyproject.toml` are raised by hand, and the Python of the image and of the
    matrix is not Renovate's to move.

  **Playwright moves in one pull request, in the Dockerfile and in `uv.lock` together.** The image
  installs `playwright==` at the version the lock holds (`tests/test_docker_playwright.py`), a line
  no Renovate manager reads. A regex `customManagers` entry reads it, and a package rule puts both
  updates in the same "Playwright" group, so the image and the lock cannot part.

  The 14-day rule is also in uv (`[tool.uv] exclude-newer = "14 days"`), because Renovate's wait does
  not reach the `uv lock --upgrade-package` it runs (apkradar#81). The lock written under it changes
  no version: playwright stays at 1.65.1, taken for the Node it bundles and 14 days old since
  2026-11-25. The required **Renovate gate** job (`tools/renovate_gate.py`) fails a Renovate pull
  request whose own statuses are not green, since GitHub's auto-merge waits only for required
  checks. Tests: `tests/test_renovate_config.py`, `tests/test_renovate_gate.py`,
  `tests/test_dependency_age.py`. Alignment to apkradar, step 4 (#89).

- **Every action is pinned to a commit, with its full version.** 19 uses in 11 workflows named moving
  refs (`@v4`, `@v5`, `@v7`, `@v8`, and `@release/v1` in the job that holds the PyPI token). The
  owners of those refs could change what these jobs run without a pull request here. Each is now
  pinned to the commit of a release tag, with the release beside it: codeql-action v4.39.3, CodSpeed
  v5.6.3, setup-buildx v4.4.1, build-push v7.4.0, setup-qemu v4.4.0, upload-artifact v7.0.2,
  gh-action-pypi-publish v1.14.3, sonarqube-scan-action v8.4.1. Every release is at least 14 days
  old, as Renovate's rule asks: this repository is not exempt from the wait, so codeql-action,
  CodSpeed and sonarqube-scan-action are a release behind what their refs pointed at on 2026-11-23.
  Each commit was checked against its tag. `tests/test_actions_pinned.py`, mailradar's, keeps it so.
- **Python 3.15 is supported, and 3.16 is the row allowed to fail.** 3.15.0 went final on 2026-10-09;
  it moves from the experimental `3.15-dev` row to the stable matrix and to the classifiers, and
  `3.16-dev` takes its place as the one row with `continue-on-error`, as in apkradar. Main's ruleset
  now requires each stable row, `Tests (Python 3.11)` … `Tests (Python 3.15)`, by name
  (`tests/test_ci_scripts.py`). On 3.15 every dependency installs from a published wheel; nothing is
  built from source but CookieRadar itself. The `3.16-dev` row is red today, as it may be: cffi
  2.1.1 has no 3.16 wheel and its source does not compile there, since python/cpython#158020 removed
  `Py_FileSystemDefaultEncoding` from the headers. The fix, python-cffi/cffi#287, is merged but not
  yet released.
- **Every job runs on ubuntu-26.04, CodSpeed's too.** The benchmarks stayed on ubuntu-24.04 when the
  other jobs moved on 2026-10-02, because CodSpeed's action failed on 26.04 with "Unsupported system".
  CodSpeed's runner and action v5.5.0 (2026-10-14) support it. `tests/test_runners.py`, as in
  apkradar, now fails if any job runs on another image or on `ubuntu-latest`, whose image changes on
  GitHub's schedule. A job that calls a reusable workflow has no runner of its own and is left out.
- **Every job has a time limit, so a hung job no longer holds a pull request for six hours.** No job
  but mutmut set `timeout-minutes`, and GitHub's default is 360 minutes; on a required check the pull
  request waited that long. Each limit is about three times the job's longest run in its last 40 (ten
  minutes at least): 50 for the tests, whose longest run took 16 minutes, 45 for the image built from
  local source, 35 for SonarCloud and the published image. Two jobs wait on purpose and get more than
  their runs suggest, so they still say what they were waiting for: Security Posture 35, past the
  20 minutes it waits for the scanners, and publishing 30, past the 15 minutes it waits for PyPI to
  show and install the new version (`tests/test_job_timeouts.py`, maksimtech/apkradar#113).

- **Docker Scout no longer fails on GitHub's anonymous rate limit, and runs a version this repository
  chose.** docker/scout-action downloads its ~190 MB binary from api.github.com without authentication,
  on the 60-an-hour budget of the runner's address, which GitHub-hosted runners share; when others have
  spent it the scan fails with "Unexpected HTTP response: 403" before looking at the image, and Security
  Posture after it is skipped. `.github/scripts/fetch_scout_binary.sh` now fetches the binary with the
  job's token first and puts it where the action uses a binary already in place, after checking that
  the release tag is the pinned commit and that the file has the SHA-256 GitHub publishes. The action
  itself was `docker/scout-action@v1`, a tag its owner moves: v1.30.0 since 2026-11-20, one day old. It
  is now pinned to the commit of v1.29.0, as in apkradar and mailradar (`tests/test_scout_binary.py`).
  Sources: [docker/scout-action#116](https://github.com/docker/scout-action/issues/116).

- **Coverage reaches this repository's Codecov project again.** The upload authenticated with a
  `CODECOV_TOKEN` secret, and Codecov files an upload under the project its token belongs to: the
  secret here held exeradar's token, so the coverage reports went to exeradar's project. The upload
  now uses OIDC (`use_oidc: true`, `id-token: write` on the test job): GitHub tells Codecov which
  repository the job runs in, and there is no secret left to mix up. The test that required the token
  now requires OIDC and forbids the secret (`tests/test_codecov_contract.py`). The action, on the
  moving `@v7`, is pinned to the commit of v7.1.1, as in apkradar and mailradar. Same as
  maksimtech/mailradar#135, tried on main there.

### Fixed

- **A nested Normattiva point no longer overwrites the point that holds it (#138).** Every
  `pointedList-rest-akn` at any depth in a paragraph was read as one of its points, so a list
  inside point `a)` whose first item is also `a)` was written over it: the cited `(1)(a)` would
  have carried the sub-point alone. Only the outermost lists are the paragraph's points now; a
  nested one stays in the text of its point. Latent: no recorded Normattiva page has nested lists.
- **A bot challenge in any of the three visits makes the run ERROR (#130).** `bot_challenge`
  read the pre-consent visit only, while `not_served` has read all three since zalando.it. A
  challenge served to the post-reject visit, with the other two normal, left the verdict
  UNVERIFIED and the audit citing "no refusal offered" (GDPR art. 4(11), ePrivacy art. 5(3))
  about a banner that was not on the page it saw; a 403 there gave ERROR. The challenged visit
  is now named in the report when it is not the first.
- **A law page whose charset is no text encoding is a fetch error (#136).** httpx keeps any
  charset `codecs.lookup` knows, and `base64`, `hex`, `rot13` and `zlib` are codecs but no text
  encodings: decoding the body with one raised `LookupError`, which nothing caught. A 200 with
  `Content-Type: text/html; charset=base64` skipped the EUR-Lex fallback and the cache, and no
  provision was cited. It is now a `LawFetchError` that names the charset, and the fallback and the
  cache apply as for any other fetch error.
- **Refusals and acceptances measured on 2026-11-27 are recognised (#97).** On sites whose
  refusal had a label no rule read, the refusal was never tested and the run ended UNVERIFIED.
  Each one was read off the page with the scanner's Chromium that day:
  - refusals: "Rifiuta i cookie non tecnici" (inps.it) and "Reject additional cookies" (gov.uk);
  - acceptances: "Accetta e chiudi" (giallozafferano.it, iubenda), "Accept additional cookies"
    (gov.uk) and "TILLAD ALLE" (dr.dk), so the post-accept session clicks them;
  - Google Funding Choices by its classes, `.fc-cta-do-not-consent` and `.fc-cta-consent`. The
    publisher picks the words: ilmeteo.it says "continua senza accettare", which a label already
    read, and elsewhere it is "Non acconsento", which none did.
  - "Reject non-essential cookies", also named in #97, was seen on no site that day and is not
    added: a label goes in with the site that uses it.
- **A reload after the refusal answered with an error page is not an OK verdict (#134).** Session 3
  clicks the refusal and reloads, and the reload's response was thrown away: the session kept the
  first load's 200. A reload that failed outright was already UNVERIFIED; one answered 403 or 503
  loaded no tracker and read as OK, "No trackers loaded after rejection", about an error page. The
  session's status is now the reloaded document's, so the error reaches `not_served` and the run
  ends ERROR, as it does when any load is answered with an error.
- **A consent banner inside an iframe is found, and its buttons are read (#96).** Sourcepoint
  renders its message in an iframe (theguardian.com and bbc.co.uk, 2026-11-27:
  `#sp_message_iframe_<n>`, "SP Consent Message"), and the scanner searched the page's main frame
  only. On theguardian.com it saw no banner, no refusal and no "Reject all and subscribe", and the
  run ended UNVERIFIED. The banner, the refusal, the acceptance, the close X and the paywall are now
  looked for in every frame, the main one first. The iframe itself counts as a banner, and the
  report names "Reject all and subscribe" without clicking it.
- **Normattiva's footnote references and omissis are not hashed as law text, and the law's own
  brackets are kept (#132).** Normattiva shows amended text as `((…))` in an `ins-akn` element,
  and uses the same element for `((57))`, a reference to a footnote, and `((...))`, where words
  were repealed. Every `((` and `))` was replaced by a space, and a `))` closing a nested reference
  ("lettera b))") went with them.
  CdC 21(1)(b) was hashed as "…sul prodotto; 57", and Codice privacy 122(1), behind the
  `pre_consent` finding, as "informato con... modalità semplificate....".
  The markers are now dropped and only Normattiva's brackets removed, on the page's tree. Each
  cached entry records the version of the normalisation (`normalisation`, 2), and an entry from
  before whose hash moved is replaced without "the text … changed since the last audit": the
  code moved it, not the law. Same change as maksimtech/apkradar#161.

### Security

- **One private reporting channel on GitHub, the same in every Radar (#128, maksimtech/apkradar#153).** GitHub's private vulnerability reporting is open on this repository since 2026-11-28, next to
  <security@maksimtech.com> with its GPG key, and `SECURITY.md` links it
  (`https://github.com/maksimtech/cookieradar/security/advisories/new`).
  Reports are acknowledged within 7 days, and a vulnerability is disclosed in coordination with the
  reporter, who is credited in the advisory and the CHANGELOG if they wish.
  `tests/test_security_policy.py`, the same in all six, holds the two channels, that line, and a
  report link that names this repository and no other.
- **expat CVE-2026-137992 is accepted, with no fix to take, and with what reaches it measured.**
  Docker Scout reported it on 2026-11-27 (alert #360), and Security Posture went red on `main`.
  libexpat through 2.11.0 spends quadratic CPU on repeated `ATTLIST` declarations in a document's
  internal DTD subset (availability only). Debian lists it as vulnerable in every suite, sid
  included (bug 1155562), and the upstream fix, merged on 2026-11-30, is in no release yet. In
  the image of 2026-11-18, Chromium's `chrome` and `chrome-headless-shell` link libexpat
  directly, while no Python package
  and none of cookieradar's code parses XML. Which inputs Chromium hands to libexpat was not
  traced, so the entry rests on the flaw and not on the reach: at worst, CPU spent in one scan's
  browser until the scan's own timeouts. Review by 2026-12-15, for the upstream fix.
- **expat CVE-2026-141595 and CVE-2026-141596 are accepted, with no fix to take.** Docker Scout
  reported both on 2026-12-05 (alerts #365 and #364), in the same run that read the entries
  below, so Security Posture stayed red. The first is quadratic CPU on many `#IMPLIED`
  attribute declarations, the second a crash when a caller suspends the parser inside a CDATA
  section of an entity. Both are unfixed in every Debian suite; upstream merged the fixes on
  2026-12-02 (libexpat#1535, #1545), in no release yet. Chromium links libexpat in the image, as
  for CVE-2026-137992. The entries name no scanner, so Trivy reporting them later does not turn
  the gate red again. Review by 2026-12-15, for the upstream release.
- **expat CVE-2026-137992 is accepted from Trivy too.** Trivy reported it on 2026-12-03 (alert
  #363), and Security Posture went red on `main` again. Its entry points to the Docker Scout one
  above, read again on 2026-12-05 in the same image. Review by 2026-12-15, for the upstream fix.
- **cups CVE-2026-34990 is accepted: the server it is in is not in the image.** Trivy reported it on
  2026-12-03 (alert #362). A local user coerces cupsd into handing over its `Authorization: Local`
  token and overwrites any file as root through a `file://` queue. The image has the client library
  alone, with no cupsd, no `/run/cups` and no print tools, and only Playwright's full `chrome`
  links it, not the headless shell a scan runs. Debian marks it no-dsa for trixie, fixed only in
  sid (2.4.17-1). Review by 2026-12-31.
- **A version from the dispatch form is checked to be a release tag before it is written, and before
  the Docker Hub login (#125, maksimtech/apkradar#151).** `docker.yml` wrote the input, `v` added,
  straight to the step outputs, after the login: a newline in it would have added outputs and image
  tags of its own in a job holding the credentials. It now refuses anything that is not a release
  tag before writing it, prints a refused value with `%q`, and runs before the login.
  `publish.yml` already read the version from the package. `tests/test_workflow_inputs.py`, the
  same in all six Radars, holds it; `test_nis2_evidence` reads the new form of the same v-prefixed
  tag.
- **The job PyPI trusts installs and runs nothing, as in the other five Radar.** `publish.yml`'s
  `build-and-publish` held `id-token: write` while it installed the newest `build` and `hatchling` of
  that minute, built in an isolated environment that fetched an unpinned hatchling again, and after
  the upload installed the release with all its runtime dependencies from PyPI. A package
  compromised like `agent-framework` on 2026-11-18, whose `.pth` file mints OIDC tokens at every
  Python start-up, could have published a release under this project's name from there
  (maksimtech/apkradar#135, #109). The workflow now has four jobs:
  - `build`, without the token: checks the tag against the version, installs the build tools with
    `pip install --require-hashes` from `.github/requirements-build.txt` (compiled with
    `uv pip compile --universal` under the 14-day rule, kept by Renovate's pip-compile manager),
    builds with `--no-isolation`, and uploads `dist/`;
  - `publish`, the only job with `id-token: write`: downloads `dist/` and uploads it with
    `pypa/gh-action-pypi-publish`, with no checkout, no Python and no command of its own;
  - `verify`, without the token: the wait for the index and the install check, unchanged;
  - `docker`, without the token: the image from the tag, after the upload, as before, with the
    version `build` checked.

  `publish`, `verify` and `docker` run on a `v*` tag only, so a dispatch from a branch is a dry run
  of the build that reaches neither PyPI nor Docker Hub. Before, a dispatch from a branch ran the
  whole job. `tests/test_publish_contract.py` holds the layout.
- **The nine OpenSSL entries record Debian's fix, and go with this release's image.** OpenSSL
  released 3.5.10 on 2026-12-01, and Debian shipped it to trixie-security on 2026-12-04 in
  DSA-6682-1 (3.5.10-1~deb13u1), which fixes every OpenSSL issue accepted here. The image built from
  main runs `apt-get upgrade` and has it, and Trivy, which reads that image, no longer reports them;
  Docker Scout reads the image published for 2026.48, built before the DSA. The image of this
  release is built from scratch, with no layer cache, so the entries fail the build as unused once
  it is out, and are deleted then. Their text now says so, instead of a release scheduled for
  2026-12-01 and no fixed Debian package.
- **CVE-2026-107494 (OpenSSL, QUIC) is accepted until Debian ships a fix.** Trivy reports it since
  2026-11-23 against openssl 3.5.9-1~deb13u1 in the image. The fix for CVE-2026-84784 (OpenSSL
  advisory of 2026-09-29, rated Low) was incomplete, and a malicious QUIC peer can still exhaust the
  QUIC stack's memory with retransmitted NEW_CONNECTION_ID frames. OpenSSL's advisory of 2026-11-24
  rates it Low and names 3.5.10 as the fix, which Debian shipped in DSA-6682-1 on 2026-12-04. It is
  not reachable here, as checked with `ldd` in the v2026.48 image:
  - the image's libssl is loaded only by Python's `_ssl`, apt and the `openssl` binary, and Python's
    ssl exposes no QUIC;
  - Chromium, which does speak QUIC, runs it on its own BoringSSL and links no OpenSSL;
  - Playwright's Node driver carries its own OpenSSL.

  The entry has no `source`, since Docker Scout reads the same package. Review by 2026-12-15, with the
  other OpenSSL entries (maksimtech/apkradar#134).
- **CVE-2026-124709 (OpenSSL, QUIC) stays accepted now that Trivy reports it too.** Debian moved trixie
  to openssl 3.5.9-1~deb13u1, which a fresh build installs, and Trivy reports the issue against it; the
  entry was written for Docker Scout alone, and Security Posture failed on #102. 3.5.9 does not fix it
  (3.5.10 does, in Debian's DSA-6682-1 of 2026-12-04), and it is still not reachable:
  Python's ssl exposes no QUIC, and Chromium carries its own BoringSSL. The entry now holds for any
  scanner. Review by 2026-12-15 with the other OpenSSL entries.

- **The image no longer carries the X server's font libraries, and CVE-2026-109908 with them.** On
  2026-11-20 Trivy reported it as high against libfontenc1 1:1.1.8-1+b2 (font file parsing), with no
  fix in trixie. Chromium does not link libfontenc or libXfont2; in the image only mkfontscale and
  fonttosfnt did, from xfonts-utils, which builds X font indexes and which nothing runs. They came with
  `playwright install-deps chromium`, like the X server removed in 2026.47, and leave with it:
  xfonts-scalable, xfonts-utils, libxfont2 and libfontenc1, four packages of 197. The eight Type1 faces
  xfonts-scalable added to fontconfig (Bitstream Charter, Courier 10 Pitch) go too; 42 fonts remain,
  and an audit takes no screenshot. dpkg removes them, not apt: if anything else comes to depend on
  them, the build fails instead of losing it (`tests/test_docker_xserver.py`).

- **CVE-2026-84786 (OpenSSL, DANE) is accepted until Debian ships a fix.** Docker Scout started
  reporting it on main on 2026-11-21 against the base image's openssl 3.5.7-1~deb13u3, and Security
  Posture failed. A DANE-enabled TLS client may dereference a NULL pointer on unusual certificate and
  TLSA records; OpenSSL's advisory of 2026-11-24 rates it Low, the fix is openssl/openssl#33634 in
  3.5.10, and Debian shipped it in DSA-6682-1 on 2026-12-04. It is not reachable here: Python's ssl
  exposes no DANE, cookieradar reads no
  TLSA record, and Chromium carries its own BoringSSL. Review by 2026-12-15 with the other OpenSSL
  entries (maksimtech/apkradar#116).

- **CVE-2026-109908 stays accepted for Docker Scout until this release is published.** Scout reads
  the image on Docker Hub, built for 2026.48 with libfontenc1 still in it; the image built from this
  source no longer has it, and Trivy, which reads that one, does not report it. The entry is due for review
  by 2026-12-08 and fails the build as unused once the new image is out.

- **Two glibc issues Debian has already fixed are accepted for Docker Scout until this release is
  published.** On 2026-11-21 Docker Scout reported CVE-2026-19499 (`strfmon()`) and CVE-2026-5435 (the
  deprecated resolver printing functions) as high against glibc 2.41-12+deb13u4 in the image published
  for 2026.48. Debian fixed both for trixie in 2.41-12+deb13u5, which the image built from this source
  has (`apt-get upgrade`), and Trivy, which reads that image, does not report them. Neither is reached:
  nothing formats money, and nothing prints a DNS record. The entries are due for review by 2026-12-08 and
  fail the build as unused once the new image is out (maksimtech/apkradar#121).

- **CVE-2026-121482 (OpenSSL, CRL distribution points) is accepted until Debian ships a fix.** Docker
  Scout reported it on 2026-11-21: a certificate with very many CRL distribution points, verified with
  CRL checking enabled, costs CPU time quadratic in their number (openssl/openssl#33546; rated Low by
  OpenSSL's advisory of 2026-11-24, fixed in 3.5.10 and in Debian's DSA-6682-1 of 2026-12-04). It is
  not reachable here: Python's ssl enables no CRL checking and
  cookieradar sets none, and Chromium carries its own BoringSSL. Review by 2026-12-15 with the other
  OpenSSL entries (maksimtech/apkradar#124).

## [2026.48] - 2026-11-18

### Changed

- **Two OpenSSL issues of 2026-11-17 are accepted until Debian ships 3.5.10.** On 2026-11-18 Docker
  Scout reported CVE-2026-107493 and CVE-2026-124709 as high against the same openssl, and Security
  Posture failed again. OpenSSL rates both Low and fixes them in 3.5.10; Debian lists trixie and sid
  as vulnerable, with no fix. Neither is reachable here: one needs an application passing its own
  stack to `PEM_X509_INFO_read_bio_ex()`, which OpenSSL and Python's ssl never do, the other a QUIC
  server. The advisory's third issue, CVE-2026-35190, is not reported by any scanner yet and has no
  entry, since an unused one fails the gate. Review by 2026-12-15 with the four of 2026-11-10 below.

- **Four OpenSSL issues of 2026-11-10 are accepted until Debian ships 3.5.10.** At the first scan of
  main on 2026-11-17 Docker Scout reported CVE-2026-95691, CVE-2026-95692, CVE-2026-88823 and
  CVE-2026-107496 as high against the base image's openssl 3.5.7-1~deb13u3, and Security Posture
  failed. OpenSSL rates all four Low and fixes them in 3.5.10; Debian has no trixie package with the
  fix yet. None is reachable here: they need the OpenSSL QUIC client, AES-GCM-SIV through EVP, or
  `CMS_encrypt()`, and Python's ssl exposes none of them, while the audited sites go through
  Chromium's own BoringSSL. The entries are due for review by 2026-12-15; the rebuild that brings the DSA
  will make them fail the gate as unused.

- **The 49 exceptions due on 2026-11-30 are reviewed.** Without the review, Security Posture would
  have failed on its own from 2026-12-01. Each entry was read again on 2026-11-17 against the Debian
  security tracker and archive, and against the image. 37 move on. libxml2, expat 2.9.0, krb5 and
  cups are still unfixed in trixie, or fixed only in sid, and move to 2026-12-31; acl, which is
  no-dsa and waits for a point release, moves to 2027-01-31. 12 go. Two expat CVEs were fixed by
  DSA-6566-1 and the image has the fix. harfbuzz is not affected in Debian. Four gnutls CVEs are
  rated unimportant by Debian, and one was rejected by its CNA. The four xorg-server entries cover
  packages the Dockerfile purges. krb5 CVE-2026-107778 stays: Docker Scout has been quiet on it
  since 2026-10-11, but the package has not changed. Run against the live alerts, the gate is green
  on 2026-11-17 and on 2026-12-01.

### Fixed

- **A citation is "verified" only when the reference it cites is in the text downloaded now.** The
  check looked at the article: with Cellar's page parsed and a point it cites, such as GDPR art.
  5(1)(a), missed by the parser, the reference fell back to the cache, old SHA-256 and date included,
  under "verified against Cellar"; with an empty cache the same label stood beside `SHA256: not
  available`. Every cited reference is now looked up in the text just parsed, and one that is missing
  makes the act a fetch failure: its citations come from the cache, labelled as such, or have no hash
  and say so. Ported from mailradar #103, as the five law modules below.

- **A failed download always reaches the EUR-Lex fallback and the cache.** Only `httpx.HTTPError` was
  a fetch failure. A 303 to `http://xn--/DOC_1` makes httpx raise `idna.core.IDNAError`, a
  `ValueError`, which skipped the fallback and ended the whole law check. `httpx.InvalidURL` and
  `ValueError` are now fetch failures too.

- **Redirects stay on the source's host.** Any `Location` was followed, so a text served by another
  host was labelled "verified against Cellar". Cellar may redirect only to publications.europa.eu,
  EUR-Lex only to eur-lex.europa.eu and Normattiva only to www.normattiva.it, on the default port; the
  http:// hop Cellar makes is still taken over HTTPS. The hosts in `docs/nis2-compliance.md` are now
  the only ones the law check can reach, and the document says so.

- **A page is read up to 32 MiB, and a fetch ends after 120 seconds.** The timeout bounded each read,
  not the whole, and nothing limited the size of the page. The body is now streamed, refused past
  `MAX_RESPONSE_BYTES` (32 MiB; the GDPR from Cellar is 823981 bytes) and abandoned past
  `FETCH_DEADLINE` (120 s, redirects included); either one is a fetch failure, so the fallbacks apply.

- **A change in the law is reported even when the cache cannot be written.** The comparison with the
  previous text was made by the save, so with a read-only cache a law whose text changed was cited
  without the warning, and an unchanged wording was dated to the day of the audit. The merge is now
  `law_cache.merge`, made before the save and kept whether the save succeeds or not.

- **Errors and status lines name the source that was tried.** A missing article always read "not
  found in the EUR-Lex page", for Normattiva and Cellar pages too, and the report's status line said
  "EUR-Lex unreachable" whatever had happened — for the GDPR, whose first source is Cellar, even when
  Cellar had answered. `LawFetchError` carries `source` and `reached`, `ActStatus` carries `tried`
  and `failure`, and the line says "GDPR: Cellar answered without the text cited" or "GDPR: Cellar
  and EUR-Lex unreachable".

- **A corrupt law cache is an empty one.** A deeply nested `law_cache.json` made `json.loads` raise
  `RecursionError`, and the whole law check failed. It is now read as an empty cache.

- **Normattiva's "-bis" paragraphs have a reference of their own.** Paragraph numbers were read as
  `\d+`, so paragraph 2-bis of art. 122 of the Codice privacy, and 3-bis and 4-bis of art. 21 of the
  Consumer Code, were part of the article's text and could not be cited; the later Latin numbers
  (-ter, -quater, ... -decies, -terdecies) are read too.

- **`audit` no longer lists trackers "loaded after rejection" when nothing was rejected.** With a
  tracking cookie stored before any choice the verdict is VIOLATION whether or not the reject button
  was found, and the report then printed "N tracker(s) loaded after rejection" for the trackers of a
  session in which the refusal was never applied: on www.repubblica.it on 2026-11-17, a pay-to-refuse
  wall, five of them. The list is now printed only when the refusal was clicked, as `batch` and the
  law check already did.

- **A site that never loaded is no longer reported as measured.** `verdict` ignored a session's error
  when there was no status: a navigation that failed outright (name not resolved, connection refused
  or reset, nothing before the timeout) left a session with no trackers and no cookie, which read as a
  clean one. On 2026-11-17 www.gnu.org's pre-consent session got `net::ERR_CONNECTION_RESET` while the
  other two loaded, and the verdict was OK; an unresolvable host exited with 2 and "reject button not
  found". A session with an error, no status and nothing from a document is now unreachable
  (`scanner.unreachable`). Every session unreachable is `⛔ NOT MEASURED`, exit 3, in `audit`, `batch`
  and the law check; session 1 or 3 unreachable is never OK, and UNVERIFIED says which session never
  loaded. The README's exit codes say so.

- **A close "×" that subscribes is no longer clicked as a refusal.** The close step ran before the
  check for a refusal sold with a subscription, and chose by selector alone. On www.ansa.it on
  2026-11-17 iubenda's `.iubenda-cs-close-btn` was labelled "Rifiuta e abbonati": it was clicked,
  Piano's checkout opened, and the session was measured as a refusal and cited. Every step that
  clicks now skips a control whose aria-label, text, value or title is a refusal sold with a
  subscription, and the English "Reject all and subscribe" (also "Reject", "Decline" or "Refuse" …
  "and subscribe") is recognised beside "Rifiuta e abbonati".

- **A tracker fired right after "Reject" is reported.** The post-reject session waited two seconds
  after the click and only then emptied its lists before the reload, so every request in those two
  seconds was thrown away — among them a tag that fires on the consent update whatever the choice,
  which is the misconfiguration the session exists to find. The lists are now cut where they stood
  when the refusal was clicked: what the page loaded before it still does not count, what the click
  set off does.

- **A tag manager's library and a Consent Mode ping with storage denied are no longer cited after a
  refusal.** Every tracker host contacted after "Reject" was a violation of GDPR art. 5(1)(a),
  ePrivacy art. 5(3), art. 7 and the Consumer Code, including the two kinds of request the README
  already called possibly lawful before any choice. On 2026-11-17, after a refusal that was clicked,
  www.köln.de loaded `gtm.js`, `gtag/js` and a GA4 collect with `gcs=G100`, and nothing else; it was
  a VIOLATION with four provisions cited. www.comune.milano.it loaded nine scripts from
  `assets.adobedtm.com` and no Adobe beacon. A domain whose every request after the refusal was a tag
  manager's library fetched as a script (Google Tag Manager, Adobe Launch, Tealium, TagCommander) or
  a Google ping with `gcs=G100` is now reported as "Loaded after rejection, not cited", with the
  reason, and is not cited — unless the session holds a tracking cookie by name or a cookie on that
  domain. Beacons, pixels and granted pings stay violations, and so does a domain with any other
  request: aranzulla.it's doubleclick.net and googlesyndication.com still are. `Violations` has a
  `not_cited` field; `scanner.not_cited_after_rejection` names them. The README says what the rule is.

- **A listed site's own cookies are not "tracking stored before any choice".** A cookie counted as
  tracking storage when its domain was on the tracker list, and linkedin.com is on it as a tracker of
  other sites: audited on its own domain, whose requests were already left out as first-party, its
  `bcookie` and `lang` made a VIOLATION citing art. 122(1) of the Codice privacy. A cookie now counts
  by its domain only when that domain is not the site's (`is_same_site` with the host the document
  came from, recorded as `SessionResult.host`); `_ga`, `_fbp` and the other names still count wherever
  they are set.

- **A refusal whose reload failed is no longer a clean session 3.** After the click, session 3
  reloads the page; a reload that failed with anything but a timeout (connection reset, aborted)
  ended the session with the first load's status and the click recorded, so it read as a measured
  one with nothing in it: verdict OK, exit 0, "No trackers loaded after rejection", on a test page
  that loads doubleclick.net on every load. Such a session is now `reload_failed`: never OK
  (UNVERIFIED, unless something was already caught after the click), and `audit`, `batch` and the law
  check say the page could not be reloaded after the refusal.

- **A release no longer goes red because the index answered the check before it had caught up.** After
  the upload, *Publish to PyPI* installs the new version into a fresh venv to prove it installs.
  That was a single `pip install`, given no retry on the ground that the job has one resolver.
  apkradar 2026.48 disproved it on 2026-11-16: the wait saw the version at 15:04:30 and the install
  three seconds later, on the same runner, was told it did not exist, on a release that was fine.
  The install now goes through `.github/scripts/install_from_pypi.sh`, which asks again (ten
  attempts, 30 s apart) until it succeeds or names the version it could not install: the same
  script, and the same `tests/test_install_from_pypi.py`, in all six Radar. It installs the wheel
  only (`--only-binary :all:`), as apkradar and patchradar already did: the check is about the file
  that was uploaded, not a build of the sdist.

- **Security Posture gives no verdict on a failed Docker Scout scan.** It ran after every Scout run,
  failed ones included. On 2026-11-16 exeradar's Scout stopped on a 403 before scanning, and the
  gate went green on the previous scan's alerts. It now runs on a `workflow_run` only when the scan
  succeeded, as Scout itself does after the image workflow. Push, pull request, schedule and manual
  runs are unchanged.

- **Dependabot reads `uv.lock` for security updates.** patchradar's `uv.lock` held opentelemetry-api
  1.45.1 with a Dependabot alert on it from 2026-11-14, and no pull request came, because no entry
  of the configuration read `uv.lock`. A `uv` entry with `open-pull-requests-limit: 0` stops version
  updates for uv, so pip's remain the one weekly stream, and leaves security updates to arrive.

- **The documentation describes the release that is out, not 2026.44.** On 2026-11-16, with 2026.47.1
  published, the README showed `CookieRadar 2026.44` as the output of `--version` and
  `maksimtech/cookieradar:v2026.44` as the image tag: the form was checked, the number was not. Both
  now show the placeholder `YYYY.N`, which does not age, and `tests/test_version_contract.py` refuses a
  real number there; requiring the current version instead would stop `release.sh`, which runs the
  suite after the bump and before anyone could edit the README. `docs/nis2-compliance.md`, revision 2,
  describes the image `main` builds: `python:3.14-slim-trixie` with Playwright 1.65.1, whose Chromium
  is build 1254, Chromium 158.0.8127.18, read from `browsers.json` in the Playwright 1.65.1 wheel on
  PyPI; revision 1 still named Playwright 1.63.0 and build 1243, the image of 2026.44. `SECURITY.md`
  says that Docker Scout scans each newly published image and that Security Posture follows the scan,
  as they have since 2026-10-24.

## [2026.47.1] - 2026-11-15

### Changed

- **A change to the image earns a fix version, and only that.** A version ahead of the last tag needed a
  change under `cookieradar/`, so that no Radar gets a number for nothing. The Playwright fix under
  Security below is in the Dockerfile alone, and the rule refused the release that puts a fixed image on Docker Hub, where
  `latest` is what Docker Scout reads and what people pull. A change to the Dockerfile, what the image
  is built from, now earns the third segment, the one kept for something urgent on what has already
  shipped, and never an ordinary count. The package on PyPI is the same code as 2026.47.
  `tests/test_version_contract.py`.

### Security

- **Playwright 1.65.1, for the Node it carries.** Playwright's driver is a Node binary of its own, and
  on 2026-11-15 Docker Scout reported ten high CVEs against the Node 24.21.0 inside 1.63.0, in the image
  just published as 2026.47: three fixed in Node 24.22.1 (CVE-2026-105482, -105483, -106069) and seven
  in the security release of 2026-11-11, 24.22.3 and 26.13.1 (CVE-2026-123863, -123864, -123865,
  -123866, -123872, -123874, -126051). Read from the Linux wheels that day, 1.64.1 bundles Node 24.22.1
  and 1.65.0 bundles 26.13.0, released before the fixes; 1.65.1 is the first with 26.13.1. It is four
  days old, under the fourteen days a dependency waits here, and goes in because the version it replaces
  has the known vulnerabilities. Its Node 26 links libatomic.so.1, which the slim base lacks and which
  stopped the build on 2026-11-12, so the Dockerfile installs libatomic1 before `playwright
  install-deps`. pyee leaves the lock: Playwright no longer depends on it.
  `tests/test_docker_playwright.py` holds the floor and the order.

## [2026.47] - 2026-11-15

### Added

- **`scanner.verdict` and `scanner.Verdict`: the verdict as a public function.** It lived in
  `cli._verdict`, which a caller could not import, and APKRadar's `--full` decided it by itself,
  more narrowly: three of the four ways a site is not OK came out as compliant. The command line
  now uses the same function, and `Verdict`'s values are its exit codes.

### Changed

- **The image runs Python 3.14.** It was built on python:3.12-slim-trixie: 3.12 has had security fixes
  only since April 2025, and 3.13 joined it in October 2026. 3.14 gets bug fixes until October 2027 and
  security fixes until October 2030; 3.15, a month old, was too new for the wheels the image needs.
  exeradar and patchradar were already built on 3.14. `sbom.yml` resolves the Python environment of a
  release with the image's interpreter, so it moves to 3.14 too, and `tests/test_docker_python.py` keeps
  the two together. Measured on 2026-11-13 on the rebuilt image: the same audit of a local page, on 3.12
  and on 3.14, gives the same verdict, provisions and report.

- **pip leaves the image once cookieradar is installed.** The 3.14 base ships pip 26.2.2, and Trivy
  reported five high findings against the packages pip vendors: msgpack 1.1.2 (CVE-2026-114613,
  GHSA-6v7p-g79w-8964), urllib3 2.7.0 (CVE-2026-97687, -97689) and setuptools 70.3.0 (CVE-2025-47273).
  pip 26.3 still vendors that setuptools. Nothing in the image runs pip after the build, so the layer
  that installs cookieradar uninstalls it, and `sbom.yml` drops it from the venv the source SBOM
  describes, as `tests/test_nis2_evidence.py` already required of any package the image removes
  (`tests/test_docker_pip.py`).

- **Trivy's expat and libXi findings are recorded, measured in the rebuilt image.** On 2026-11-09
  Trivy began reporting four expat CVEs (CVE-2026-115506, -113351, -118370, -117610) and two libXi
  ones (CVE-2026-109089, -109090) in the Chromium dependencies, and Security Posture failed. Measured
  that day in the image rebuilt from v2026.46: Chromium declares the system libexpat directly, which
  the entries had not said (they named fontconfig and Mesa alone), so the expat entries rest on what
  each flaw takes rather than on its reach, and the two Debian has fixed elsewhere keep the short
  date, for the stable update to ask for. libXi comes in through the accessibility bridge only and
  its flaws need an X server, which headless Chromium never connects to.

- **The sqlite3 findings say what Debian decided, and Trivy's two new ones are recorded.** On
  2026-11-09 Trivy began reporting CVE-2026-119374 and CVE-2026-119379, which only Docker Scout had
  reported, and Security Posture failed on main. Both now have a Trivy entry beside the Scout one.
  The sqlite3 entries also said there was no fixed version anywhere and that they waited for Debian:
  Debian has since fixed the three CVEs in sid (3.54.1-1) and marked them no-dsa for trixie, so no
  trixie update will come. They stay accepted on the ground they already gave, that no code of the
  project reaches the flawed parts of SQLite, until 2026-12-31, when the question becomes a base
  image with a fixed sqlite3.

- **Dependabot proposes a release once it is 14 days old, and actions arrive as one pull request.**
  The Radar take a dependency at least 14 days after its release unless a known vulnerability makes the
  older version the risk; without a cooldown Dependabot opened twelve pull requests across the Radar on
  2026-10-29 and 2026-11-02 for releases two to thirteen days old. `.github/dependabot.yml` now sets a
  14-day cooldown on every ecosystem — Dependabot's security updates are not subject to it — and groups
  the GitHub Actions updates into one weekly pull request. `tests/test_dependabot_config.py` holds both.

- **Trivy scans the image a pull request builds; Snyk is gone.** As in maksimtech/apkradar#54: of what
  `snyk.yml` ran, only the container scan worked. Snyk Open Source stopped on `SNYK-OS-PYTHON-0013`
  ("Missing required packages") here too, so its check on new dependency issues let everything through;
  Snyk Code repeated CodeQL, Bandit and SonarCloud; and the free plan's monthly test quota, shared by the
  Radar, was spent. `trivy.yml` now builds the image and scans it before merge, with no token and no
  quota. The Snyk-sourced entries left `SECURITY-EXCEPTIONS.toml`, their reasons moving into the entries
  of the scanners that still report the same CVEs; `tests/test_trivy_workflow.py` holds the image scan,
  and `tests/test_workflow_set.py` keeps `snyk.yml` retired.
  Its first run reported the nine base-image CVEs the other Radar record (util-linux ×4, ncurses,
  systemd, perl, sqlite3, acl), to wait for Debian, and seventeen in Chromium's and the virtual
  display's dependencies: libxml2 ×8 (CVE-2026-6653 critical), cups ×2, the X.Org server behind Xvfb ×5,
  libX11 and libXrender. Each entry says, measured in the published image, why it is not reached: Chromium
  does not link libxml2, the image has the cups client library and no print server, Xvfb is never
  started and headless Chromium talks to no X server. The fix-elsewhere ones keep a short review date
  and the Debian bug to ask on. The Snyk entries' reasons moved to the Docker Scout and Trivy entries of
  the same CVEs; expat CVE-2026-115506, which only Snyk reported, is noted in the header. With them, the
  three sqlite3 CVEs Docker Scout raised on `main` on 2026-11-02, which had turned Security Posture red.

- **The author address published on PyPI is the project alias, github@maksimtech.com.** It was a
  personal mailbox, which PyPI shows to anyone and bulk senders harvest: on 2026-10-31 a cold "patch
  offer" from a mass-mailing account reached it. Releases already published keep the old address;
  the next one carries the alias. `tests/test_package_metadata.py` keeps it that way.

### Fixed

- **Security Posture reads every page of alerts.** The code scanning API returns at most a hundred alerts
  per call, and the gate read one page of each list. On 2026-11-13 #68 had 123 open alerts on its ref and
  main had 142: three exceptions whose findings sat past the hundredth read as matching nothing, and the
  gate failed on a product whose every alert was explained. Read the other way, an unexplained alert past
  the hundredth would not have been seen at all. Each of the four reads now goes through
  `gh api --paginate --slurp` and joins the pages; a failed read still fails, so an unreadable list is not
  taken for an empty one. `tests/test_security_posture_workflow.py` runs the step's own function against a
  stand-in `gh` that answers in two pages. Run against the real API on #68: 123 alerts read, verdict ok.

- **The image builds again: it installs the Playwright that uv.lock resolves.** The Dockerfile installed
  `playwright>=1.40.0`, so each build took the newest release on PyPI. On 2026-11-12 that was 1.65.1,
  published the day before, whose Node driver needs `libatomic.so.1`: python:3.12-slim-trixie does not
  ship it, `playwright install-deps chromium` stopped with exit code 127, and Trivy and Security Posture
  failed on main with no image to scan. The build of 2026-11-09, on the same base image digest, had
  taken 1.64.1. The image now installs `playwright==1.63.0`, the version uv.lock resolves, and
  `tests/test_docker_playwright.py` fails when a lock update leaves the Dockerfile behind.
  `docs/nis2-compliance.md` said the image resolves every dependency at build time; it now names
  Playwright as the exception.

- **Docker Scout no longer fails on its own base-image advice.** From 2026-10-24 every run of
  `docker-scout.yml` failed and GitHub mailed it on each push to main: the CVE scan worked, then the scout
  CLI crashed in the `recommendations` part (nil pointer in `recommendations/markdown.go`) on images built
  on python:3.12-slim-trixie. The scan is now a step of its own that writes the SARIF and fails the job if it
  fails; the recommendations are a second step with `continue-on-error`. `tests/test_scout_steps.py`
  holds the two apart. Same change as maksimtech/mailradar#76.

- **Docker Scout scans the image as soon as it is published, and Security Posture reads that scan.**
  The scan reads `latest` from Docker Hub but ran only on a push to main, weekly or by hand: after the
  certifi release the gate stayed red on the replaced image until both were dispatched by hand.
  `docker-scout.yml` now follows the image workflow (`workflow_run`, successful runs only) and
  `security-posture.yml` follows the scan. `docs/nis2-compliance.md` now says so, and `tests/test_scan_after_publish.py`
  holds them together.

### Security

- **The image no longer carries an X server.** `playwright install-deps chromium` installs xvfb and
  xserver-common for headed browsers without a display; nothing in the image starts one, and nothing
  else installed depends on either (measured 2026-11-13). The first image scanned since the build broke
  brought six X.Org Server CVEs against them (CVE-2026-109091, -109092, -109093, -109095, -109096,
  -109903), fixed in sid and open in trixie. Both packages are now purged in the same layer, and only
  they: `--auto-remove` would also take Mesa and libvulkan, which Chromium may load. The five older
  X.Org findings accepted in SECURITY-EXCEPTIONS.toml close with them. `--no-headless` has no display
  in the container. `tests/test_docker_xserver.py` keeps both packages out.

- **Fourteen MIT krb5 CVEs are recorded in SECURITY-EXCEPTIONS.toml.** MIT's announcement of
  2026-11-09 (fixed in krb5 1.22.3) has no fix in Debian, sid included (bug 1153598). Measured
  2026-11-13: krb5 comes in through libcups, which chrome-headless-shell does not declare; it names
  libgssapi_krb5 only to answer an HTTP Negotiate challenge, with no krb5.conf and no credential cache in
  the image. Three of the CVEs are in libgssrpc, which is not installed (this line said two until the
  Docker Scout entries below were written). Reviewed by 2026-11-30.

- **Docker Scout's reports of the krb5 CVEs are recorded too.** Once #67 reached main, Security Posture
  failed there on six krb5 CVEs that Docker Scout reports on the published image, at the same version:
  five with a Trivy entry, and CVE-2026-112314, which Scout alone reports, from the same MIT
  denial-of-service group. Same reasons and the same review date. Checked against all 142 open alerts on
  main, read page by page, which the gate itself reads only the first hundred of.

- **The harfbuzz exception also covers Docker Scout's report of the same flaw** (CVE-2026-113679),
  which appeared once the 2026.46 image was published; same reasons as SNYK-DEBIAN13-HARFBUZZ-21663516.

## [2026.46] - 2026-10-23

### Security

- **certifi 2026.10.19** in `uv.lock`, from 2026.7.22. The older bundle trusts emSign root CAs whose
  intermediate CA keys were compromised (GHSA-6q48-6c7w-9gw2, critical, published 2026-10-20);
  2026.10.19 is the release the advisory names as fixed. The Security Posture gate stopped every pull
  request on it.
- **expat CVE-2026-115506 accepted in `SECURITY-EXCEPTIONS.toml`** (SNYK-DEBIAN13-EXPAT-21479164,
  reported on 2026-10-23, review by 2026-11-30). A denial of service through entity amplification,
  unfixed in Debian and upstream; in the image the system libexpat1 only reads fontconfig's and Mesa's
  own files, and cookieradar parses no XML.
- **harfbuzz CVE-2026-113679 accepted in `SECURITY-EXCEPTIONS.toml`** (SNYK-DEBIAN13-HARFBUZZ-21663516,
  reported on 2026-10-24, review by 2026-11-30). The flaw is in HarfBuzz's experimental WebAssembly
  shaper, which Debian does not build: the `wasm` option is disabled in 10.2.0 and libharfbuzz0b has no
  WAMR runtime among its dependencies.

### Fixed

- **A verified text names the source it came from.** EU acts are downloaded from Cellar
  (publications.europa.eu), with EUR-Lex only as the fallback, but the report said "verified against
  EUR-Lex" whichever answered (open item of the 2026-10-17 audit). It now says Cellar, EUR-Lex or
  Normattiva, as the case was; `law_checker.check` takes an optional HTTP client, so the path is tested
  on recorded answers. `law_fetcher` stays the only module that imports httpx at run time
  (`test_nis2_evidence` now tells a type-checking import from a real one).

## [2026.45] - 2026-10-17

### Added

- **`docs/nis2-compliance.md`: the answers to the seven questions a customer subject to NIS2
  asks a software supplier, with only what the repository can back.** Written in Italian, for
  customers under d.lgs. 138/2024. Where the answer is "no" it says no: there is no penetration
  test, no second reviewer, no access control because a CLI has no users, and the maintainer
  can bypass the branch rules. It says what leaves the machine: the audited page and every
  third party it loads, three times, from the operator's own address; the CELEX number of a
  cited act to publications.europa.eu (eur-lex.europa.eu as the fallback) and the article of
  the Consumer Code to Normattiva, only when `audit` cites a provision. It says what Chromium
  runs without (its sandbox, as Playwright starts it) and what was measured of its own traffic
  on 2026-10-11: nothing but the page. `tests/test_nis2_evidence.py` compares the hosts in the
  document with those named in the modules that import httpx or Playwright, and holds the
  cache, the report, the browser state, the image user, the release files and the scanners to
  what the document says; it refuses "NIS2-ready", "no data sent to third parties" and similar
  claims anywhere in it, in `SECURITY.md` or in the README.
- **Every release carries SBOMs and dated scans** (`.github/workflows/sbom.yml`): CycloneDX 1.5
  of the image, Debian packages included (Syft), and of the Python environment
  (cyclonedx-py), plus Trivy reports of the image and of the repository at the tag, and a
  note saying which commit and image digest they describe and that a CVE scan is not a
  penetration test. It runs after "Publish to PyPI" has pushed the image of the tag, and on
  demand for a release that is already out.
- **`SECURITY.md` says how vulnerabilities are found, how fast they are answered, how
  customers are told and how to roll back.** A fix ships with the next release; for CVSS 9.0
  or more, customers who gave a security contact hear within 48 hours. The paragraph on
  "Known Open CVEs", last reviewed on 2026-09-10, is gone: it blamed Debian Bookworm, and the
  image has been built on Trixie since 2026-09-20; `SECURITY-EXCEPTIONS.toml` is where the accepted ones
  are, each with a review date.
- **`uv.lock`**, written with uv 0.12.18, and a Quality step that fails when it falls behind
  `pyproject.toml`.

### Fixed

- **Tracking stored before any choice never reached the verdict.** The verdict read the session
  after the refusal only, so a site that wrote Google Analytics' `_ga` before its banner was
  answered — repubblica.it on 2026-10-17, TCF string still empty — could end in exit 0. A tracking
  cookie present at the end of the pre-consent session (`_ga`, `_ga_<id>`, `_fbp`, `_gcl_au`, or
  any cookie of a known tracker's domain) is now a VIOLATION of its own, whatever the refusal did,
  with the same exit code, and the report cites art. 122(1) of the Codice privacy, fetched from
  Normattiva, with ePrivacy art. 5(3). A request to a tracker before any choice is listed and not
  cited: it does not by itself show anything stored on the device. `batch` says the cause too.
- **corriere.it's refusal with a subscription was not seen, because it is a link.** On 2026-10-17
  the wall (RCS's, in the page itself — not in an iframe, as the audit had recorded) offered
  "accetta e continua" and "preferenze" as buttons and "Rifiuta e abbonati" as an `<a href="#">`.
  The subscription label was looked for among buttons only, so the wall showed no refusal of any
  kind. Links are searched too; the report names the paid refusal and cites nothing.
- **Cookiebot was not recognised, and the report said there was no banner.** On cookiebot.com on
  2026-10-17 the dialog offered "Deny", "Customize", "Allow all" (in English, the scanner's
  locale; "Rifiuta" and "Accetta tutti" in Italian, with the same ids), and CookieRadar knew
  neither the labels nor the ids, while its banner selectors are case-sensitive and missed
  "CybotCookiebotDialog". Didomi's notice names none of the words the hint looks for. Cookiebot's
  ids and the labels measured that day ("Deny", "Allow all", corriere.it's "Accetta e continua")
  are known now, the hint ignores case and knows Didomi's prefix, and when it recognises nothing
  the note says no banner was *recognised* instead of claiming none was there.
- **A banner shown only to a browser that is not headless was never seen.** Headless Chromium
  announces "HeadlessChrome/<version>", and on subito.it on 2026-10-17 the Didomi notice was not
  mounted for it and was for "Chrome/<version>" from the same browser: the audit said
  UNVERIFIED, "no refusal could be applied", about a site that offers one. The sessions now
  announce the browser's own User-Agent as the build says it with a window, and the report
  states it. The test runs a real Chromium against the notice captured that day.
- **GDPR art. 4(11) was cited against banners that offer a refusal.** On aranzulla.it (iubenda)
  the refusal is the banner's "×", whose text says "Chiudi questa informativa per continuare
  senza accettare"; on repubblica.it it is "Rifiuta e abbonati". Both were reported on
  2026-10-17 as "Accept was applied and no refusal control was found", with art. 4(11) and
  ePrivacy art. 5(3) cited. The close "×" of iubenda, Didomi, OneTrust and Cookiebot is now
  tried after every explicit refusal, visible only — repubblica.it keeps one in the page with
  `display: none`. A refusal sold with a subscription is named in the report, not clicked, and
  cites nothing. And "no refusal" now also needs Accept to have been the one control on the
  banner, counted just before the click: with others beside it, none recognised, the note gives
  their number and cites nothing. The tests run a real Chromium against the two banners as
  captured that day, trimmed, ids and order kept.
- **The local HTTPS server of the law-fetch tests allowed any TLS version.** CodeQL raised a
  high `py/insecure-protocol` alert on it, which the new pull-request gate caught on #37. It now
  requires TLS 1.2 at least, and makes its certificate with `cryptography`, added to the `test`
  extra, instead of calling `openssl`, so the test can no longer skip itself.
- **On a pull request, Security Posture called live exceptions unused.** CodeQL reports only what
  the change introduces on a pull request ref, so when it reported anything, an exception for a
  finding still open on main in an untouched file matched nothing and failed the gate
  (cookieradar #37, 2026-10-12). main's open alerts now count as history the record may match,
  like the closed ones; blocking is still decided on the pull request's own alerts. Simulated on
  #37's real alerts: the false "unused" goes, the real new alert stays.
- **SonarCloud failed main on the coverage of new code** (78.6% against 80%) after the HTTPS-only
  law fetch: `fetch_html` without a client of its own and the redirect limit had no test. Both
  are now exercised against real servers on 127.0.0.1: a plain HTTP server that is never served
  in clear, and an HTTPS server, with a certificate made by `openssl` for the test, whose
  redirects loop until the limit stops them.
- **Security Posture judged every pull request by main's alerts.** It listed the alerts without
  a `ref`, so GitHub answered for main, and its wait compared the scanners' runs with the merge
  commit, which none of them carries: on mailradar #39 it waited two seconds. It now waits for
  the runs of the branch head, Bandit included, and reads the open alerts of `refs/pull/N/merge`;
  the closed ones come from that ref and from main, so an exception main holds as settled is not
  called unused on a ref with no history. Checked against a recent pull request of each Radar
  with the real tool: the same verdict as main in all six.
- **The texts of the law arrived in clear.** Cellar answers its https:// URL with a 303 to an
  http:// one (recorded on 2026-10-11 for the GDPR), and `fetch_html` followed it, so the act
  travelled without TLS and the SHA-256 printed beside a citation described bytes nothing had
  protected. Redirects are now followed by hand and a hop to http:// is taken over https://,
  which serves the same document byte for byte; if that fails, the fallback to EUR-Lex applies.
  Checked live: the GDPR came back whole over two HTTPS requests. The test replays Cellar's
  recorded 303.
- **The Saturday mutation run would have died on the NIS2 tests.** mutmut copies only the
  paths in `also_copy` into `mutants/`, and `tests/test_nis2_evidence.py` reads `docs/`, which
  was not among them. Listed now, with a test that reads, from its own source, every root
  path those tests use and checks that mutmut copies it.
- **The licence gate had never refused anything.** `pip-licenses --fail-on="GPL;AGPL;LGPL"`
  compares whole licence strings, and no package declares just "GPL": they declare "GNU
  Lesser General Public License v2 or later (LGPLv2+)" and the like. Measured on 2026-10-11
  with chardet 5.2.0 installed next to cookieradar: exit 0 without `--partial-match`, exit 1
  with it. The flag is there now; CookieRadar's own runtime dependencies pass it.

### Security

- **CVE-2026-88647 in gnutls28 recorded in `SECURITY-EXCEPTIONS.toml`.** A hostname \
  verification bypass with no fix in any Debian suite, found by the scan of the 2026.44 \
  image; same chain as the five gnutls/krb5 entries of 2026-10-09 (libcups2t64, not \
  loaded by the headless shell), due for review by 2026-11-30.
- **The gnutls28 and krb5 entries now say what was checked, not only what was read.** The \
  six gnutls CVEs of 2026-10-08 were reproduced with the public PoC certificates against \
  Debian's own packages (trixie 3.8.9-3+deb13u4, sid 3.8.13-1) and had no upstream issue \
  anywhere on 2026-10-10; CVE-2026-107778 in krb5 gained Debian bug 1150461, a no-dsa for \
  trixie and a fix on the upstream 1.22 branch the same day.
- **The six gnutls CVEs are now reported, not only recorded.** GnuTLS confidential issue \
  1965 and Debian bug 1150522 (src:gnutls28, found in 3.8.13-1 and 3.8.9-3+deb13u4), both \
  filed on 2026-10-10 with the reproduction transcripts; the exceptions name them.

### Changed

- **`SECURITY-EXCEPTIONS.toml`: the settled entries that stay now say why.** Docker Scout and Snyk
  stopped reporting the gcc-14 advisories (CVE-2026-102010 and CVE-2026-95619, and their Snyk ids)
  on 2026-10-07 and 2026-10-08, so the gate lists them as settled. `patchradar debian` on 2026-10-15
  still reports gcc-14 no-dsa in trixie at 14.2.0-19, with the fix only in sid, so the package is
  still unfixed and only the reporting changed. The same holds for CVE-2026-107778 in krb5, quiet
  since 2026-10-11 and still no-dsa with no fix in any suite (Debian bug 1150461). The entries are
  kept, and each now records when the scanner fell silent and what Debian said, as this file's
  CVE-2026-82560 entry already did. Deleting a flaw that is demonstrably present because a scanner
  fell silent is the one direction the file must not drift in.

- **The NIS2 document describes the branch rules as they are since 2026-10-12.** The ruleset on
  main lost the owner's bypass and requires a pull request for every change, the version bump
  included; the document said the maintainer could bypass the rules. A test holds the new
  wording and refuses the old.
- **`release.sh` falls back to a rebase merge** when the ruleset refuses a squash, as apkradar's
  does, and says to enable auto-merge when it cannot be turned on.
- **`release.sh` goes through a pull request.** main now takes pull requests only, the owner
  included, after a cloud session pushed straight to it with the owner's account. The script
  commits the bump on `release/vX` and pushes that branch only; with `gh` and a GitHub origin it
  opens the pull request with auto-merge, waits for the merge and tags the merge commit.
  `./release.sh --tag X` is that last step alone. The guarantees stay: nothing is committed when
  the suite fails, and the tag is made before anything is pushed. Ported from mailradar.

## [2026.44] - 2026-10-10

### Security

- **`CVE-2026-95210`, `CVE-2026-95209`, `CVE-2026-95184`, `CVE-2026-67693` (gnutls28) and
  `CVE-2026-107778` (krb5) recorded in `SECURITY-EXCEPTIONS.toml`.** Docker Scout opened
  the five against 2026.43 on 2026-10-09, one of them critical; `patchradar debian` the
  same day says open in trixie, no fix in any suite, no Debian bug, and the tracker still
  asks whether the four gnutls reports are valid. Neither library is in the base image:
  `playwright install-deps chromium` brings them in for libcups2t64, which is the only
  package depending on them. Measured in the published image, Playwright's full `chrome`
  links cups and so loads both; the `chrome-headless-shell` that cookieradar runs — the
  only mode that works in an image with no display — maps none of gnutls, krb5 or cups.
  No TLS here goes through gnutls (httpx uses OpenSSL via `_ssl`, Chromium its BoringSSL)
  and nothing uses Kerberos. Reviewed with the other Chromium dependencies by 2026-11-30.

### Fixed

- **The report says when it was made and by what.** The README calls it "evidence of
  what the site did on a given day", and the file saved on 2026-10-09 for
  www.repubblica.it carried no day: the only dates in it were the "Version of:" lines
  under the legal citations, which exist only when something is cited, and nothing
  named the CookieRadar that produced it. Every report now opens with
  `Audited on 2026-10-09 12:37 UTC with CookieRadar 2026.43`, and the HTML file has a
  `<title>` with the site's host — Rich's export template has none, so ten reports
  open side by side were ten tabs called `report.html`.

- **The law section no longer says "no cookie banner was found" under a report that
  says "Banner found".** Measured on 2026-10-09 on it.wikipedia.org, www.subito.it and
  www.muenchen.de: every session printed the tick, neither button was clicked, and the
  UNVERIFIED note denied the banner. Both lines came from one result. The heuristic
  cannot tell a Didomi notice from a footer link called "Dichiarazione sui cookie"
  (Wikipedia's match), and the note now says what it knows: something that looks like
  a banner was found, and no refusal control was recognised on it.

- **A page that never goes idle keeps its HTTP status.** `page.goto(wait_until=
  "networkidle")` returns the response only when the wait succeeds; when the page keeps
  the network busy it raises a timeout and the status, which had arrived in the first
  second, was lost with it. Measured on 2026-10-09: zalando.it answered 403 from its
  edge with a full page whose scripts never went quiet, so the status was None,
  `page_not_served` saw nothing wrong, and the audit said "0 trackers before consent,
  UNVERIFIED" about an error page it never had; enel.it and poste.it, served with 200
  and never idle, showed no status in any session. The status is now taken from the
  main document's response as it arrives, last hop of a redirect, and `goto` only
  confirms it. `tests/site/forbidden_busy.html`, served with 403 by the test server
  under `/forbidden/`, reproduces the zalando.it case.

- **TrustArc and Usercentrics refusals are clicked, and so are "Non accetto",
  "Continua senza accettare" and "Solo gli essenziali".** Measured on 2026-10-09:
  enel.it and poste.it (TrustArc) offer refusal in one click — `#truste-consent-required`
  "Continua senza accettare", whose banner says it leaves only technical cookies, and
  `#truste-consent-required2` "Non accetto" — and the audit clicked "Accetta", found no
  refusal, and reported *"Accept was applied and no refusal control was found"* with
  GDPR art. 4(11) cited against both. zalando.it (Usercentrics) renders its banner in a
  shadow root with no ids; the refusal is `[data-testid="uc-deny-all-button"]` "Solo gli
  essenziali". The three banners are in `tests/site/`, captured from the real pages
  that day, and the sessions now click the refusal on each and the acceptance on none.

- **An error page in any of the three sessions means NOT MEASURED.** `page_not_served`
  read the pre-consent status only. In the batch run of 2026-10-09 www.zalando.it got no
  response at all in the pre-consent session and the edge's 403 page in the post-reject
  one — with a Usercentrics banner over it and Google Tag Manager loading once "Solo gli
  essenziali" was clicked — and the verdict came out as *VIOLATION, 2 trackers new after
  rejection*, assembled from one session that saw nothing and one that saw an error page.
  The verdict rests on session 3; an error page there leaves it nothing to rest on. The
  report now names the session that got the error page, and the other sessions' tables
  say that no verdict rests on them.

### Changed

- **The test matrix runs on `3.15-dev` too, as an experimental row.** 3.15.0 final is
  due 2026-10-09 (PEP 790) and the dependencies the suite stands on already ship
  cp315 wheels; `actions/setup-python` resolves `3.15-dev` to the newest build, rc.3
  today and the final once it is out. The row is an `include` with
  `continue-on-error`, so it may fail without failing the run or the required
  `Tests` check; the classifiers still stop at 3.14 until 3.15 is final. patchradar
  has had the same row since 2026-08-20.

## [2026.43] - 2026-10-08

### Added

- **`CVE-2026-77214` recorded in `SECURITY-EXCEPTIONS.toml`.** Docker Scout and Snyk
  report the heap over-read in expat's `XML_ParseBuffer`; `patchradar debian` on
  2026-10-08 says fixed in sid only (`2.9.0-1`), open in trixie, bookworm and forky, no
  Debian bug yet. Recorded the way the other expat entries are, to be reviewed by
  2026-11-30, with who loads the system `libexpat1` in the image: fontconfig and Mesa,
  for their own configuration files. CPython's `pyexpat` carries its own copy, and
  cookieradar parses no XML.

- **The files the build is told to include are checked to be there.** apkradar lost its
  `LICENSE` out of the working tree on 2026-10-04 and the loss reached `main`: pyproject
  names the file, so `python -m build` failed with `License file does not exist: LICENSE`,
  and the PyPI publish and the image went down with it. cookieradar lost its own a few
  hours later, during a run of the suite. Neither suite noticed, because neither looked.

  What removes them is still not known, and these cases do not explain it. They stop it
  reaching a commit, which is the part that can be fixed without knowing.

  The expectation is read out of the declarations rather than written down as `LICENSE`,
  because the five Radar do not declare it the same way: patchradar states its licence as
  text and only its Dockerfile names the file, the other four name it in pyproject, and of
  those apkradar and mailradar do not copy it into the image. So two cases — every file
  pyproject names, and every path the Dockerfile copies — and between them each repository
  is covered, three of them twice.

  Checked by moving the file aside in all five: it fails where it should and passes where
  the declaration genuinely does not name it, and pointing pyproject at a file that is not
  there fails too.

### Fixed

- **Two defences in `release.sh` that the tests did not actually measure.** Found by
  mutating the script rather than by reading it.

  Replacing the existing-tag check's `fail` with an `echo` of the same words left every
  case green: the script carried on, bumped, **committed**, and only then did `git tag`
  refuse the tag that already existed. The release was still refused — one commit too
  late, which is the opposite of what the script promises, that a refusal leaves the
  version file modified and nothing else. The cases now check that it did not commit on
  its way to refusing.

  And `git push --atomic` was not measured at all; two separate pushes passed. With two
  pushes `main` arrives and the tag does not, so the repository carries a version bump
  that no release and no published artifact corresponds to — and the tag that would
  produce them cannot be pushed afterwards either, because the version it would be
  given is by then "already the current version". A `pre-receive` hook on the test
  remote now refuses tags, which is the way to make the second half fail on demand.

  Both mutations fail now, along with the three that already did.

- **The PyPI wait allows a margin once the index answers.** apkradar's Docker build
  failed on 2026-10-03 with `No matching distribution found` **fifteen seconds after**
  the wait had reported the version available — 16:31:21 against 16:31:36. The poll is
  not wrong and not enough: it establishes that the file is reachable from the runner,
  while the build container, multi-platform through buildx, resolves the index again
  and can reach an edge still serving the old one.

  This is not the `sleep 60` that stood in that step before polling and lost the race
  twice. That was a guess about how long publishing takes, made before knowing
  anything; this waits for the fact first and then allows a bounded margin for it to
  propagate, and says so in the log when it uses one.

  It narrows the window; it does not close it. What closes it is not asking the index
  during the build at all — which is what exeradar's Dockerfile already does, with
  `pip install /app/src`, and why exeradar has no wait script and did not hit this.
  cookieradar and patchradar are one word from that (`_SOURCE=local`); apkradar and
  mailradar would need the build argument added. That is the follow-up.

  Three cases hold the margin, and they were needed twice over. The two cases that
  already drove this script pass the retry interval as zero so they stay fast, and the
  new default made every success wait 45 seconds past their timeout — so the suite was
  red in all four repositories until those two were told to ask for no grace. Telling
  them that alone would have left the margin itself unmeasured, which is the shape of
  defect this script was written to fix in the first place. So: one case times a
  two-second grace and checks the log says why it waited, one checks that no grace
  waits for nothing and claims nothing, and one measures the *default* without the
  suite paying 45 seconds for it — started with no grace argument, the script must
  still be running three seconds after the index answered. All four ways of undoing
  the margin were checked against them: the default set to zero, the wait removed
  while the log still claims it, the log removed while the wait still happens, and the
  guard removed so zero waits anyway.

- **`batch` no longer crashes on a site it could not see.** The verdict was turned into
  a label through a table with no entry for ERROR, so a site answering 403, or a
  bot-management challenge answering 200, ended in `❌ Error: <ExitCode.ERROR: 3>`, and
  the report asked for with `-o` was never written. It now reads `⛔ NOT MEASURED` with
  the reason and no tracker counts — as `audit` already did — and the report is saved.

- **Auditing a site that is itself on the tracker list no longer finds it a tracker of
  itself.** `linkedin.com`, `facebook.com`, `bing.com`, `tiktok.com`: the site's own
  document was counted as the tracker `linkedin.com` in every session, so the verdict
  was always VIOLATION "persists from pre-consent". Requests to the audited site are
  first-party, which the README already put out of scope, and `trackers` is again the
  subset of `external` that its own comment says it is.

- **The accept selector `button[id*='agree']` no longer clicks "disagree".** A substring
  match: Didomi's `didomi-notice-disagree-button` sits next to its agree button, and
  the selectors are tried before the labels, so the post-accept session rejected and
  was recorded as accepted.

- **The site is the one the browser landed on, spelled as the browser spells it.** The
  host compared against every request came from the address typed: `müller.de` against
  requests to `xn--mller-kva.de`, or `example.com` against a redirect to `example.it`,
  and every resource of the site came out as an unknown external host. The typed host
  is now converted to IDNA, and the main frame's navigation — redirects included —
  decides the site, in Chromium's own spelling (which also covers `ß`, where Python's
  IDNA 2003 codec and Chromium disagree). Checked against real Chromium on local pages.

- **No provision is cited for a challenge page.** `notes_of` knew that an error page is
  not the site and did not know the same of a challenge served with 200, so the report
  said NOT MEASURED and, under the provisions, "no cookie banner was found". Both now get
  their own NOT MEASURED note, and `findings_of` draws no finding from either: a reject
  button on a page that is not the site no longer leads to citing a violation.

- **`normalize_url` refuses an address with no host.** `https://` passed, the browser
  refused to navigate, and an invalid address exited 2 (UNVERIFIED) instead of 3.

- **An unreadable `--trackers` database exits 3, not 1.** Only `ValueError` was caught,
  so a `.eno` that could not be read escaped as a traceback with exit status 1 — which
  a pipeline reads as VIOLATION.

- **`batch -o` report names no longer collide where the filesystem ignores case.**
  `Example.com.txt` and `example.com.txt` are one file on Windows and macOS, and the
  second report overwrote the first.

- **A trackerdb block left open is kept when another block follows it**, not only at the
  end of the file, as the parser's docstring already promised.

- **Shell scripts are checked out with LF everywhere** (`.gitattributes`). With
  `core.autocrlf=true` a Windows checkout wrote `release.sh` and `wait_for_pypi.sh` with
  CRLF, and bash stopped at `set: pipefail\r: invalid option name`.

- **`pytest`, as the README says to run it, no longer ends in three errors.** The
  benchmarks need the CodSpeed runner, which only `codspeed.yml` installs; without it
  they are now skipped with that reason. And `pyproject.toml` no longer sends the reader
  to `tests/test_benchmark_contract.py`, a file that never existed.

- **README:** `audit --trackers` is in the command reference, the version examples use
  the current scheme, and `batch`'s NOT MEASURED is described.

### Changed

- **The race with PyPI is closed rather than narrowed: the released image no longer asks
  the index.** `docker.yml` installed `cookieradar==<the new version>` from PyPI and
  polled the index first to make that work. The poll is not wrong and not enough: it runs
  on the runner, while the multi-platform build resolves the index again, per platform,
  from whichever edge answers — apkradar lost that race on 2026-10-03 **fifteen seconds
  after** its poll had succeeded. Nothing that waits can close it. Not asking does, so the
  image is built from the source the tag points at.

  `local` is also the branch `tests.yml` already builds on every run, with the smoke test
  behind it, so the release moves onto the better exercised of the two paths rather than
  onto an untried one. This repository is the only one of the five where that was already
  true; in the other four the only thing that built the image automatically was the
  workflow that publishes it.

  Two things follow. A dispatched rebuild now checks out the tag it was given: while the
  image installed that version from the index, where the job stood in the tree did not
  matter, and built from the checkout it decides what ships. And that the file on PyPI can
  be installed, which the old arrangement proved by accident, is now checked on purpose in
  `publish.yml` after the upload — where a slow index delays a check instead of failing a
  build that had nothing to do with it, and with no margin, because there is a single
  resolver there.

  Five mutations hold it, and all five fail: the image back on the index, the checkout off
  the tag, a wait returning before the build, the published file unchecked, and a margin
  where there is one resolver.

  Not included, and worth doing separately: neither branch of this Dockerfile passes
  `--only-binary :all:`, so a dependency without an aarch64 wheel would be compiled under
  QEMU. patchradar's `pypi` branch had that guarantee and keeping it was part of its move;
  here there is nothing to keep, and adding it is a change of its own.

- **The scanner no longer guards against a service-worker request it never receives.**
  `_is_main_document` caught the error that `request.frame` raises for a service
  worker's request, which has no frame. Playwright hands those to the context alone,
  never to `page.on("request")`, the scanner's only listener, and none is a navigation,
  so the check stopped before asking for the frame anyway. Measured with Playwright 1.63
  on Windows and Linux; an integration test with a fetching service worker, on real
  Chromium, keeps it so. The tests that #23 had written against mocks of the scanner,
  Playwright and the law fetcher run on real inputs now as well: local sites scanned by
  Chromium with the host resolver mapped to `127.0.0.1`.

- **`release.sh` runs the suite after the bump, and refuses before committing.**
  The version is written as the script's first act, so a suite run *before* a
  release cannot see what the bump breaks. Twice — apkradar 2026.42 on 2026-10-03
  and 2026.43 on 2026-10-04 — `test_the_readme_states_the_version_it_was_captured_with`
  failed in CI, on `main`, with the tag already pushed, and was fixed by hand after
  the fact.

  The gate sits between writing the version and committing it, not after: a refusal
  then leaves the version file modified and nothing else touched, which is what
  somebody needs to see, and `git checkout` undoes it. A gate after the commit would
  have to undo a commit, and undoing is worse than not doing. A repository with no
  `tests/` is not held up by a suite it does not have.

  Three cases hold it, and the first was checked against the script without the gate:
  a failing suite stops the release with nothing committed, tagged or pushed; a
  passing one lets it through; and no `tests/` is not a failure.


## [2026.42] - 2026-10-04

### Removed

- **`CVE-2026-84782` out of `SECURITY-EXCEPTIONS.toml`; `CVE-2026-82560` kept on
  purpose.** The openssl entry was never an acceptance — it said so — but a
  rebuild: `patchradar debian CVE-2026-84782` reports it resolved in trixie at
  `3.5.7-1~deb13u3`, which the Dockerfile's `apt-get upgrade` picks up at the next
  build. GitHub closed the alert at **2026-09-30T18:32:11Z**, this repository's
  republish, so the rebuild happened and the entry goes. Its return would mean the
  upgrade stopped taking, which is worth a build failing over.

  `CVE-2026-82560` stays, and not because its silence is shorter — it is longer.
  Docker Scout stopped reporting it at 2026-09-29T15:29:03Z, earlier and on its
  own, with nothing done to the image in between, while
  `patchradar debian CVE-2026-82560` on 2026-10-02 still reports perl no-dsa in
  trixie at `5.40.1-6+deb13u1`, no fix in any suite, Debian bug 1148455. perl-base
  is still installed and still unfixed; only the reporting changed, and Scout has
  already changed its mind about this exact id once — which is why the gate reads
  closed alerts at all.

  Checked by running `tools/security_exceptions.py` against this repository's live
  open and closed alerts rather than by inference: exit 0, with `CVE-2026-82560` the
  one settled entry it names. Twenty-four entries down to twenty-three. The same
  decision was taken in exeradar and apkradar the same day.


### Added

- **The gate reads FIRST's forecast on the CVEs it already holds.** EPSS is indexed
  by CVE, and `SECURITY-EXCEPTIONS.toml` is the one surface in this repository that
  holds CVE ids: Docker Scout names its alerts by CVE, so every accepted finding
  already has an id, a written reason and a review date. The forecast is what those
  records lacked — "no fix in any suite" accepted until December is comfortable at
  an EPSS of 0.1% and is something else at 40%.

  The forecast changes no verdict. The gate fails on a blocking alert with no entry
  and on an entry past its date, and on nothing else: `exit_code` takes the
  forecasts and ignores them, so the signature says they were available and did not
  decide anything. Only ids that *are* CVE ids are looked up —
  `SNYK-DEBIAN13-GCC14-20386241` is CVE-2026-95619 and says so in its description,
  and reading prose is guessing. A CVE FIRST does not score prints "not scored by
  FIRST" rather than 0.0%, which is a real reading at the floor of the scale; FIRST
  unreachable prints nothing and the report is the one this script produced before.

  The accepted findings are listed on a **passing** run, worst first, because that
  is where somebody decides whether to renew a review date and nothing else prompts
  it.

  Ported from patchradar with its nineteen tests; `tools/security_exceptions.py` is
  shared by copy across the five, and all four copies were byte-identical before
  this.

### Fixed

- **Mutation testing runs again: `also_copy` in `[tool.mutmut]`.** The Saturday
  run died in all five Radar on 2026-10-03, before a single mutant was tried, and
  the cause was the same one each time with a different victim — here, `tests/test_ci_scripts.py` could not read `Dockerfile`.

  mutmut copies `source_paths` into `mutants/` and runs the suite from there,
  adding only `tests/`, `test/`, `setup.cfg`, `pyproject.toml` and `uv.lock` of its
  own accord. So every test that imports from `tools/` or `scripts/`, or reads a
  file at the repository root, found nothing — and since the stats phase runs the
  suite rather than merely collecting it, one such test killed the whole run.

  The list was verified rather than guessed. mutmut 3.8 refuses to run on Windows,
  so the `mutants/` tree was rebuilt by hand from mutmut's own copy rules —
  `configuration.py:184` and `utils/file_utils.py:66` — and the suite run inside it
  until it passed: **584 passed, 22 skipped**.

  This is *not* the previous day's move to `ubuntu-26.04`: the failures are
  Python-level, inside a copied tree, and patchradar's instance dates from
  2026-09-26. The weekly cron is only what surfaced them all at once — the first
  firing since the tests that trip it were written.

- **The image Snyk scans has a fixed tag, so code scanning keeps one
  configuration for it.** It was built as `snyk-scan:${GITHUB_SHA}`, and Snyk
  Container writes its own automation id into the SARIF from the image reference it
  scanned — overriding the `category:` given to `upload-sarif`. So every commit
  minted a new code-scanning configuration that nothing could ever find again, and a
  pull request was told *"configurations present on refs/heads/main were not
  found"* and could no longer be shown which alerts it had introduced.

  Measured on 2026-10-02 in apkradar, which had reached **32** of them and whose
  pull request #16 could not be diffed. This repository shows one, because its image
  does not carry the extra target Snyk names the image in. The tag is the same in
  all five, so the fix is too: the defect is there whether or not it has surfaced.

- **`release.sh` would have refused the version this repository is on.** Its check
  read `YYYY.MM.N` and the scheme has been `YYYY.count[.fix]` since 2026-09-29, so
  the documented release path answered
  `Invalid version: 2026.41 (expected YYYY.MM.N)`. How that went unnoticed is that
  v2026.41 was tagged by hand on 2026-09-30 and the script was never run —
  patchradar's `scripts/bump_version.py` had the same defect in the same week, and
  neither was found by a test, because both tests asserted the old scheme too.

  The check now accepts a count with an optional fix, refuses a leading zero —
  2026.09.5 sorts *below* 2026.10 under PEP 440, and publishing it would be a
  downgrade PyPI never lets anybody take back — and refuses a middle segment of
  twelve or less on its own terms, saying that it reads as a month rather than
  calling the version malformed.

  `tests/test_release_script.py` gained the test that would have caught it: it
  reads the version out of `cookieradar/__init__.py` instead of a literal, so the
  next change of scheme fails there rather than at a release. Measured by mutation:
  the old check fails twelve of the nineteen cases.

### Changed

- **The CI runners are pinned to `ubuntu-26.04`, and the benchmarks job is pinned
  to `ubuntu-24.04` because CodSpeed cannot run on 26.04.** `ubuntu-latest` was
  Ubuntu 24.04 — read off a live run on 2026-10-02, image `ubuntu24/20260927.320` —
  and GitHub moves that label on its own schedule, so the choice was between finding
  out what breaks on a branch or finding out later on `main` at a moment nobody
  picked.

  Something did break, which is the whole value of having asked: `CodSpeedHQ/action`
  v5 fails on 26.04 with `##[error]Unsupported system`. `mode: simulation` was
  already set and the action was pinned, so it is the image and nothing else. Every
  one of the five Radar runs CodSpeed, so every one of them would have broken the
  same way the day the label moved by itself.

  That job is pinned to **24.04 rather than left on `ubuntu-latest`**: left there it
  keeps working right up to the day the label moves and then fails on `main`. 24.04
  is supported until April 2029, and a comment beside it says to try 26.04 again now
  and then, because nothing here will notice when CodSpeed adds support.

  The risk surface was measured before anything changed — no `apt-get` and no `sudo`
  in any workflow, Python from `actions/setup-python` at explicit versions, no
  `container:` or `services:` jobs — and the Docker path was checked on its own by
  dispatching `docker-build-check.yml` against the branch, which succeeded on image
  `ubuntu26/20260927.149`.

  What pinning costs: nothing bumps it for you. Dependabot updates action versions,
  not `runs-on`.

- **ruff now lints `tools/` as well, because it never did.** Every one of the five
  Radar lints its package and its tests and stops there, which left
  `tools/security_exceptions.py` outside the check — the script that refuses a build
  over an unexplained alert had never been seen by the linter that gates the build.
  Found on 2026-10-02 by running ruff over the whole tree by hand while working on
  something else, which is not a way of finding things that scales.

- **The Italian comments are in English**, in `Dockerfile`, `release.sh`,
  `scanner.py`, `cli.py` and two test files, together with the one line of Italian
  the CLI still printed — the trackerdb size, "domini" and "organizzazioni" in the
  middle of an English report.

## [2026.41] - 2026-09-29

### Added

- **Every external host contacted, not only the recognised ones**, and a reader
  for Ghostery's trackerdb format without shipping Ghostery's data.

- **A bot-management challenge is no longer audited as if it were the site.**
  2026.40.1 closed the honest refusal — a status of 4xx or 5xx. The other shape
  answers **200**: Cloudflare's "Just a moment…", AWS WAF's 202, DataDome's
  interstitial. The browser loads it like any document and finds no trackers and
  no banner, which is also what a compliant site looks like, so the strongest
  claim this tool makes was again available without having seen the site.

  The page's own identity decides — its title or its text — or a status that
  means "not the page you asked for". The verdict is ERROR, as for a page never
  served, and the report says to try `--no-headless`: a challenge is sometimes
  served to a visible browser, and a refused address never is.

  Two things it deliberately does not do. **A bot-management cookie is not a
  challenge**: `__cf_bm` is set on a large share of ordinary sites that serve
  their own pages perfectly well, so cookies and vendor hosts only corroborate a
  page that has already identified itself — reading them as proof would refuse to
  audit compliant sites and look like caution while losing coverage. And **a bare
  429 or 503 is not called a challenge**: both are above 400, so the existing
  check already says "this is not the site", which is all that is known. A 503
  that also says "Just a moment" is a challenge, and the text is what says so.

### Fixed

- **The report now says which kind of refusal it met.** msi.com answers 403 and
  the report said only "this is an error page, not the site" — true, and it left
  the cause to the reader, who read it as headless Chromium being detected.
  Measured on 2026-09-29: `httpx` with no browser at all gets the identical 403,
  with and without a current Chrome User-Agent, and
  `--disable-blink-features=AutomationControlled` changes nothing. That is an edge
  refusing a network address, and no browser setting will alter it.

  The verdict now says so, and says an audit needs access from an allowed address
  — printed once beneath the verdict rather than inside a 60-column table cell,
  which cut the sentence off and repeated it three times.

- The report stops changing language halfway: the external-host section was
  written in Italian while the rest of the output is English.

## [2026.40.1] - 2026-09-26

### Fixed

- **A page that was never served is no longer reported as a measurement.**
  canon.it answers 403 Access Denied from the Akamai edge — 364 bytes,
  identical with and without a browser User-Agent. The headless browser loads
  that like any other document, finds no trackers, no banner and one cookie,
  and the report said "Trackers measured: 0 before consent": the strongest
  claim this tool can make, assembled out of never having seen the site.

  `page.goto` returns the response and the scanner was discarding it. The
  status is kept now, and a pre-consent document that came back 4xx or 5xx
  means the audit did not happen. The verdict is ERROR rather than UNVERIFIED —
  UNVERIFIED means the site was seen and the refusal could not be exercised,
  and a gate treating it as "inconclusive but fine" would wave through
  something nobody audited. All three session tables say so instead of showing
  a clean result, and no provision is cited, because "no cookie banner was
  found" is a statement about a site and there is no site here to make it
  about.

  A status of None is left alone: the navigation produced no response at all,
  which is a timeout the session already reports as its own error.

## [2026.40] - 2026-09-26
### Changed

- **Baseline: the five Radar restart from a common number.** They had drifted to
  .32, .12, .11, .6 and .3 of the same generation, which left the shared part of
  the version meaning nothing at all. The highest count in the suite was taken,
  rounded up for headroom, and every Radar starts again from 2026.40 — a jump
  for most of them, and a number that means the same thing in all five.

  From here the count belongs to each Radar again, and something urgent gets a
  third segment on top: 2026.40.1 before 2026.41, the way a suite has always
  done it. 2026 is a settling year; from 2027 the count moves when the code
  moves.


### Fixed

- **`SessionResult.cookies` is typed `list[Cookie]`, not `list[dict]`.**
  Playwright's `context.cookies()` returns `Cookie`, a TypedDict, and the
  annotation named a different type. No behaviour changes — the values were
  always whatever Playwright returned — but anyone importing `SessionResult` and
  running a type checker was being told the wrong shape.

  It was invisible locally because mypy ran from an environment without
  playwright installed, where `ignore_missing_imports` makes its types `Any`, and
  `Any` satisfies everything. CI, which installs the project, was right.

- **A session that never took place is no longer reported as a clean one.**
  A site whose reject button is not found never gets a third session, and its
  empty tracker table said "✅ No trackers detected" — under the heading
  "Post-reject", three lines below the warning that no rejection had happened.
  Zero trackers after a refusal that never occurred is not a result. The table
  now says which of the two it is, and the summary names the sessions that did
  run: "0 before consent, 6 after accepting", followed by the sentence that it
  is what the visit established and not a verdict on the site.

- **A banner that accepts and offers no way to refuse is now a finding.**
  Until now it produced the same ending as a banner nobody could find: one
  UNVERIFIED line and nothing else. They are not the same. In the first case
  the mechanism was located and half of it was exercised, and the half that
  could not be is the one that matters. It cites GDPR art. 4(11), which defines
  consent as a freely given indication of the data subject's wishes, and
  ePrivacy art. 5(3), which is what makes consent necessary at all.

  What it does not claim is that no refusal control exists. It reports that
  none was found, because this tool cannot tell a control that is absent from
  one its selectors did not recognise, and two tests exist to keep that
  sentence honest.

- The note that closes an unverified audit used to read "cookie banner or
  reject button not found" in both situations. It now says which one happened.

### Changed

- Coverage now leaves the job log. `--cov` had been measured on every run and
  reported only to the console, where nothing can compare it against the previous
  commit; it goes to Codecov now, once, from one matrix entry.

## [2026.09.11] - 2026-09-24

### Fixed
- **An unverifiable law now says what it costs.** The report warned that an act
  could not be fetched, and separately printed `SHA256: non disponibile` against
  each citation, with nothing joining the two — so a missing hash read as a
  defect in the hashing. It is not: with no verified text there is nothing to
  hash, and printing one anyway would assert a verification that never happened.
  The warning now names the consequence, and the three states are pinned by
  test: `verified` and `cache` both keep the hash, only `unavailable` loses it.
- **`COOKIERADAR_HOME` is no longer taken literally.** `~/cache` made a
  directory actually named `~`, which is what anyone writing that in a
  Dockerfile `ENV` got. A relative value resolved against the working directory,
  so the cache landed somewhere different depending on where the command ran
  from and quietly stopped being one cache. And `"   "` is truthy, so whitespace
  became a directory name.
- CLI error paths raise `typer.Exit` with `from None`. Each had already printed
  a readable message, so chaining would only have put a Python traceback in
  front of a CLI user.

### Changed
- ruff, mypy, hypothesis and mutmut are development dependencies, with a
  `Quality` workflow running ruff and mypy on every push and pull request, and a
  weekly, non-blocking mutation run.
- **The test suite runs on Windows again.** `tests/test_cli.py` called
  `os.geteuid()` at import time inside a `skipif` decorator; `geteuid` exists
  only on POSIX, so on Windows the `AttributeError` aborted collection and pytest
  stopped the whole session — forty-odd unrelated CLI cases were not running, and
  22 failures were hiding behind the abort. All 22 are now fixed or skipped with
  a stated reason.
- Nine new properties checked against generated input, including the family of
  URL schemes `normalize_url` must refuse rather than rewrite, and one that pins
  `normalize_text` as idempotent: its output is hashed, and that hash is what
  says "the law changed".
- A contract test refuses any code in this repository that lets the locale
  choose a text encoding.
- **Every string the tool writes itself is now in English**, which the
  CHANGELOGs already were. The report's section is `Provisions applied` rather
  than `Norme applicate`, and finding titles, scope notes, evidence lines and
  the release script's messages follow. What the tool *quotes* is unchanged: a
  provision's text is fetched from the official Italian version of each act and
  hashed, so translating it would change every SHA-256 in every cache and report
  "the law changed" for every citation on the next run, for nothing.

## [2026.09.10] - 2026-09-21
### Fixed
- Docker image: base moved from `python:3.12-slim-bookworm` to
  `python:3.12-slim-trixie`. Docker Scout reported three critical CVEs against
  Debian 12 packages in the published image: CVE-2026-75803 (openssl
  3.0.20-1~deb12u2), CVE-2026-12087 and CVE-2026-13221 (perl 5.36.0-7+deb12u3).
  Python stays on 3.12, so this changes the distribution only.

### Added
- `docker-build-check.yml`: builds the image from the repository source and runs
  `tests/docker/smoke.py` against it without pushing anything. The release
  workflow publishes to Docker Hub, including `:latest`, so until now there was
  no way to try a Dockerfile change out. Manual dispatch only.

## [2026.09.9] - 2026-09-19
### Added
- `audit` ends with a "Provisions applied" section, also in the `--output`
  report: each finding cites the legal provisions it concerns, with the
  SHA-256 of the exact text applied and the date of that wording. The text is
  downloaded on every audit and cached in `~/.cookieradar/law_cache.json`
  (`COOKIERADAR_HOME` moves the folder); a changed text is reported with its
  previous hash. Offline the cached copy is cited, or "SHA256: non
  disponibile". A failed law check never changes the verdict or exit code.
  - VIOLATION → GDPR art. 5(1)(a) and ePrivacy directive 2002/58/EC art. 5(3),
    consolidated text of 2009 (prior consent; the 2002 text only required a
    right to refuse).
  - VIOLATION → Italian Consumer Code, D.Lgs. 206/2005, art. 20 and 21, unfair
    commercial practice (Normattiva, text in force).
  - Trackers after rejection → GDPR art. 7.
  - VIOLATION → directive (EU) 2019/770 art. 3(8), invalid consent.
  - UNVERIFIED → a note only: without a reject button no provision is cited.
### Changed
- New dependency: `httpx`, to download the legal texts.

## [2026.09.8] - 2026-09-18
### Changed
- Exit codes now reflect the verdict:
  0=OK, 1=VIOLATION, 2=UNVERIFIED, 3=error
  (previously always 0 on success)
- Batch priority: VIOLATION > error > UNVERIFIED > OK
- CLI usage errors (unknown option, missing argument) → 3
  instead of Click's default 2

## [2026.09.7] - 2026-09-18
### Added
- --version command: cookieradar --version prints
  CookieRadar <version> read from __version__

## [2026.09.6] - 2026-09-18
### Fixed
- Rich FileProxy ImportError on shutdown: _status() context manager
  flushes sys.stdout, sys.stderr and console.file before spinner stops

### Changed
- CI: a single "Tests" summary check now gates branch protection over the
  whole Python matrix and the Docker build, so Dependabot PRs are no longer
  stuck waiting for a check that never runs

## [2026.09.5] - 2026-09-18
This release fixes several problems that made earlier results unreliable.
Before 2026.09.5, audits could report violations on compliant sites, click
the wrong consent button, and the published Docker image did not work.

### Fixed
- **False VIOLATION verdicts removed** (G1): trackers from the pre-consent
  session were not cleared before the post-reject reload, so compliant sites
  were flagged. The report now separates trackers that *persist from
  pre-consent* from trackers that are *new after rejection*
- **Wrong consent button clicked** (L2): `button:has-text('OK')` did a
  case-insensitive substring match, so "OK" matched buttons like
  "Cookie settings". Accept/reject labels are now matched as whole,
  anchored accessible names
- **Click on a hidden button** (L5): the first *visible* matching element is
  clicked, not the first one in the DOM
- **Failed click reported as a verdict** (L3): when the accept or reject
  button is not found or not clicked, the session is marked UNVERIFIED
  instead of producing a false OK or VIOLATION
- **Docker image not working** (G2, W1, W2): Chromium was installed as root
  and was not found by the `cookieradar` user; the image build could also
  start before the package was available on PyPI. Chromium is now installed
  as the runtime user, the Docker build waits for PyPI, the Dockerfile can
  build from the local source, and a smoke test runs before every push
- Docker image built with a `v`-prefixed version that does not exist on PyPI
- **CLI crash on URLs or data containing Rich markup** (G3), e.g. a URL with
  `[/b]`: all external data is now escaped
- **One timeout aborted the whole scan** (G4): timeouts are handled per
  session, the scan continues, and the browser is always closed.
  New `timeout_ms` parameter
- **Wrong tracker matches** (L1): domains are matched on hostname with a
  dot boundary, so `shopbing.com` no longer matches `bing.com`
- **Tracker subdomains counted separately** (L6): trackers are grouped by
  registered domain, e.g. `region1.google-analytics.com` and
  `www.google-analytics.com`
- `batch`: indented comments and blank lines in the URL file are skipped (L8);
  a missing file, a directory, a permission error, a non-UTF-8 file and a
  UTF-8 BOM are handled with a clear message; Ctrl-C exits cleanly without
  leaving orphan Chromium processes (W7)
- Request timestamps now record the real request time (M3)

### Added
- Cookies set in each session (name, domain, expiry) are shown in the
  report (L4)
- URLs without a scheme get `https://` automatically (L7)
- `--output` / `-o` saves the report as HTML (`.html`) or plain text (M1);
  in `batch`, one report per URL is written to the given directory
- Security scanning in CI: CodeQL, Trivy, Bandit, Docker Scout and a
  license compliance check
- PyPI releases carry PEP 740 attestations via Trusted Publishing (W3, W4)

### Changed
- The spinner names all three sessions: pre-consent, post-accept,
  post-reject (M6)
- Supported and tested on Python 3.11, 3.12, 3.13 and 3.14; integration
  tests with Chromium run in CI (M10)
- `release.sh` checks the branch, sync with `origin/main`, the version format
  and tag uniqueness, then creates an annotated tag and pushes atomically (M12)
- Test suite grew from 24 to 258 tests; coverage from 33% to 94%

### Removed
- `--lang` option, which had no translations behind it (M1)
- Empty modules `analyzer.py`, `legal.py` and `reporter.py` (M2)
- `httpx` dependency, which was unused (M5)
- GPG signing of PyPI releases: PyPI dropped PGP support in 2023 (W3)
- Unused `gnupg` package, `VOLUME` and `.cookieradar` directory from the
  Docker image (M11)

### Security
- Only `http://` and `https://` URLs are accepted; `file://`, `ftp://`,
  `javascript:` and other schemes are rejected (L7, W8)
- No secrets are written to `/tmp` during publishing anymore (W3)
- Trivy action pinned to a commit SHA after GHSA-69fq (W10)
- Workflow inputs are passed through environment variables instead of
  being interpolated in shell commands (W3)

## [2026.09.4] - 2026-09-10
### Changed
- Docker image build is triggered by version tags instead of GitHub Releases

## [2026.09.3] - 2026-09-10
### Changed
- `release.sh` bumps the version, commits, tags and pushes in one step

## [2026.09.2] - 2026-09-10
### Changed
- `release.sh` simplified: it only creates and pushes the version tag

## [2026.09.1] - 2026-09-10
### Added
- `cookieradar audit <url>`: cookie compliance audit (GDPR art. 5/6/7) with
  three Playwright browser sessions: pre-consent, post-accept and
  post-reject + reload
- `cookieradar batch <file>`: audit a list of URLs
- OneTrust two-step reject flow and a 3-second wait for the consent banner
- `python -m cookieradar` entry point
- Dockerfile
- Release automation: `release.sh`, and GitHub workflows for tests,
  releases, PyPI publishing and Docker build/push on version tags
- SonarCloud analysis and CodSpeed benchmarks

[Unreleased]: https://github.com/maksimtech/cookieradar/compare/v2026.49...HEAD
[2026.49]: https://github.com/maksimtech/cookieradar/compare/v2026.48...v2026.49
[2026.48]: https://github.com/maksimtech/cookieradar/compare/v2026.47.1...v2026.48
[2026.47.1]: https://github.com/maksimtech/cookieradar/compare/v2026.47...v2026.47.1
[2026.47]: https://github.com/maksimtech/cookieradar/compare/v2026.46...v2026.47
[2026.46]: https://github.com/maksimtech/cookieradar/compare/v2026.45...v2026.46
[2026.45]: https://github.com/maksimtech/cookieradar/compare/v2026.44...v2026.45
[2026.44]: https://github.com/maksimtech/cookieradar/compare/v2026.43...v2026.44
[2026.43]: https://github.com/maksimtech/cookieradar/compare/v2026.42...v2026.43
[2026.42]: https://github.com/maksimtech/cookieradar/compare/v2026.41...v2026.42
[2026.41]: https://github.com/maksimtech/cookieradar/compare/v2026.40.1...v2026.41
[2026.40.1]: https://github.com/maksimtech/cookieradar/compare/v2026.40...v2026.40.1
[2026.40]: https://github.com/maksimtech/cookieradar/compare/v2026.09.11...v2026.40
[2026.09.11]: https://github.com/maksimtech/cookieradar/compare/v2026.09.10...v2026.09.11
[2026.09.10]: https://github.com/maksimtech/cookieradar/compare/v2026.09.9...v2026.09.10
[2026.09.9]: https://github.com/maksimtech/cookieradar/compare/v2026.09.8...v2026.09.9
[2026.09.8]: https://github.com/maksimtech/cookieradar/compare/v2026.09.7...v2026.09.8
[2026.09.7]: https://github.com/maksimtech/cookieradar/compare/v2026.09.6...v2026.09.7
[2026.09.6]: https://github.com/maksimtech/cookieradar/compare/v2026.09.5...v2026.09.6
[2026.09.5]: https://github.com/maksimtech/cookieradar/compare/v2026.09.4...v2026.09.5
[2026.09.4]: https://github.com/maksimtech/cookieradar/compare/v2026.09.3...v2026.09.4
[2026.09.3]: https://github.com/maksimtech/cookieradar/compare/v2026.09.2...v2026.09.3
[2026.09.2]: https://github.com/maksimtech/cookieradar/compare/v2026.09.1...v2026.09.2
[2026.09.1]: https://github.com/maksimtech/cookieradar/releases/tag/v2026.09.1
