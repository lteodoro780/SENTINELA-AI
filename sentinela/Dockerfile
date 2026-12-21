FROM python:3.12-slim

# ping para a ferramenta de diagnóstico; nada mais do sistema.
RUN apt-get update \
 && apt-get install -y --no-install-recommends iputils-ping \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home /data sentinela \
 && mkdir -p /data && chown sentinela /data

WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

USER sentinela
ENV SENTINELA_AUDITORIA_DB=/data/auditoria.sqlite3
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=3)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
