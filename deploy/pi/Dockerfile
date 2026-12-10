# workbook serve on the Pi: read-only MCP server over the notebook copy the sync hook keeps up to date.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Rome LANG=C.UTF-8 \
    WORKBOOK_HOME=/notebook WORKBOOK_AUTOSYNC=0 WORKBOOK_CONFIG_HOME=/tmp/workbook-config \
    WORKBOOK_TOKEN_FILE=/run/workbook/token
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
COPY skill ./skill
RUN pip install --no-cache-dir . && rm -rf /src
WORKDIR /
USER 1000:1000
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=2).read() == b'ok' else 1)"
CMD ["workbook", "serve", "--host", "0.0.0.0", "--port", "8765"]
