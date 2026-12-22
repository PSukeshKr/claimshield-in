FROM python:3.12.10-slim AS builder
WORKDIR /build
COPY pyproject.toml requirements.lock ./
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install -r requirements.lock && \
    pip install --no-cache-dir --no-deps --prefix=/install .

FROM python:3.12.10-slim AS runtime
RUN groupadd --system claimshield && useradd --system --gid claimshield --create-home claimshield
WORKDIR /app
COPY --from=builder /install /usr/local
COPY src ./src
COPY web ./web
RUN mkdir -p /app/data && chown -R claimshield:claimshield /app
USER claimshield
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
CMD ["uvicorn", "claimshield.api:app", "--host", "0.0.0.0", "--port", "8000"]
