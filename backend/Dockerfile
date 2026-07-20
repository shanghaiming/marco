# syntax=docker/dockerfile:1.7
FROM python:3.11-slim AS builder

ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=${PIP_INDEX_URL}

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy the whole source first because pyproject.toml's setuptools
# package discovery walks the working directory.
COPY . .

# Install runtime deps only (no [dev] extras) into an isolated prefix.
# --prefix installs into /install without touching system site-packages.
RUN pip install --upgrade pip \
    && pip install --prefix=/install .

# --- runtime stage ---
FROM python:3.11-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/usr/local/bin:$PATH"

# Runtime libs only: libpq for psycopg, no build toolchain.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -r -u 1000 -m -d /home/app app

WORKDIR /app

# Copy installed site-packages + console scripts from the builder.
COPY --from=builder /install /usr/local

# Copy application code. Read-only chown for the non-root user.
COPY --chown=app:app . .

USER app

EXPOSE 8000

# uvicorn is installed in the builder prefix; running as non-root.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
