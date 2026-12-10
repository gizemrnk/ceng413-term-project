# Requirements, Sprints and Tests Tracker: production image for VibeHub.
# Multi-stage: the builder installs pinned, hash-checked dependencies into a
# virtual environment; the runtime stage only receives that venv and the app.
# Base image pinned by tag and digest (python:3.12-slim-bookworm, Python 3.12.16).

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"

# Dependency files before source code, so this layer is cached between builds.
COPY requirements.txt /tmp/requirements.txt
# pip is only needed to build the venv, so it is removed from it afterwards.
RUN pip install --require-hashes --no-deps -r /tmp/requirements.txt     && python -m pip uninstall --yes pip


FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    PORT=8080

# Install Debian security updates published after the base image was built, and
# remove the base image's pip (not used at runtime). Image scans gate on these.
RUN apt-get update     && apt-get upgrade --yes --no-install-recommends     && rm -rf /var/lib/apt/lists/*     && python -m pip uninstall --yes pip

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
# Application files are owned by root and read-only for the app user.
COPY wsgi.py gunicorn.conf.py ./
COPY migrations ./migrations
COPY tracker ./tracker

# Unprivileged numeric user (no shell, no home), so the platform can verify non-root.
USER 65532:65532

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT', '8080'), timeout=4)"]

# Applies pending migrations (advisory-locked), then execs Gunicorn.
CMD ["python", "-m", "tracker.boot"]
