FROM python:3.14-slim-trixie
# OCI metadata
LABEL maintainer="maksimtech <github@maksimtech.com>"
LABEL org.opencontainers.image.title="CookieRadar"
LABEL org.opencontainers.image.description="Cookie compliance auditor — GDPR art.5/6/7 — pre-consent, post-reject, GTM analysis"
LABEL org.opencontainers.image.source="https://github.com/maksimtech/cookieradar"
LABEL org.opencontainers.image.licenses="MIT"
# Security patches for the base system. Chromium's own dependencies arrive
# through `playwright install-deps` further down.
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*
# Python environment
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
# The dependencies before the source, so the layers holding Chromium stay cached
# when only cookieradar's own code has changed: they are uv.lock's, Playwright
# among them (tests/test_docker_lock.py). `uv export` writes them with their
# hashes, and pip installs that list with `--require-hashes`. The ranges in
# pyproject.toml used to be resolved at build time, Playwright alone pinned: the
# image of 2026.49 carried 9 of its 20 dependencies at another version than the
# lock's, which holds them under the 14-day rule. `--only-binary :all:`, so
# nothing is compiled while building, under QEMU for arm64.
#
# uv comes from its own image, pinned to a release and its digest, as a bind
# mount: it runs for the export and is in no layer of this image. pyproject.toml
# and the lock go to a folder of their own, gone at the end of the instruction.
COPY pyproject.toml uv.lock /app/lock/
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d,source=/uv,target=/usr/local/bin/uv \
    uv export --frozen --no-dev --no-emit-project --no-header --format requirements.txt --project /app/lock -o /app/lock/requirements.txt && \
    pip install --no-cache-dir --root-user-action=ignore --only-binary :all: --require-hashes -r /app/lock/requirements.txt && \
    rm -rf /app/lock
# Chromium's system dependencies, which need root. The playwright command is a
# Node 26 binary that links libatomic.so.1, absent from the slim base, so
# libatomic1 comes first. install-deps also brings an X server (xvfb,
# xserver-common) for headed browsers without a display, which nothing here
# starts: it goes in the same layer, and only those two packages
# (tests/test_docker_xserver.py). So do the X font libraries, which Chromium
# does not link (CVE-2026-109908, libfontenc1), with dpkg: it refuses to remove a
# package something else still needs, where apt would take that along too.
RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 && \
    playwright install-deps chromium && \
    apt-get purge -y xvfb xserver-common && \
    dpkg --purge xfonts-scalable xfonts-utils libxfont2 libfontenc1
# A non-root user to run as
RUN useradd -m -u 1000 cookieradar
# Chromium installed as cookieradar, into ~/.cache/ms-playwright
USER cookieradar
RUN playwright install chromium
USER root
# Where cookieradar comes from:
#   local (default, CI) → the code in this repository
#   pypi (release)      → cookieradar==COOKIERADAR_VERSION from PyPI
# cookieradar goes in with `--no-deps`, on top of the lock's dependencies, and
# `pip check` stops the build if they do not satisfy it: to rebuild an old
# release from PyPI, build from its tag, whose lock goes with it.
# pip goes once cookieradar is in, in the same layer: nothing in the image runs
# it again, and Trivy reports the packages it vendors (tests/test_docker_pip.py).
ARG COOKIERADAR_SOURCE=local
ARG COOKIERADAR_VERSION=
COPY pyproject.toml README.md LICENSE /app/src/
COPY cookieradar/ /app/src/cookieradar/
RUN case "${COOKIERADAR_SOURCE}" in \
        local) pip install --no-cache-dir --root-user-action=ignore --no-deps /app/src ;; \
        pypi) test -n "${COOKIERADAR_VERSION}" || { echo "COOKIERADAR_VERSION is required with COOKIERADAR_SOURCE=pypi" >&2; exit 1; } && \
              pip install --no-cache-dir --root-user-action=ignore --no-deps "cookieradar==${COOKIERADAR_VERSION}" ;; \
        *) echo "COOKIERADAR_SOURCE must be 'local' or 'pypi'" >&2; exit 1 ;; \
    esac && \
    pip check && \
    pip uninstall -y --root-user-action=ignore pip && \
    rm -rf /app/src
USER cookieradar
WORKDIR /home/cookieradar
ENTRYPOINT ["cookieradar"]
CMD ["--help"]
