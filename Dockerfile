# Music Search Mate Web: the site (FastAPI) and the shared search engine.
# ffmpeg and deno are needed by yt-dlp (the JS runtime solves YouTube's
# n-challenge); the nightly yt-dlp build tracks YouTube changes faster than
# the stable release.
#
# The base image is pinned by digest (the multi-platform list of python:3.12-slim);
# bump it deliberately to pick up security updates. deno is checked against the
# checksum published with its release.
FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*

ARG DENO_VERSION=v2.9.5
ARG DENO_SHA256=8b010a3b1a4a0188a67cdb8a7a27348b2a501af78aec7fc74f2ace167368d530
RUN curl -fsSL -o /tmp/deno.zip \
      "https://github.com/denoland/deno/releases/download/${DENO_VERSION}/deno-x86_64-unknown-linux-gnu.zip" \
    && echo "${DENO_SHA256}  /tmp/deno.zip" | sha256sum -c - \
    && unzip -q /tmp/deno.zip -d /tmp/deno \
    && mv /tmp/deno/deno /usr/local/bin/deno \
    && chmod +x /usr/local/bin/deno \
    && rm -rf /tmp/deno /tmp/deno.zip

WORKDIR /app

COPY requirements.txt ./requirements.txt
COPY web/requirements.txt ./web-requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir -r web-requirements.txt \
    && pip install --no-cache-dir --no-deps --pre --upgrade "yt-dlp"

# Only what .dockerignore lets through: runtime data (data/, temp/), the
# cover cache, virtualenvs and local env files stay out of the image.
COPY . .

# Non-root runtime: the process writes only to data/ and temp/ (mount them
# as volumes and give them to uid 10001 on the host).
RUN groupadd -g 10001 app && useradd -u 10001 -g 10001 --no-create-home app \
    && mkdir -p data temp \
    && chown -R 10001:10001 /app
USER 10001:10001

EXPOSE 8780
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8780/api/health', timeout=5)"]
CMD ["python", "-m", "uvicorn", "web.app:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8780", "--no-access-log"]
