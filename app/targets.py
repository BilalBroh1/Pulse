import asyncio
import random
import time
from enum import StrEnum

from fastapi import FastAPI, Response


class Service(StrEnum):
    gateway = "gateway"
    payments = "payments"
    inventory = "inventory"


class Mode(StrEnum):
    healthy = "healthy"
    outage = "outage"
    slow = "slow"


app = FastAPI()
faults = {}


@app.put("/{service}/{mode}")
async def simulate(service: Service, mode: Mode):
    faults[service] = (mode, time.monotonic() + 60)
    return {"mode": mode}


@app.get("/{service}")
async def check(service: Service, response: Response):
    mode, until = faults.get(service, (Mode.healthy, 0))
    if time.monotonic() >= until:
        mode = Mode.healthy
    delay = {Service.gateway: 0.035, Service.payments: 0.11, Service.inventory: 0.07}[
        service
    ]
    await asyncio.sleep(
        (0.85 if mode == Mode.slow else delay) + random.uniform(0, 0.04)
    )
    if mode == Mode.outage:
        response.status_code = 503
    return {"mode": mode}
