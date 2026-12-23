from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket

from .config import settings
from .metrics import WS_CONNECTIONS

logger = logging.getLogger("waretwin.live_hub")


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)
            WS_CONNECTIONS.set(len(self._clients))

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)
            WS_CONNECTIONS.set(len(self._clients))

    async def broadcast_text(self, message: str) -> None:
        async with self._lock:
            clients = list(self._clients)
        dead: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.discard(ws)
                WS_CONNECTIONS.set(len(self._clients))


class RedisLiveHub:
    """API-side Redis Pub/Sub subscriber that fans out worker events to WebSockets."""

    def __init__(self) -> None:
        self.ws_manager = ConnectionManager()
        self.redis: aioredis.Redis | None = None
        self.redis_ready: bool = False
        self._task: asyncio.Task[Any] | None = None
        self._stopping = False

    async def start(self) -> None:
        self._stopping = False
        self.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        try:
            await self.redis.ping()
            self.redis_ready = True
        except Exception as exc:
            logger.warning("Redis ping failed on startup: %s", exc)
            self.redis_ready = False

        self._task = asyncio.create_task(self._redis_listener_loop(), name="redis-pubsub-loop")

    async def stop(self) -> None:
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self.redis is not None:
            try:
                await self.redis.aclose()
            except Exception:
                pass
            self.redis = None

    async def get_worker_heartbeat(self) -> tuple[str, str]:
        """Returns (worker_status, kafka_status) from Redis heartbeat key."""
        if self.redis is None:
            return ("degraded", "degraded")
        try:
            raw = await self.redis.get(settings.worker_heartbeat_key)
            if not raw:
                return ("degraded", "degraded")
            data = json.loads(raw)
            return (str(data.get("worker", "degraded")), str(data.get("kafka", "degraded")))
        except Exception as exc:
            logger.warning("Failed reading worker heartbeat: %s", exc)
            return ("degraded", "degraded")

    async def _redis_listener_loop(self) -> None:
        while not self._stopping:
            if self.redis is None:
                await asyncio.sleep(2.0)
                continue
            pubsub = self.redis.pubsub()
            try:
                await pubsub.subscribe(settings.redis_channel)
                self.redis_ready = True
                async for message in pubsub.listen():
                    if self._stopping:
                        break
                    if message.get("type") == "message":
                        data = message.get("data")
                        if isinstance(data, str):
                            await self.ws_manager.broadcast_text(data)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Redis listener loop error, retrying: %s", exc)
                self.redis_ready = False
                await asyncio.sleep(2.0)
            finally:
                try:
                    await pubsub.unsubscribe(settings.redis_channel)
                    await pubsub.aclose()
                except Exception:
                    pass


live_hub = RedisLiveHub()
