FROM python:3.12.9-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.lock /app/backend/requirements.lock
RUN pip install --no-cache-dir -r /app/backend/requirements.lock \
    && groupadd --system aura && useradd --system --gid aura --home-dir /app aura
COPY backend /app/backend
COPY run.py /app/run.py
RUN mkdir -p /data/artifacts && chown -R aura:aura /app /data/artifacts
USER aura
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"
CMD ["python", "run.py"]
