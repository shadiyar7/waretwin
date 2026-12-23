from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, status
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import decode_access_token, get_current_user, require_roles
from ..db import get_db
from ..events import live_hub
from ..models import (
    AgvRobot,
    AsnNotice,
    AuditEvent,
    Dock,
    IotSensor,
    OutboundOrder,
    OutboxEvent,
    Pallet,
    StockMovement,
    StorageCell,
    Truck,
    User,
    Warehouse,
    WarehouseZone,
)
from ..outbox import compute_kpis, enqueue_outbox, get_idempotency_record, save_idempotency
from ..schemas import (
    AgvRobotOut,
    AsnNoticeOut,
    AuditEventOut,
    DockActionRequest,
    DockAssignRequest,
    DockOut,
    HealthResponse,
    IotSensorOut,
    LivePatchPayload,
    OutboundOrderOut,
    PalletMoveRequest,
    PalletOut,
    StockMovementOut,
    StorageCellOut,
    TruckAdvanceRequest,
    TruckCreateRequest,
    TruckOut,
    WarehouseOut,
    WarehouseSnapshot,
    WarehouseZoneOut,
)

router = APIRouter()


async def _get_warehouse(db: AsyncSession) -> Warehouse:
    wh = await db.scalar(select(Warehouse).order_by(Warehouse.id).limit(1))
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not initialized")
    return wh


async def _check_idempotency(
    db: AsyncSession,
    idempotency_key: str | None,
    request: Request,
) -> JSONResponse | None:
    if not idempotency_key:
        return None
    rec = await get_idempotency_record(db, idempotency_key)
    if rec is None:
        return None
    if rec.method != request.method or rec.path != request.url.path:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key уже использован для другого запроса",
        )
    return JSONResponse(status_code=rec.status_code, content=rec.response_body)


@router.get("/metrics", include_in_schema=False)
async def prometheus_metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
async def health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    pg_status = "ok"
    outbox_pending = 0
    try:
        await db.execute(text("SELECT 1"))
        outbox_pending = int(
            (await db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "pending"))) or 0
        )
    except Exception as exc:
        pg_status = f"error: {exc}"

    redis_status = "degraded"
    if live_hub.redis is not None:
        try:
            await live_hub.redis.ping()
            redis_status = "ok"
        except Exception as exc:
            redis_status = f"error: {exc}"

    worker_status, kafka_status = await live_hub.get_worker_heartbeat()
    overall = (
        "ok"
        if pg_status == "ok" and redis_status == "ok" and kafka_status == "ok" and worker_status == "ok"
        else "degraded"
    )
    return HealthResponse(
        status=overall,
        postgres=pg_status,
        redis=redis_status,
        kafka=kafka_status,
        worker=worker_status,
        outbox_pending=outbox_pending,
    )


@router.get("/api/v1/warehouse/snapshot", response_model=WarehouseSnapshot, tags=["warehouse"])
async def get_snapshot(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WarehouseSnapshot:
    wh = await _get_warehouse(db)
    zones = list(await db.scalars(select(WarehouseZone).where(WarehouseZone.warehouse_id == wh.id).order_by(WarehouseZone.code)))
    docks = list(await db.scalars(select(Dock).where(Dock.warehouse_id == wh.id).order_by(Dock.bay_index)))
    cells = list(await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id).order_by(StorageCell.code)))
    pallets_stmt = select(Pallet).where(Pallet.warehouse_id == wh.id).order_by(Pallet.code)
    asns_stmt = select(AsnNotice).where(AsnNotice.warehouse_id == wh.id).order_by(desc(AsnNotice.id))
    orders_stmt = select(OutboundOrder).where(OutboundOrder.warehouse_id == wh.id).order_by(desc(OutboundOrder.id))
    moves_stmt = select(StockMovement).where(StockMovement.warehouse_id == wh.id).order_by(desc(StockMovement.id)).limit(30)

    if user.role == "client":
        pallets_stmt = pallets_stmt.where(Pallet.tenant_id == user.tenant_id)
        asns_stmt = asns_stmt.where(AsnNotice.tenant_id == user.tenant_id)
        orders_stmt = orders_stmt.where(OutboundOrder.tenant_id == user.tenant_id)
        moves_stmt = moves_stmt.where(StockMovement.tenant_id == user.tenant_id)

    pallets = list(await db.scalars(pallets_stmt))
    trucks = list(
        await db.scalars(
            select(Truck)
            .where(Truck.warehouse_id == wh.id, Truck.status != "departed")
            .order_by(Truck.id)
        )
    )
    agvs = list(await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == wh.id).order_by(AgvRobot.code)))
    sensors = list(
        await db.scalars(select(IotSensor).where(IotSensor.warehouse_id == wh.id).order_by(IotSensor.zone_code))
    )
    asns = list(await db.scalars(asns_stmt))
    orders = list(await db.scalars(orders_stmt))
    movements = list(await db.scalars(moves_stmt))
    audits = list(await db.scalars(select(AuditEvent).order_by(desc(AuditEvent.id)).limit(25)))
    kpis = await compute_kpis(db, wh.id)

    return WarehouseSnapshot(
        warehouse=WarehouseOut.model_validate(wh),
        zones=[WarehouseZoneOut.model_validate(z) for z in zones],
        docks=[DockOut.model_validate(d) for d in docks],
        cells=[StorageCellOut.model_validate(c) for c in cells],
        pallets=[PalletOut.model_validate(p) for p in pallets],
        trucks=[TruckOut.model_validate(t) for t in trucks],
        agvs=[AgvRobotOut.model_validate(a) for a in agvs],
        sensors=[IotSensorOut.model_validate(s) for s in sensors],
        asn_notices=[AsnNoticeOut.model_validate(a) for a in asns],
        outbound_orders=[OutboundOrderOut.model_validate(o) for o in orders],
        stock_movements=[StockMovementOut.model_validate(m) for m in movements],
        audit_events=[AuditEventOut.model_validate(a) for a in audits],
        kpis=kpis,
    )


