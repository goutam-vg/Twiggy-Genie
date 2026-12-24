FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/backend/requirements.txt

COPY backend /app/backend
COPY data/twiggy_genie_v1 /app/data/twiggy_genie_v1

WORKDIR /app/backend

EXPOSE 8000

# Run a single Uvicorn process so Streamable HTTP MCP sessions (Mcp-Session-Id) and SSE
# streams remain session-consistent across POST/GET/DELETE /mcp requests.
# Honor reverse-proxy X-Forwarded-Proto/For headers behind Render TLS termination.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
