# Pulse

Monitor three simulated APIs, inject failures, and follow an incident from the first failed probe through recovery. Pulse runs locally with Python, FastAPI, React, PostgreSQL, Prometheus and Grafana.

![Pulse detecting an outage in the Payments service](dashboard.png)

## Run locally

Start Docker Desktop or Docker Engine with Compose v2. From the repository root run

```sh
docker compose build api
docker compose up -d
```

The API and simulated services share one image. No cloud account, credentials or API keys are required. The first build downloads packages and container images.

| Local address | Purpose |
|---|---|
| [Pulse](http://localhost:3300) | Monitor services, trigger failures and download reports |
| [Grafana](http://localhost:3301/d/pulse) | Inspect response times, availability, incidents and resource usage |
| [Prometheus](http://localhost:9090/alerts) | Check rule evaluation and firing alerts |
| [FastAPI](http://localhost:3300/docs) | Explore the REST API |

Use `docker compose logs -f api` to watch probes and alerts. Stop with `docker compose down`. Named volumes retain PostgreSQL and Prometheus data.

## Record a demo

1. Open Pulse and allow about two minutes for all 60 history slots to fill. Gray bars represent missing observations.
2. Select Payments and click **High latency**. The chart should rise above 850 ms. Successful responses still count toward uptime. Wait for an incident and open the Prometheus alerts page.
3. Click **Restore service**. Two consecutive healthy checks confirm recovery.
4. Click **HTTP 503**. Watch the error count increase and uptime drop. The other two endpoints continue responding.
5. Restore Payments, then click the download icon beside the incident. The Markdown report includes the first symptom, detection and recovery timestamps, duration, peak latency, probe counts and alert timeline.

Each injected fault expires after 60 seconds. Fault controls affect only the three predefined demo endpoints. Each endpoint runs in the same simulator process, so stopping the entire targets container affects all three.

## How it works

- A single FastAPI process runs concurrent HTTP probes every two seconds and serves the React bundle. Run one API worker to avoid duplicate collectors.
- PostgreSQL stores probe batches and incident changes in one transaction. A partial unique index limits each service to one open incident. Probe history is pruned to about 24 hours. Alert and incident records persist.
- A non-2xx status or connection failure counts as an error. A successful response taking at least 500 ms is slow. Two consecutive unhealthy samples open an incident. Two healthy samples resolve it. Samples separated by ten seconds or more cannot form a pair.
- Pulse displays observed success rate, p95 latency and failed probe count over the last hour of available samples. Missing intervals are excluded. The chart shows up to 60 readings per service. System metrics describe CPU, memory and filesystem usage visible to the collector, which may be Docker's VM.
- Alerts appear automatically in the dashboard and service logs. Prometheus scrapes /metrics every two seconds and evaluates ServiceIncident and MonitorOffline independently. Grafana uses the provisioned Prometheus data source. The Grafana availability panel uses a one-minute window.

This is a local demo with anonymous Grafana viewing and unauthenticated simulation controls. Keep ports bound to loopback. No email or external paging service is configured.

## Verification

With the stack running, execute

```sh
docker compose run --rm --no-deps api python -m pytest -q -p no:cacheprovider
docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
```

Tests use temporary PostgreSQL schemas and cover the latency boundary, timeouts, transient errors, incident deduplication, recovery, report contents and simulator scope. GitHub Actions runs the tests and validates the Prometheus configuration.
