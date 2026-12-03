# Epidemic Model Studio, for a hosted pilot (for example Google Cloud Run). Build:  docker build -t epimodelstudio .
# Stage 1 builds the web page, stage 2 is the server that also serves that page.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLCONFIGDIR=/tmp/mpl \
    EPIMODELSTUDIO_DATA_DIR=/tmp/epimodelstudio_data \
    EPIMODELSTUDIO_TRUST_PROXY=1
WORKDIR /app
COPY requirements.txt requirements-api.txt ./
RUN pip install -r requirements.txt -r requirements-api.txt
COPY epimodelstudio ./epimodelstudio
COPY epimodelstudio_api ./epimodelstudio_api
COPY --from=web /web/dist ./web/dist
RUN useradd --create-home app && mkdir -p /tmp/epimodelstudio_data /tmp/mpl && chown -R app /tmp/epimodelstudio_data /tmp/mpl
USER app
# Cloud Run passes the port in $PORT (default 8080).
CMD ["sh", "-c", "python -m epimodelstudio_api --host 0.0.0.0 --port ${PORT:-8080}"]
