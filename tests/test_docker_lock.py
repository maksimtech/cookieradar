"""The image installs the versions in uv.lock, with their hashes.

The Dockerfile installed cookieradar with `pip install`, which resolved the ranges
in pyproject.toml on the day of the build, and only Playwright was pinned, by a
line kept in step with the lock (tests/test_docker_playwright.py). The image
published for 2026.49, measured on 2026-12-08, had 9 of its 20 dependencies at
another version than uv.lock, which holds them under the 14-day rule: httpx 0.29.0
for 0.28.1, pydantic 2.14.4 for 2.14.3 among them. Now every dependency is the
lock's, Playwright included, as in maksimtech/apkradar#178.

Two instructions, where apkradar has one: the dependencies go in before Chromium,
so the layers holding the browser stay cached while only cookieradar's own code
changes, and cookieradar goes in after them, with `--no-deps`.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "Dockerfile"

# uv is in the build for one command, `uv export`, and comes from its own image,
# pinned to a release and its digest; Renovate moves both, after the 14 days.
UV_MOUNT = re.compile(
    r"--mount=from=ghcr\.io/astral-sh/uv:(\d+\.\d+\.\d+)@sha256:[0-9a-f]{64},source=/uv,target=(\S+)"
)


def runs() -> list[str]:
    """Each RUN instruction, continuation lines joined, comments dropped."""
    lines = [line for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
             if not line.lstrip().startswith("#")]
    joined = re.sub(r"\\\n\s*", " ", "\n".join(lines))
    return [line.strip()[4:].strip() for line in joined.splitlines() if line.strip().startswith("RUN ")]


def export_run() -> tuple[int, str]:
    (found,) = [(i, run) for i, run in enumerate(runs()) if "uv export" in run]
    return found


def test_the_dependencies_are_the_lock_s_with_their_hashes():
    text = DOCKERFILE.read_text(encoding="utf-8")
    copies = [line for line in text.splitlines() if line.startswith("COPY ")]
    assert any("uv.lock" in line.split() for line in copies), copies

    _, run = export_run()
    export = re.search(r"uv export ([^&]*)", run)
    for flag in ("--frozen", "--no-dev", "--no-emit-project"):
        assert flag in export.group(1), flag
    requirements = re.search(r"-o (\S+)", export.group(1))
    assert requirements, "the export goes to no file"
    (from_lock,) = [i for i in re.findall(r"pip install ([^;&|]*)", run) if f"-r {requirements.group(1)}" in i]
    assert "--require-hashes" in from_lock and "--only-binary :all:" in from_lock
    assert run.index(from_lock) > export.start(), "installed before it is exported"


def test_nothing_else_lets_pip_resolve_a_dependency():
    """Every other install takes one thing and asks for nothing more."""
    _, lock_run = export_run()
    others = [i for run in runs() for i in re.findall(r"pip install ([^;&|]*)", run)
              if run != lock_run or "--require-hashes" not in i]
    assert others, "nothing installs cookieradar"
    for install in others:
        assert "--no-deps" in install, f"pip resolves dependencies again: {install}"


def test_the_lock_is_installed_before_the_browser_and_checked_after_cookieradar():
    """Chromium's version follows the Playwright installed, so the lock goes in
    before `playwright install-deps` and `playwright install`; `pip check`, in the
    instruction that installs cookieradar, stops the build if the two disagree."""
    all_runs = runs()
    index, _ = export_run()
    browser = [i for i, run in enumerate(all_runs) if re.search(r"\bplaywright install", run)]
    assert browser and index < min(browser), (index, browser)
    (package,) = [run for run in all_runs if "pip install" in run and "/app/src" in run]
    assert re.search(r"\bpip check\b", package), package
    assert package.index("pip install") < package.index("pip check")


def test_uv_comes_pinned_and_does_not_stay():
    """A bind mount from uv's image, pinned to a release and its digest: the binary
    runs during that one RUN and is not in any layer. A `COPY --from` or a
    `pip install uv` would leave it in the image for the scanners and for nobody."""
    _, run = export_run()
    assert UV_MOUNT.search(run), "uv is not mounted from a pinned image"
    assert run.startswith("--mount="), "the mount belongs to the RUN that exports"
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert not re.search(r"COPY\s+--from=\S*uv", text)
    assert not re.search(r"pip install[^\n]*\buv\b", text)
