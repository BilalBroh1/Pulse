FROM python:3.12-slim AS base
WORKDIR /srv
COPY requirements.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; pip install --no-cache-dir -r requirements.txt

FROM node:22-alpine AS frontend
WORKDIR /ui
COPY web/package*.json ./
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; npm ci
COPY web/ .
RUN npm run build

FROM base
COPY --chown=10001:10001 app app
COPY --chown=10001:10001 tests tests
COPY --from=frontend /ui/dist public
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","3200"]