@router.post("/api/v1/pallets/{pallet_id}/move", response_model=PalletOut, tags=["pallets"])
async def move_pallet(
    pallet_id: int,
    body: PalletMoveRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher", "operator")),
    db: AsyncSession = Depends(get_db),
) -> PalletOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    pallet = await db.scalar(select(Pallet).where(Pallet.id == pallet_id).with_for_update())
    if not pallet:
        raise HTTPException(status_code=404, detail="Паллета не найдена")

    if pallet.frozen:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Паллета {pallet.code} заморожена (карантин) — перемещение заблокировано",
        )

    if pallet.version != body.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Конфликт версий: ожидалась v{body.expected_version}, актуальная v{pallet.version}",
        )

    if pallet.cell_id == body.target_cell_id:
        raise HTTPException(status_code=400, detail="Паллета уже находится в этой ячейке")

    target_cell = await db.scalar(
        select(StorageCell).where(StorageCell.id == body.target_cell_id).with_for_update()
    )
    if not target_cell:
        raise HTTPException(status_code=404, detail="Целевая ячейка не найдена")
    if target_cell.occupied:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Ячейка {target_cell.code} уже занята")

    # Zone temperature compatibility & per-tier weight validation
    target_zone = await db.scalar(
        select(WarehouseZone).where(
            WarehouseZone.warehouse_id == pallet.warehouse_id,
            WarehouseZone.code == target_cell.zone,
        )
    )
    if target_zone and target_zone.temp_regime != pallet.storage_regime:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Несовместимый температурный режим: паллета {pallet.code} ({pallet.storage_regime}) "
                f"нельзя поместить в зону {target_zone.code} ({target_zone.temp_regime})"
            ),
        )
    if pallet.weight_kg > target_cell.max_weight_kg:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Перегруз яруса: вес паллеты {pallet.weight_kg:.0f} кг превышает лимит "
                f"ячейки {target_cell.code} ({target_cell.max_weight_kg:.0f} кг)"
            ),
        )

    changed_cells: list[StorageCell] = []
    from_code = "STAGE"
    if pallet.cell_id is not None:
        src_cell = await db.scalar(
            select(StorageCell).where(StorageCell.id == pallet.cell_id).with_for_update()
        )
        if src_cell:
            src_cell.occupied = False
            from_code = src_cell.code
            changed_cells.append(src_cell)

    target_cell.occupied = True
    changed_cells.append(target_cell)

    pallet.cell_id = target_cell.id
    pallet.status = "stored"
    pallet.version += 1

    movement = StockMovement(
        warehouse_id=pallet.warehouse_id,
        movement_type="move",
        pallet_code=pallet.code,
        sku=pallet.sku,
        qty_delta=0,
        from_location=from_code,
        to_location=target_cell.code,
        ref_code="MANUAL-MOVE",
        tenant_id=pallet.tenant_id,
    )
    db.add(movement)

    await db.flush()
    await db.refresh(pallet)
    await db.refresh(movement)
    pallet_out = PalletOut.model_validate(pallet)
    movement_out = StockMovementOut.model_validate(movement)
    kpis = await compute_kpis(db, pallet.warehouse_id)

    patch = LivePatchPayload(
        pallet=pallet_out,
        cells=[StorageCellOut.model_validate(c) for c in changed_cells],
        movement=movement_out,
        kpis=kpis,
    ).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="pallet.moved",
        entity_type="pallet",
        entity_id=pallet.id,
        actor_username=user.username,
        payload={
            "pallet_code": pallet.code,
            "sku": pallet.sku,
            "from_cell": from_code,
            "to_cell": target_cell.code,
            "target_cell_id": target_cell.id,
            "version": pallet.version,
            "message": f"{pallet.code}: {from_code} → {target_cell.code}",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=pallet_out.model_dump(mode="json"),
    )
    await db.commit()
    return pallet_out


