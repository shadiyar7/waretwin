from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user, require_roles
from ..db import get_db
from ..models import StorageCell, User, WarehouseZone
from ..outbox import compute_kpis, enqueue_outbox, save_idempotency
from ..schemas import (
    LivePatchPayload,
    RackCreateRequest,
    StorageCellOut,
    WarehouseZoneOut,
    ZoneUpdateRequest,
)
from .warehouse import _check_idempotency, _get_warehouse

router = APIRouter()


@router.get("/api/v1/layout/zones", response_model=list[WarehouseZoneOut], tags=["layout"])
async def list_zones(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WarehouseZoneOut]:
    wh = await _get_warehouse(db)
    rows = list(await db.scalars(select(WarehouseZone).where(WarehouseZone.warehouse_id == wh.id).order_by(WarehouseZone.code)))
    return [WarehouseZoneOut.model_validate(z) for z in rows]


@router.patch("/api/v1/layout/zones/{zone_id}", response_model=WarehouseZoneOut, tags=["layout"])
async def update_zone(
    zone_id: int,
    body: ZoneUpdateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> WarehouseZoneOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    zone = await db.scalar(select(WarehouseZone).where(WarehouseZone.id == zone_id).with_for_update())
    if not zone:
        raise HTTPException(status_code=404, detail="Зона не найдена")

    if body.name is not None:
        zone.name = body.name.strip()
    if body.temp_regime is not None:
        zone.temp_regime = body.temp_regime
    if body.max_weight_kg is not None:
        zone.max_weight_kg = body.max_weight_kg

    await db.flush()
    await db.refresh(zone)
    out = WarehouseZoneOut.model_validate(zone)
    kpis = await compute_kpis(db, zone.warehouse_id)
    patch = LivePatchPayload(kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="layout.updated",
        entity_type="zone",
        entity_id=zone.id,
        actor_username=user.username,
        payload={"zone_code": zone.code, "temp_regime": zone.temp_regime, "message": f"Зона {zone.code}: режим {zone.temp_regime}, лимит {zone.max_weight_kg:.0f} кг"},
        patch=patch,
    )
    save_idempotency(db, key=idempotency_key, method=request.method, path=request.url.path, status_code=200, response_body=out.model_dump(mode="json"))
    await db.commit()
    return out


@router.post("/api/v1/layout/racks", response_model=list[StorageCellOut], status_code=201, tags=["layout"])
async def add_rack_bay(
    body: RackCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> list[StorageCellOut] | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    wh = await _get_warehouse(db)
    zone_code = body.zone.upper().strip()
    level_specs = [(1, 0.45, 1000.0), (2, 2.95, 750.0), (3, 5.45, 500.0)]

    new_cells: list[StorageCell] = []
    for level, y, max_w in level_specs:
        code = f"{zone_code}-{body.aisle}{body.bay}-0{level}"
        exists = await db.scalar(select(StorageCell.id).where(StorageCell.code == code))
        if exists:
            raise HTTPException(status_code=409, detail=f"Ячейка {code} уже существует")
        new_cells.append(
            StorageCell(
                warehouse_id=wh.id,
                code=code,
                zone=zone_code,
                aisle=body.aisle,
                bay=body.bay,
                level=level,
                x=body.x,
                y=y,
                z=body.z,
                max_weight_kg=max_w,
                occupied=False,
            )
        )
    db.add_all(new_cells)
    await db.flush()
    outs = [StorageCellOut.model_validate(c) for c in new_cells]
    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(cells=outs, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="layout.updated",
        entity_type="warehouse",
        entity_id=wh.id,
        actor_username=user.username,
        payload={"message": f"Добавлена стеллажная секция {zone_code}-{body.aisle}{body.bay} (+3 ячейки)"},
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=201,
        response_body=[o.model_dump(mode="json") for o in outs],  # type: ignore[arg-type]
    )
    await db.commit()
    return outs


@router.delete("/api/v1/layout/cells/{cell_id}", tags=["layout"])
async def delete_empty_cell(
    cell_id: int,
    user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    cell = await db.scalar(select(StorageCell).where(StorageCell.id == cell_id).with_for_update())
    if not cell:
        raise HTTPException(status_code=404, detail="Ячейка не найдена")
    if cell.occupied:
        raise HTTPException(status_code=409, detail=f"Ячейка {cell.code} занята — сначала переместите паллету")

    wh_id = cell.warehouse_id
    code = cell.code
    await db.delete(cell)
    await db.flush()
    kpis = await compute_kpis(db, wh_id)
    enqueue_outbox(
        db,
        event_type="layout.updated",
        entity_type="cell",
        entity_id=cell_id,
        actor_username=user.username,
        payload={"message": f"Удалена пустая ячейка {code}"},
        patch=LivePatchPayload(kpis=kpis).model_dump(mode="json", exclude_none=True),
    )
    await db.commit()
    return JSONResponse(status_code=200, content={"deleted": code})
