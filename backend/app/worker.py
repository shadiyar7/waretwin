from __future__ import annotations

import asyncio
import json
import logging
import signal
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .config import settings
from .db import async_session_factory, engine
from .logging_config import configure_logging
from .metrics import KAFKA_CONSUMED_TOTAL, OUTBOX_PUBLISHED_TOTAL
from .models import AuditEvent, OutboxEvent

configure_logging()
logger = logging.getLogger("waretwin.worker")


class WarehouseWorker:
    def __init__(self) -> None:
        self.redis: aioredis.Redis | None = None
        self.producer: AIOKafkaProducer | None = None
        self.consumer: AIOKafkaConsumer | None = None
        self.kafka_ready = False
        self.stopping = asyncio.Event()

    async def start(self) -> None:
        self.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        await self._connect_kafka_with_retries()

        tasks = [
            asyncio.create_task(self.heartbeat_loop(), name="worker-heartbeat"),
            asyncio.create_task(self.outbox_relay_loop(), name="worker-outbox-relay"),
            asyncio.create_task(self.kafka_consumer_loop(), name="worker-kafka-consumer"),
        ]
        await self.stopping.wait()

        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.shutdown()

    async def _connect_kafka_with_retries(self) -> None:
        for attempt in range(1, 21):
            if self.stopping.is_set():
                return
            try:
                producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap_servers)
                await producer.start()
                consumer = AIOKafkaConsumer(
                    settings.kafka_topic,
                    bootstrap_servers=settings.kafka_bootstrap_servers,
                    group_id="waretwin-worker-v1",
                    enable_auto_commit=False,
                    auto_offset_reset="earliest",
                )
                await consumer.start()
                self.producer = producer
                self.consumer = consumer
                self.kafka_ready = True
                logger.info("Worker connected to Kafka (%s)", settings.kafka_bootstrap_servers)
                return
            except Exception as exc:
                logger.warning("Worker waiting for Kafka (%d/20): %s", attempt, exc)
                await asyncio.sleep(2.0)
        raise RuntimeError("Kafka unreachable from worker after 20 attempts")

    async def shutdown(self) -> None:
        if self.consumer is not None:
            try:
                await self.consumer.stop()
            except Exception:
                pass
        if self.producer is not None:
            try:
                await self.producer.stop()
            except Exception:
                pass
        if self.redis is not None:
            try:
                await self.redis.aclose()
            except Exception:
                pass
        await engine.dispose()
        logger.info("Worker shut down cleanly")

    async def heartbeat_loop(self) -> None:
        while not self.stopping.is_set():
            if self.redis is not None:
                try:
                    payload = json.dumps(
                        {
                            "worker": "ok",
                            "kafka": "ok" if self.kafka_ready else "degraded",
                            "ts": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                    await self.redis.set(settings.worker_heartbeat_key, payload, ex=20)
                except Exception as exc:
                    logger.warning("Heartbeat write failed: %s", exc)
            await asyncio.sleep(5.0)

    async def outbox_relay_loop(self) -> None:
        while not self.stopping.is_set():
            did_work = False
            if self.producer is not None and self.kafka_ready:
                try:
                    async with async_session_factory() as session:
                        rows = list(
                            await session.scalars(
                                select(OutboxEvent)
                                .where(OutboxEvent.status == "pending")
                                .order_by(OutboxEvent.id)
                                .limit(50)
                                .with_for_update(skip_locked=True)
                            )
                        )
                        if rows:
                            did_work = True
                            for row in rows:
                                envelope = {
                                    "event_id": row.event_id,
                                    "event_type": row.event_type,
                                    "entity_type": row.entity_type,
                                    "entity_id": row.entity_id,
                                    "actor_username": row.actor_username,
                                    "payload": row.payload,
                                    "patch": row.patch,
                                    "created_at": row.created_at.isoformat(),
                                }
                                try:
                                    key = f"{row.entity_type}:{row.entity_id}".encode("utf-8")
                                    raw = json.dumps(envelope, default=str).encode("utf-8")
                                    await self.producer.send_and_wait(settings.kafka_topic, raw, key=key)
                                    row.status = "sent"
                                    row.published_at = datetime.now(timezone.utc)
                                    OUTBOX_PUBLISHED_TOTAL.inc()
                                except Exception as exc:
                                    row.attempts += 1
                                    row.last_error = str(exc)[:500]
                                    if row.attempts >= 10:
                                        row.status = "failed"
                                    logger.error("Outbox publish failed id=%s: %s", row.id, exc)
                            await session.commit()
                except Exception as exc:
                    logger.exception("Outbox relay iteration failed: %s", exc)
            await asyncio.sleep(0.05 if did_work else settings.outbox_poll_interval_sec)

    async def kafka_consumer_loop(self) -> None:
        if self.consumer is None:
            return
        try:
            async for msg in self.consumer:
                if self.stopping.is_set():
                    break
                await self._handle_kafka_message(msg)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Kafka consumer loop crashed: %s", exc)
            self.kafka_ready = False

    async def _handle_kafka_message(self, msg: Any) -> None:
        assert self.consumer is not None
        try:
            envelope = json.loads(msg.value.decode("utf-8"))
            event_id = str(envelope["event_id"])
            event_type = str(envelope["event_type"])
            entity_type = str(envelope["entity_type"])
            entity_id = int(envelope["entity_id"])
            actor_username = envelope.get("actor_username")
            payload = envelope.get("payload") or {}
            patch = envelope.get("patch") or {}
        except Exception as exc:
            await self._send_to_dlq(msg, f"Malformed payload: {exc}")
            KAFKA_CONSUMED_TOTAL.labels("unknown", "dlq").inc()
            await self.consumer.commit()
            return

        try:
            created_at = datetime.now(timezone.utc)
            async with async_session_factory() as session:
                stmt = (
                    pg_insert(AuditEvent)
                    .values(
                        event_id=event_id,
                        event_type=event_type,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        actor_username=actor_username,
                        payload=payload,
                        created_at=created_at,
                    )
                    .on_conflict_do_nothing(index_elements=["event_id"])
                    .returning(AuditEvent.id, AuditEvent.created_at)
                )
                row = (await session.execute(stmt)).first()
                await session.commit()

            if row is None:
                KAFKA_CONSUMED_TOTAL.labels(event_type, "duplicate").inc()
                await self.consumer.commit()
                return

            audit_id, audit_created_at = row[0], row[1]
            live_msg = json.dumps(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "audit_event": {
                        "id": audit_id,
                        "event_id": event_id,
                        "event_type": event_type,
                        "entity_type": entity_type,
                        "entity_id": entity_id,
                        "actor_username": actor_username,
                        "payload": payload,
                        "created_at": audit_created_at.isoformat(),
                    },
                    "patch": patch,
                },
                default=str,
            )
            if self.redis is not None:
                await self.redis.publish(settings.redis_channel, live_msg)

            KAFKA_CONSUMED_TOTAL.labels(event_type, "ok").inc()
            await self.consumer.commit()
        except Exception as exc:
            logger.exception("Processing Kafka event failed, routing to DLQ: %s", exc)
            await self._send_to_dlq(msg, str(exc))
            KAFKA_CONSUMED_TOTAL.labels(event_type, "dlq").inc()
            await self.consumer.commit()

    async def _send_to_dlq(self, msg: Any, error: str) -> None:
        if self.producer is None:
            return
        try:
            dlq_payload = json.dumps(
                {
                    "topic": msg.topic,
                    "partition": msg.partition,
                    "offset": msg.offset,
                    "error": error[:1000],
                    "original_value": msg.value.decode("utf-8", errors="replace"),
                    "failed_at": datetime.now(timezone.utc).isoformat(),
                }
            ).encode("utf-8")
            await self.producer.send_and_wait(settings.kafka_dlq_topic, dlq_payload)
        except Exception as dlq_exc:
            logger.error("Failed sending message to DLQ: %s", dlq_exc)


async def main() -> None:
    worker = WarehouseWorker()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, worker.stopping.set)
    await worker.start()


if __name__ == "__main__":
    asyncio.run(main())
