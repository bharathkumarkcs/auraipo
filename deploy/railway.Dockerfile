# Public hackathon deployment (Railway). Public documents only: no bank_package, no samples, no secrets.
FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# The landing page reads measured results from ../reports at build time.
COPY reports /reports
RUN npm run build

FROM python:3.12.9-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 AURA_DATA_ROOT=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.lock /app/backend/requirements.lock
RUN pip install --no-cache-dir -r /app/backend/requirements.lock \
    && groupadd --system aura && useradd --system --gid aura --home-dir /app aura
COPY backend /app/backend
COPY fields /app/fields
COPY policy /app/policy
COPY templates /app/templates
COPY reports /app/reports
COPY run.py /app/run.py
COPY deploy/start.sh /app/start.sh
COPY --from=web /web/out /app/web/out
RUN mkdir -p /data && chown -R aura:aura /app /data && chmod +x /app/start.sh
USER aura
EXPOSE 8000
CMD ["/app/start.sh"]
