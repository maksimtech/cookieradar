"""The image installs the Playwright that uv.lock resolves, and no other.

The Dockerfile installed "playwright>=1.40.0", so each build took the newest
release on PyPI. On 2026-11-12 that was 1.65.1, published the day before:
its Node driver needs libatomic.so.1, which python:3.12-slim-trixie does not
ship, `playwright install-deps chromium` stopped with exit code 127, and the
image could not be built, on main as for a release. The build of 2026-11-09,
on the same base image digest, had taken 1.64.1. Neither was the 1.63.0 that
uv.lock resolves, and 1.65.1 was thirteen days short of the age the Radar wait
for before taking a release (tests/test_dependency_age.py).

From 2026-11-13 the Dockerfile pinned the locked version in its own
`pip install` line, which Renovate moved with the lock through a regex manager.
Since 2026-12-08 the image installs every dependency from uv.lock, with hashes
(tests/test_docker_lock.py): Playwright comes with the rest, the lock is the one
place its version is written, and that line and the manager are gone.
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "Dockerfile"
LOCK = ROOT / "uv.lock"


def locked_version(name: str) -> str:
    lock = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    versions = {p["version"] for p in lock["package"] if p["name"] == name}
    assert len(versions) == 1, f"uv.lock resolves {name} to {sorted(versions) or 'nothing'}"
    return versions.pop()


def dockerfile_playwright_specs() -> list[str]:
    """The requirement strings the Dockerfile hands to pip for playwright."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    return re.findall(r"""pip install[^\n]*?["']?(playwright[^"'\s]*)""", text)


def test_no_pip_install_names_playwright():
    """A version written here as well as in uv.lock is one the next lock update
    can leave behind: Playwright comes with the lock's other dependencies."""
    specs = dockerfile_playwright_specs()
    assert specs == [], f"the Dockerfile installs playwright as {specs}"


def test_the_nis2_document_says_the_image_installs_the_lock():
    """docs/nis2-compliance.md told a customer that the image resolves its
    dependencies at build time, Playwright excepted. It installs uv.lock now, and
    the document has to say so and name the test that keeps it true."""
    doc = " ".join((ROOT / "docs" / "nis2-compliance.md").read_text(encoding="utf-8").split())
    assert "tranne Playwright" not in doc
    assert "pip install --require-hashes" in doc
    assert "tests/test_docker_lock.py" in doc


# ── The Node inside Playwright ───────────────────────────────────────────────
# Playwright's driver is a Node binary of its own, which scanners read in the
# image. On 2026-11-15 Docker Scout reported ten high CVEs against the Node 24.21.0
# that 1.63.0 bundles: three fixed in 24.22.1 (CVE-2026-105482, -105483, -106069),
# seven in 24.22.3 and 26.13.1, the security release of 2026-11-11
# (CVE-2026-123863, -123864, -123865, -123866, -123872, -123874, -126051). Read
# from the Linux wheels that day: 1.64.1 bundles 24.22.1, 1.65.0 bundles 26.13.0,
# released before the fixes, and 1.65.1 is the first with 26.13.1.

FIRST_WITH_A_FIXED_NODE = (1, 65, 1)


def test_the_locked_playwright_bundles_a_node_with_the_fixes():
    version = tuple(int(part) for part in locked_version("playwright").split("."))
    assert version >= FIRST_WITH_A_FIXED_NODE, (
        f"uv.lock resolves playwright {locked_version('playwright')}, whose Node predates "
        f"the 2026-11-11 security release")


def test_libatomic_is_installed_before_playwright_installs_its_dependencies():
    """Node 26, from Playwright 1.65 on, links libatomic.so.1, which the slim
    base image does not carry: on 2026-11-12 `playwright install-deps chromium`
    stopped with exit code 127 on 1.65.1 for that reason. It is installed in the
    same instruction, before the driver first runs."""
    text = re.sub(r"\\\n\s*", " ", DOCKERFILE.read_text(encoding="utf-8"))
    run = next(line for line in text.splitlines() if "playwright install-deps chromium" in line)
    assert "libatomic1" in run, run
    assert run.index("libatomic1") < run.index("playwright install-deps chromium"), run

