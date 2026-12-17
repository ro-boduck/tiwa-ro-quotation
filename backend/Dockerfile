FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates xvfb libgtk-3-0 libdbus-glib-1-2 libx11-xcb1 \
    libxcb-shm0 libxcomposite1 libxcursor1 libxdamage1 libxfixes3 \
    libxi6 libxrandr2 libxtst6 libpci3 libnss3 libxss1 zstd \
    && (apt-get install -y --no-install-recommends libasound2t64 || apt-get install -y --no-install-recommends libasound2) \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -r -g 1000 appuser && useradd -r -u 1000 -g appuser -m -d /home/appuser appuser

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && HOME=/home/appuser python -m camoufox fetch \
    && chown -R appuser:appuser /home/appuser
COPY --chown=appuser:appuser . .
RUN mkdir -p /app/data /app/assets \
    && chown appuser:appuser /app /app/data /app/assets

USER appuser
ENV HOME=/home/appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