@router.post("/api/v1/docks/{dock_id}/assign", response_model=DockOut, tags=["docks"])
async def assign_dock(
    dock_id: int,
    body: DockAssignRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> DockOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    dock = await db.scalar(select(Dock).where(Dock.id == dock_id).with_for_update())
    if not dock:
        raise HTTPException(status_code=404, detail="Док не найден")
    if dock.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий дока")
    if dock.status != "free":
        raise HTTPException(status_code=409, detail=f"Док {dock.code} недоступен ({dock.status})")

    truck = await db.scalar(select(Truck).where(Truck.id == body.truck_id).with_for_update())
    if not truck:
        raise HTTPException(status_code=404, detail="Фура не найдена")
    if truck.status != "en_route":
        raise HTTPException(status_code=409, detail=f"Фура {truck.code} уже в статусе {truck.status}")

    dock.status = "occupied"
    dock.truck_id = truck.id
    dock.version += 1

    truck.status = "docked"
    truck.dock_id = dock.id
    truck.eta_minutes = 0
    truck.version += 1

    await db.flush()
    await db.refresh(dock)
    await db.refresh(truck)
    dock_out = DockOut.model_validate(dock)
    truck_out = TruckOut.model_validate(truck)
    kpis = await compute_kpis(db, dock.warehouse_id)

    patch = LivePatchPayload(dock=dock_out, truck=truck_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="dock.assigned",
        entity_type="dock",
        entity_id=dock.id,
        actor_username=user.username,
        payload={
            "dock_code": dock.code,
            "truck_id": truck.id,
            "truck_code": truck.code,
            "message": f"Фура {truck.code} поставлена в док {dock.code}",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=dock_out.model_dump(mode="json"),
    )
    await db.commit()
    return dock_out


@router.post("/api/v1/docks/{dock_id}/release", response_model=DockOut, tags=["docks"])
async def release_dock(
    dock_id: int,
    body: DockActionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> DockOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    dock = await db.scalar(select(Dock).where(Dock.id == dock_id).with_for_update())
    if not dock:
        raise HTTPException(status_code=404, detail="Док не найден")
    if dock.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий дока")
    if dock.status != "occupied":
        raise HTTPException(status_code=409, detail="Док не занят")

    released_truck: Truck | None = None
    if dock.truck_id is not None:
        released_truck = await db.scalar(select(Truck).where(Truck.id == dock.truck_id).with_for_update())
        if released_truck:
            released_truck.status = "departed"
            released_truck.dock_id = None
            released_truck.pallets_done = released_truck.pallets_total
            released_truck.version += 1

    dock.status = "free"
    dock.truck_id = None
    dock.version += 1

    await db.flush()
    await db.refresh(dock)
    if released_truck:
        await db.refresh(released_truck)

    dock_out = DockOut.model_validate(dock)
    truck_out = TruckOut.model_validate(released_truck) if released_truck else None
    kpis = await compute_kpis(db, dock.warehouse_id)

    patch = LivePatchPayload(dock=dock_out, truck=truck_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="dock.released",
        entity_type="dock",
        entity_id=dock.id,
        actor_username=user.username,
        payload={
            "dock_code": dock.code,
            "truck_code": released_truck.code if released_truck else None,
            "message": f"Док {dock.code} освобождён"
            + (f" (уехала {released_truck.code})" if released_truck else ""),
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=dock_out.model_dump(mode="json"),
    )
    await db.commit()
    return dock_out


@router.patch("/api/v1/docks/{dock_id}/maintenance", response_model=DockOut, tags=["docks"])
async def toggle_dock_maintenance(
    dock_id: int,
    body: DockActionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> DockOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    dock = await db.scalar(select(Dock).where(Dock.id == dock_id).with_for_update())
    if not dock:
        raise HTTPException(status_code=404, detail="Док не найден")
    if dock.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий дока")
    if dock.status == "occupied":
        raise HTTPException(status_code=409, detail="Нельзя закрыть занятый док на ремонт")

    dock.status = "maintenance" if dock.status == "free" else "free"
    dock.version += 1

    await db.flush()
    await db.refresh(dock)
    dock_out = DockOut.model_validate(dock)
    kpis = await compute_kpis(db, dock.warehouse_id)

    patch = LivePatchPayload(dock=dock_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="dock.maintenance_toggled",
        entity_type="dock",
        entity_id=dock.id,
        actor_username=user.username,
        payload={
            "dock_code": dock.code,
            "status": dock.status,
            "message": f"Док {dock.code}: режим {'ТО / закрыт' if dock.status == 'maintenance' else 'свободен'}",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=dock_out.model_dump(mode="json"),
    )
    await db.commit()
    return dock_out


@router.post("/api/v1/trucks", response_model=TruckOut, status_code=201, tags=["trucks"])
async def dispatch_truck(
    body: TruckCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> TruckOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    wh = await _get_warehouse(db)
    last_id = (await db.scalar(select(Truck.id).order_by(desc(Truck.id)).limit(1))) or 0
    code = f"TRK-{401 + last_id}"
    truck = Truck(
        warehouse_id=wh.id,
        code=code,
        carrier=body.carrier,
        plate=body.plate,
        status="en_route",
        pallets_total=body.pallets_total,
        pallets_done=0,
        eta_minutes=12,
    )
    db.add(truck)
    await db.flush()
    await db.refresh(truck)

    truck_out = TruckOut.model_validate(truck)
    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(truck=truck_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="truck.dispatched",
        entity_type="truck",
        entity_id=truck.id,
        actor_username=user.username,
        payload={
            "truck_code": truck.code,
            "carrier": truck.carrier,
            "message": f"Рейс {truck.code} ({truck.carrier}) направлен на склад",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=201,
        response_body=truck_out.model_dump(mode="json"),
    )
    await db.commit()
    return truck_out


@router.post("/api/v1/trucks/{truck_id}/advance", response_model=TruckOut, tags=["trucks"])
async def advance_truck(
    truck_id: int,
    body: TruckAdvanceRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> TruckOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    truck = await db.scalar(select(Truck).where(Truck.id == truck_id).with_for_update())
    if not truck:
        raise HTTPException(status_code=404, detail="Фура не найдена")
    if truck.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий фуры")

    changed_dock: Dock | None = None
    if truck.status == "en_route":
        changed_dock = await db.scalar(
            select(Dock)
            .where(Dock.warehouse_id == truck.warehouse_id, Dock.status == "free")
            .order_by(Dock.bay_index)
            .limit(1)
            .with_for_update()
        )
        if not changed_dock:
            raise HTTPException(status_code=409, detail="Нет свободных доков для постановки фуры")
        changed_dock.status = "occupied"
        changed_dock.truck_id = truck.id
        changed_dock.version += 1
        truck.status = "docked"
        truck.dock_id = changed_dock.id
        truck.eta_minutes = 0
        msg = f"Фура {truck.code} заехала в док {changed_dock.code}"
    elif truck.status == "docked":
        truck.status = "unloading"
        truck.pallets_done = max(1, truck.pallets_total // 2)
        msg = f"Фура {truck.code}: начата разгрузка ({truck.pallets_done}/{truck.pallets_total})"
    elif truck.status == "unloading":
        if truck.dock_id is not None:
            changed_dock = await db.scalar(select(Dock).where(Dock.id == truck.dock_id).with_for_update())
            if changed_dock:
                changed_dock.status = "free"
                changed_dock.truck_id = None
                changed_dock.version += 1
        truck.status = "departed"
        truck.dock_id = None
        truck.pallets_done = truck.pallets_total
        msg = f"Фура {truck.code} разгружена и покинула территорию"
    else:
        raise HTTPException(status_code=409, detail="Фура уже покинула склад")

    truck.version += 1
    await db.flush()
    await db.refresh(truck)
    if changed_dock:
        await db.refresh(changed_dock)

    truck_out = TruckOut.model_validate(truck)
    dock_out = DockOut.model_validate(changed_dock) if changed_dock else None
    kpis = await compute_kpis(db, truck.warehouse_id)
    patch = LivePatchPayload(truck=truck_out, dock=dock_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="truck.updated",
        entity_type="truck",
        entity_id=truck.id,
        actor_username=user.username,
        payload={
            "truck_code": truck.code,
            "status": truck.status,
            "dock_id": truck.dock_id,
            "message": msg,
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=truck_out.model_dump(mode="json"),
    )
    await db.commit()
    return truck_out


@router.websocket("/ws/warehouse")
async def warehouse_ws(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        decode_access_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return

    await live_hub.ws_manager.connect(websocket)
    try:
        await websocket.send_json({"event_type": "ws.connected", "payload": {"message": "WebSocket подключен к Redis Pub/Sub"}})
        while True:
            text_msg = await websocket.receive_text()
            if text_msg == "ping":
                await websocket.send_json({"event_type": "ws.pong"})
    except WebSocketDisconnect:
        await live_hub.ws_manager.disconnect(websocket)
    except Exception:
        await live_hub.ws_manager.disconnect(websocket)
