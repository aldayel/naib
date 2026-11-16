# Single-container image for a free Hugging Face Space (Docker SDK, 2 vCPU, 16 GB RAM).
# It holds everything: PostgreSQL 16 + pgvector with the pilot corpus already restored,
# the e5 embedding model (CPU), the API and the built web panel.
# Build context: the repository root.   docker build -f deploy/Dockerfile -t naib-space .
#
# What is NOT durable: runs, traces and approvals live inside the container and are lost
# when the Space restarts. The corpus is rebuilt from deploy/naib.dump at image build.

# Stage 1: build the web panel.
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

# Stage 2: database + API.
FROM pgvector/pgvector:pg16

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces run the container as user id 1000.
RUN useradd --create-home --uid 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/venv/bin:/usr/lib/postgresql/16/bin:$PATH \
    PGDATA=/home/user/pgdata \
    HF_HOME=/home/user/hf-cache
WORKDIR /home/user/app

# Python dependencies. torch comes from the CPU-only index (the default wheel bundles CUDA).
RUN python3 -m venv /home/user/venv \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
       --extra-index-url https://pypi.org/simple
# Install against an empty package first, so the dependency and model layers below are
# reused when only the source changes. The real source is copied further down.
COPY --chown=user pyproject.toml README.md alembic.ini ./
RUN mkdir -p src/naib && touch src/naib/__init__.py     && pip install --no-cache-dir -e ".[embeddings]"

# Bake the embedding model into the image so the Space starts without a 2 GB download.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-large', device='cpu')"

# Restore the corpus into a database cluster owned by this user. The dump is mounted for
# this step only, so it does not stay in an image layer.
RUN --mount=type=bind,source=deploy/naib.dump,target=/tmp/naib.dump \
    initdb --auth=trust --username=naib --encoding=UTF8 >/dev/null \
    && pg_ctl -w -o "-c listen_addresses=127.0.0.1 -c unix_socket_directories=/tmp" start \
    && createdb -h 127.0.0.1 -U naib naib \
    && pg_restore -h 127.0.0.1 -U naib -d naib --no-owner /tmp/naib.dump \
    && psql -h 127.0.0.1 -U naib -d naib -c "ANALYZE" \
    && pg_ctl -w -m fast stop

COPY --chown=user src ./src
COPY --chown=user migrations ./migrations
COPY --chown=user prompts ./prompts
COPY --chown=user data ./data
COPY --chown=user deploy/start.sh ./start.sh
COPY --from=ui --chown=user /ui/dist ./ui/dist

# The API key and the access codes are NOT set here: they are Space secrets.
ENV DB_URL=postgresql+psycopg://naib@127.0.0.1:5432/naib \
    EMBED_DEVICE=cpu \
    LLM_PROVIDER=gemini \
    LLM_MODEL=gemini-3.5-flash \
    GEMINI_USE_VERTEX=true \
    LLM_MIN_INTERVAL_SECONDS=2 \
    EVALUATION_MODE=false \
    PYTHONUNBUFFERED=1

EXPOSE 7860
CMD ["sh", "./start.sh"]
