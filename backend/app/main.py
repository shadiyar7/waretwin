from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import async_session_factory, engine
from .events import live_hub
from .logging_config import configure_logging, request_id_var
from .metrics import HTTP_REQUEST_DURATION, HTTP_REQUESTS_TOTAL
from .routers.ai_ops import router as ai_ops_router
from .routers.auth import router as auth_router
from .routers.billing import router as billing_router
from .routers.enterprise_io import router as enterprise_io_router
from .routers.layout import router as layout_router
from .routers.operations import router as operations_router
from .routers.warehouse import router as warehouse_router
from .seed import seed_business_core, seed_enterprise_data, seed_if_empty, seed_iot_and_integrations

configure_logging()
logger = logging.getLogger("waretwin.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Schema is managed strictly by Alembic (`alembic upgrade head`).
    async with async_session_factory() as session:
        await seed_if_empty(session)
        await seed_enterprise_data(session)
        await seed_business_core(session)
        await seed_iot_and_integrations(session)

    await live_hub.start()
    try:
        yield
    finally:
        await live_hub.stop()
        await engine.dispose()


app = FastAPI(
    title="WareTwin 3D WMS API",
    version="1.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:12]
    token = request_id_var.set(req_id)
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        path_label = getattr(route, "path", request.url.path)
        if path_label != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(request.method, path_label, str(status_code)).inc()
            HTTP_REQUEST_DURATION.labels(request.method, path_label).observe(elapsed)
            logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, status_code, elapsed * 1000)
        request_id_var.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(ai_ops_router)
app.include_router(billing_router)
app.include_router(enterprise_io_router)
app.include_router(layout_router)
app.include_router(warehouse_router)
app.include_router(operations_router)
