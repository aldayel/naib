# Stage 1: build the web panel.
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

# Stage 2: the API, which also serves the built panel from /app/ui/dist.
FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
COPY migrations ./migrations
COPY prompts ./prompts
COPY data ./data
RUN pip install --no-cache-dir -e .
COPY --from=ui /ui/dist ./ui/dist

# The image has no torch: it serves lexical retrieval unless EMBED_DEVICE is changed and
# the "embeddings" extra is installed. See README, "Docker".
ENV EMBED_DEVICE=none
EXPOSE 8000

# Hosts such as Render pass the port to listen on in PORT.
CMD ["sh", "-c", "alembic upgrade head && uvicorn naib.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
