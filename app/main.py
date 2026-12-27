import asyncio
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from . import monitor as m
from .targets import Mode, Service


@asynccontextmanager
async def lifespan(app):
    m.initialize()
    task = asyncio.create_task(m.collect())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Pulse", lifespan=lifespan)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/simulate/{service}/{mode}")
async def simulate(service: Service, mode: Mode):
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=3) as client:
            result = await client.put(f"{m.TARGET}/{service}/{mode}")
            result.raise_for_status()
            return result.json()
    except httpx.HTTPError:
        raise HTTPException(503, "Simulator unavailable")


@app.get("/api/dashboard")
def dashboard():
    with m.connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        services = db.execute("""SELECT service, count(*) AS checks,
            count(*) FILTER (WHERE state='down') AS errors,
            round(100*avg((state!='down')::int),2) AS uptime,
            round(percentile_cont(.95) WITHIN GROUP (ORDER BY ms)) AS p95,
            extract(epoch FROM now()-max(checked))::float AS age
            FROM probes WHERE checked>now()-interval '1 hour'
            GROUP BY service ORDER BY service""").fetchall()
        for s in services:
            s["history"] = db.execute(
                """SELECT checked,ms,code,state,mode FROM probes WHERE service=%s
                 ORDER BY checked DESC LIMIT 60""",
                (s["service"],),
            ).fetchall()[::-1]
        incidents = db.execute(
            "SELECT * FROM incidents ORDER BY resolved IS NULL DESC,id DESC LIMIT 100"
        ).fetchall()
        alerts = db.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 20").fetchall()
        return {
            "services": services,
            "incidents": incidents,
            "alerts": alerts,
            "health": {
                k: round(g._value.get(), 1)
                for k, g in [("CPU", m.cpu), ("Memory", m.memory), ("Disk", m.disk)]
            },
        }


@app.get("/api/incidents/{iid}/report")
def report(iid: int):
    with m.connect() as db:
        row = db.execute(
            """SELECT *,round(extract(epoch FROM coalesce(resolved,now())-started),1) AS seconds FROM incidents WHERE id=%s""",
            (iid,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Incident not found")
        alerts = db.execute(
            "SELECT sent,message FROM alerts WHERE incident=%s ORDER BY id", (iid,)
        ).fetchall()
    content = f"""# Pulse incident {iid} · {row["service"].title()}

- First symptom at {row["started"]}
- Alert triggered at {row["detected"]}
- Trigger was {row["cause"]}
- Recovery confirmed at {row["resolved"] or "pending"}
- Observed duration of {row["seconds"]} seconds
- {row["failures"]} failed probes and {row["slow"]} slow responses
- Peak latency of {row["peak"]} ms

## Alert timeline

""" + "\n".join(f"- {a['sent']} · {a['message']}" for a in alerts)
    return Response(
        content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="incident-{iid}.md"'},
    )


app.mount("/", StaticFiles(directory="public", html=True))
