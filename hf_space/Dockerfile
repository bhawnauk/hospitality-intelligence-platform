# The whole live demo in one container, for a free Hugging Face Docker Space
# (2 vCPU, 16 GB RAM, no persistent disk). Postgres, Metabase, Ollama, the
# assistant and Caddy all run inside; Caddy is the only thing on port 7860.
#
# Build context is the repository root:
#   docker build -f hf_space/Dockerfile -t hospitality-space .
#   docker run --rm -p 7860:7860 hospitality-space
#
# The model is downloaded at build time so a sleeping Space wakes up quickly.

ARG METABASE_VERSION=v0.65.8.2
ARG OLLAMA_VERSION=0.40.21

FROM metabase/metabase:${METABASE_VERSION} AS metabase
FROM ollama/ollama:${OLLAMA_VERSION} AS ollama
FROM caddy:2 AS caddy
FROM eclipse-temurin:21-jre AS java

FROM postgres:16

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Java 21 (glibc build; the Metabase image's own Java is built for Alpine/musl).
COPY --from=java /opt/java/openjdk /opt/java/openjdk
COPY --from=metabase /app/metabase.jar /opt/metabase/metabase.jar
# Ollama: the binary, its runner and CPU libraries only (skipping ~3 GB of GPU libraries).
COPY --from=ollama /usr/bin/ollama /usr/bin/ollama
COPY --from=ollama /usr/lib/ollama/lib* /usr/lib/ollama/llama-* /usr/lib/ollama/*LICENSE /usr/lib/ollama/
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy

ENV JAVA_HOME=/opt/java/openjdk \
    PATH=/opt/venv/bin:/opt/java/openjdk/bin:$PATH \
    OLLAMA_MODELS=/opt/ollama/models \
    PYTHONUNBUFFERED=1

COPY assistant/requirements.txt /tmp/assistant-requirements.txt
COPY reporting/requirements.txt /tmp/reporting-requirements.txt
RUN python3 -m venv /opt/venv \
 && pip install --no-cache-dir -r /tmp/assistant-requirements.txt -r /tmp/reporting-requirements.txt

# Hugging Face runs the container as uid 1000.
RUN useradd --create-home --uid 1000 user

ARG OLLAMA_MODEL=qwen2.5-coder:3b
ENV OLLAMA_MODEL=${OLLAMA_MODEL}
RUN mkdir -p "$OLLAMA_MODELS" \
 && (OLLAMA_HOST=127.0.0.1:11434 ollama serve > /tmp/ollama-build.log 2>&1 &) \
 && for i in $(seq 1 30); do ollama list > /dev/null 2>&1 && break; sleep 1; done \
 && ollama pull "$OLLAMA_MODEL" \
 && chown -R user:user /opt/ollama

WORKDIR /app
COPY sql ./sql
COPY metabase ./metabase
COPY reporting ./reporting
COPY assistant ./assistant
COPY static_site/build.py ./static_site/build.py
COPY static_site/templates ./static_site/templates
COPY static_site/public/style.css ./static_site/public/style.css
COPY deploy/site ./deploy/site
COPY hf_space/Caddyfile hf_space/start.sh hf_space/starting.html ./hf_space/

USER user
ENV HOME=/home/user
EXPOSE 7860
CMD ["bash", "/app/hf_space/start.sh"]
