from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Dock, IdempotencyRecord, OutboxEvent, Pallet, StorageCell, Truck
from .schemas import KpiSummary


async def compute_kpis(db: AsyncSession, warehouse_id: int) -> KpiSummary:
    cell_row = (
        await db.execute(
            select(
                func.count(StorageCell.id),
                func.coalesce(func.sum(case((StorageCell.occupied.is_(True), 1), else_=0)), 0),
            ).where(StorageCell.warehouse_id == warehouse_id)
        )
    ).one()
    total_cells = int(cell_row[0] or 0)
    occupied_cells = int(cell_row[1] or 0)
    occupancy_pct = round((occupied_cells / total_cells) * 100, 1) if total_cells else 0.0

    dock_row = (
        await db.execute(
            select(
                func.count(Dock.id),
                func.coalesce(func.sum(case((Dock.status == "free", 1), else_=0)), 0),
            ).where(Dock.warehouse_id == warehouse_id)
        )
    ).one()
    total_docks = int(dock_row[0] or 0)
    free_docks = int(dock_row[1] or 0)

    active_trucks = int(
        (
            await db.scalar(
                select(func.count(Truck.id)).where(
                    Truck.warehouse_id == warehouse_id,
                    Truck.status != "departed",
                )
            )
        )
        or 0
    )

    total_units = int(
        (
            await db.scalar(
                select(func.coalesce(func.sum(Pallet.qty), 0)).where(Pallet.warehouse_id == warehouse_id)
            )
        )
        or 0
    )

    return KpiSummary(
        total_cells=total_cells,
        occupied_cells=occupied_cells,
        occupancy_pct=occupancy_pct,
        free_docks=free_docks,
        total_docks=total_docks,
        active_trucks=active_trucks,
        total_units=total_units,
    )


def enqueue_outbox(
    db: AsyncSession,
    *,
    event_type: str,
    entity_type: str,
    entity_id: int,
    payload: dict[str, Any],
    patch: dict[str, Any],
    actor_username: str | None = None,
) -> OutboxEvent:
    ev = OutboxEvent(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_username=actor_username,
        payload=payload,
        patch=patch,
        status="pending",
    )
    db.add(ev)
    return ev


async def get_idempotency_record(db: AsyncSession, key: str | None) -> IdempotencyRecord | None:
    if not key:
        return None
    return await db.scalar(select(IdempotencyRecord).where(IdempotencyRecord.key == key))


def save_idempotency(
    db: AsyncSession,
    *,
    key: str | None,
    method: str,
    path: str,
    status_code: int,
    response_body: dict[str, Any],
) -> None:
    if not key:
        return
    db.add(
        IdempotencyRecord(
            key=key,
            method=method,
            path=path,
            status_code=status_code,
            response_body=response_body,
        )
    )
