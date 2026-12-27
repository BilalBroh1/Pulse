import asyncio
import logging
import os
import time
from pathlib import Path

import httpx
import psutil
import psycopg
from prometheus_client import Gauge
from psycopg.rows import dict_row

from .targets import Service

logger = logging.getLogger(__name__)
TARGET = os.environ.get("TARGET_URL", "http://targets:8000")
SLOW_MS = 500
up = Gauge("pulse_up", "Latest successful HTTP response", ["service"])
duration = Gauge("pulse_latency_seconds", "Latest probe duration", ["service"])
active = Gauge("pulse_incident", "Incident in progress", ["service"])
last = Gauge("pulse_last_check_seconds", "Last persisted check", ["service"])
cpu = Gauge("pulse_cpu_percent", "System CPU visible to monitor")
memory = Gauge("pulse_memory_percent", "System memory visible to monitor")
disk = Gauge("pulse_disk_percent", "Monitor filesystem utilization")


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=3
    )


def initialize():
    with connect() as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text())


def classify(code, ms):
    if not 200 <= code < 300:
        return "down"
    return "slow" if ms >= SLOW_MS else "healthy"


def notify(db, incident, message):
    db.execute(
        "INSERT INTO alerts(incident,message) VALUES(%s,%s)", (incident, message)
    )
    logger.warning("%s", message)


def record(db, service, code, ms, mode):
    state = classify(code, ms)
    now = db.execute(
        """INSERT INTO probes(service,code,ms,state,mode)
        VALUES(%s,%s,%s,%s,%s) RETURNING checked""",
        (service, code, ms, state, mode),
    ).fetchone()["checked"]
    previous = db.execute(
        """SELECT * FROM probes WHERE service=%s ORDER BY checked DESC LIMIT 1 OFFSET 1""",
        (service,),
    ).fetchone()
    incident = db.execute(
        "SELECT id FROM incidents WHERE service=%s AND resolved IS NULL", (service,)
    ).fetchone()
    consecutive = previous and (now - previous["checked"]).total_seconds() < 10
    if incident:
        iid = incident["id"]
        if state == "healthy" and consecutive and previous["state"] == "healthy":
            db.execute("UPDATE incidents SET resolved=%s WHERE id=%s", (now, iid))
            notify(db, iid, f"{service.title()} recovered after two healthy checks")
            return False
        db.execute(
            """UPDATE incidents SET peak=greatest(peak,%s), failures=failures+%s, slow=slow+%s WHERE id=%s""",
            (ms, int(state == "down"), int(state == "slow"), iid),
        )
        return True
    if state == "healthy" or not consecutive or previous["state"] == "healthy":
        return False
    cause = (
        (f"HTTP {code}" if code else "Connection failed or timed out")
        if state == "down"
        else f"Latency above {SLOW_MS} ms"
    )
    failures = int(previous["state"] == "down") + int(state == "down")
    iid = db.execute(
        """INSERT INTO incidents(service,started,detected,cause,peak,failures,slow)
        VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (
            service,
            previous["checked"],
            now,
            cause,
            max(ms, previous["ms"]),
            failures,
            2 - failures,
        ),
    ).fetchone()["id"]
    notify(db, iid, f"{service.title()} alert · {cause}")
    return True


async def probe(client, service):
    start = time.monotonic()
    try:
        response = await client.get(f"{TARGET}/{service}")
        code = response.status_code
        mode = response.json()["mode"]
    except (httpx.HTTPError, ValueError, KeyError):
        code, mode = 0, "unknown"
    return service, code, round((time.monotonic() - start) * 1000), mode


def persist(results, cleanup):
    with connect() as db:
        states = [record(db, *result) for result in results]
        if cleanup:
            db.execute("DELETE FROM probes WHERE checked < now()-interval '24 hours'")
    for (service, code, ms, _), opened in zip(results, states):
        up.labels(service).set(200 <= code < 300)
        duration.labels(service).set(ms / 1000)
        active.labels(service).set(opened)
        last.labels(service).set_to_current_time()
    cpu.set(psutil.cpu_percent())
    memory.set(psutil.virtual_memory().percent)
    disk.set(psutil.disk_usage("/").percent)


async def collect():
    tick = 0
    async with httpx.AsyncClient(timeout=1.7, trust_env=False) as client:
        while True:
            started = time.monotonic()
            try:
                results = await asyncio.gather(*(probe(client, s) for s in Service))
                await asyncio.to_thread(persist, results, tick % 300 == 0)
                tick += 1
            except Exception:
                logger.exception("Probe cycle failed")
            await asyncio.sleep(max(0.1, 2 - (time.monotonic() - started)))
