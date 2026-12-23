from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user, require_roles
from ..db import get_db
from ..models import (
    AgvRobot,
    AsnNotice,
    Dock,
    OutboundOrder,
    Pallet,
    StockMovement,
    StorageCell,
    Truck,
    User,
    Warehouse,
    WarehouseZone,
)
from ..outbox import compute_kpis, enqueue_outbox, save_idempotency
from ..schemas import (
    AbcBreakdown,
    AgvRobotOut,
    AnalyticsOverview,
    AsnActionRequest,
    AsnCreateRequest,
    AsnNoticeOut,
    DockOut,
    FailureSimRequest,
    LivePatchPayload,
    OrderActionRequest,
    OrderCreateRequest,
    OutboundOrderOut,
    PalletAdjustRequest,
    PalletFreezeRequest,
    PalletOut,
    StockMovementOut,
    StorageCellOut,
    TruckOut,
    ZoneUtilization,
)
from .warehouse import _check_idempotency, _get_warehouse

router = APIRouter()


@router.patch("/api/v1/pallets/{pallet_id}/freeze", response_model=PalletOut, tags=["inventory"])
async def freeze_pallet(
    pallet_id: int,
    body: PalletFreezeRequest,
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
    if pallet.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий паллеты")

    pallet.frozen = body.frozen
    pallet.version += 1

    cell = (
        await db.scalar(select(StorageCell).where(StorageCell.id == pallet.cell_id))
        if pallet.cell_id
        else None
    )
    loc = cell.code if cell else "STAGE"
    movement = StockMovement(
        warehouse_id=pallet.warehouse_id,
        movement_type="freeze",
        pallet_code=pallet.code,
        sku=pallet.sku,
        qty_delta=0,
        from_location=loc,
        to_location="QUARANTINE" if body.frozen else loc,
        ref_code="QC-HOLD" if body.frozen else "QC-RELEASE",
        tenant_id=pallet.tenant_id,
    )
    db.add(movement)
    await db.flush()
    await db.refresh(pallet)
    await db.refresh(movement)

    pallet_out = PalletOut.model_validate(pallet)
    movement_out = StockMovementOut.model_validate(movement)
    kpis = await compute_kpis(db, pallet.warehouse_id)
    patch = LivePatchPayload(pallet=pallet_out, movement=movement_out, kpis=kpis).model_dump(
        mode="json", exclude_none=True
    )

    enqueue_outbox(
        db,
        event_type="pallet.frozen",
        entity_type="pallet",
        entity_id=pallet.id,
        actor_username=user.username,
        payload={
            "pallet_code": pallet.code,
            "frozen": pallet.frozen,
            "message": f"{pallet.code}: {'заморожена (карантин)' if pallet.frozen else 'снята с карантина'}",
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


@router.patch("/api/v1/pallets/{pallet_id}/adjust", response_model=PalletOut, tags=["inventory"])
async def adjust_pallet_qty(
    pallet_id: int,
    body: PalletAdjustRequest,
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
    if pallet.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий паллеты")

    delta = body.new_qty - pallet.qty
    pallet.qty = body.new_qty
    pallet.version += 1

    cell = (
        await db.scalar(select(StorageCell).where(StorageCell.id == pallet.cell_id))
        if pallet.cell_id
        else None
    )
    loc = cell.code if cell else "STAGE"
    movement = StockMovement(
        warehouse_id=pallet.warehouse_id,
        movement_type="adjust",
        pallet_code=pallet.code,
        sku=pallet.sku,
        qty_delta=delta,
        from_location=loc,
        to_location=loc,
        ref_code="INV-ADJ",
        tenant_id=pallet.tenant_id,
    )
    db.add(movement)
    await db.flush()
    await db.refresh(pallet)
    await db.refresh(movement)

    pallet_out = PalletOut.model_validate(pallet)
    movement_out = StockMovementOut.model_validate(movement)
    kpis = await compute_kpis(db, pallet.warehouse_id)
    patch = LivePatchPayload(pallet=pallet_out, movement=movement_out, kpis=kpis).model_dump(
        mode="json", exclude_none=True
    )

    enqueue_outbox(
        db,
        event_type="pallet.adjusted",
        entity_type="pallet",
        entity_id=pallet.id,
        actor_username=user.username,
        payload={
            "pallet_code": pallet.code,
            "qty": pallet.qty,
            "delta": delta,
            "message": f"{pallet.code}: инвентаризация ({delta:+d} → {pallet.qty} шт)",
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


@router.post("/api/v1/asn", response_model=AsnNoticeOut, status_code=201, tags=["inbound"])
async def create_asn(
    body: AsnCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> AsnNoticeOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    wh = await _get_warehouse(db)
    last_id = (await db.scalar(select(AsnNotice.id).order_by(desc(AsnNotice.id)).limit(1))) or 0
    asn = AsnNotice(
        warehouse_id=wh.id,
        code=f"ASN-{2001 + last_id}",
        supplier=body.supplier,
        sku=body.sku,
        sku_name=body.sku_name,
        expected_qty=body.expected_qty,
        received_qty=0,
        storage_regime=body.storage_regime,
        weight_kg=body.weight_kg,
        status="expected",
    )
    db.add(asn)
    await db.flush()
    await db.refresh(asn)

    asn_out = AsnNoticeOut.model_validate(asn)
    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(asn=asn_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="asn.created",
        entity_type="asn",
        entity_id=asn.id,
        actor_username=user.username,
        payload={
            "asn_code": asn.code,
            "supplier": asn.supplier,
            "message": f"Создана поставка {asn.code} ({asn.supplier})",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=201,
        response_body=asn_out.model_dump(mode="json"),
    )
    await db.commit()
    return asn_out


@router.post("/api/v1/asn/{asn_id}/arrive", response_model=AsnNoticeOut, tags=["inbound"])
async def arrive_asn(
    asn_id: int,
    body: AsnActionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> AsnNoticeOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    asn = await db.scalar(select(AsnNotice).where(AsnNotice.id == asn_id).with_for_update())
    if not asn:
        raise HTTPException(status_code=404, detail="Поставка ASN не найдена")
    if asn.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий ASN")
    if asn.status != "expected":
        raise HTTPException(status_code=409, detail=f"ASN {asn.code} уже в статусе {asn.status}")

    dock = await db.scalar(
        select(Dock).where(Dock.warehouse_id == asn.warehouse_id, Dock.status != "maintenance").order_by(Dock.bay_index).limit(1)
    )
    asn.status = "arrived"
    asn.dock_id = dock.id if dock else None
    asn.version += 1

    await db.flush()
    await db.refresh(asn)
    asn_out = AsnNoticeOut.model_validate(asn)
    kpis = await compute_kpis(db, asn.warehouse_id)
    patch = LivePatchPayload(asn=asn_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="asn.arrived",
        entity_type="asn",
        entity_id=asn.id,
        actor_username=user.username,
        payload={
            "asn_code": asn.code,
            "message": f"Поставка {asn.code} прибыла на приёмку",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=asn_out.model_dump(mode="json"),
    )
    await db.commit()
    return asn_out


@router.post("/api/v1/asn/{asn_id}/putaway", response_model=AsnNoticeOut, tags=["inbound"])
async def putaway_asn(
    asn_id: int,
    body: AsnActionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher", "operator")),
    db: AsyncSession = Depends(get_db),
) -> AsnNoticeOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    asn = await db.scalar(select(AsnNotice).where(AsnNotice.id == asn_id).with_for_update())
    if not asn:
        raise HTTPException(status_code=404, detail="Поставка ASN не найдена")
    if asn.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий ASN")
    if asn.status != "arrived":
        raise HTTPException(status_code=409, detail="Разместить можно только прибывшую поставку (arrived)")

    # Match zone temp_regime & tier weight limit for Putaway
    compat_zones = list(
        await db.scalars(
            select(WarehouseZone.code).where(
                WarehouseZone.warehouse_id == asn.warehouse_id,
                WarehouseZone.temp_regime == asn.storage_regime,
            )
        )
    )
    free_cell_stmt = select(StorageCell).where(
        StorageCell.warehouse_id == asn.warehouse_id,
        StorageCell.occupied.is_(False),
        StorageCell.max_weight_kg >= asn.weight_kg,
    )
    if compat_zones:
        free_cell_stmt = free_cell_stmt.where(StorageCell.zone.in_(compat_zones))
    free_cell = await db.scalar(free_cell_stmt.order_by(StorageCell.level, StorageCell.code).limit(1).with_for_update())
    if not free_cell:
        # Fallback to any free cell respecting weight limit if regime-specific zone is full
        free_cell = await db.scalar(
            select(StorageCell)
            .where(
                StorageCell.warehouse_id == asn.warehouse_id,
                StorageCell.occupied.is_(False),
                StorageCell.max_weight_kg >= asn.weight_kg,
            )
            .order_by(StorageCell.level, StorageCell.code)
            .limit(1)
            .with_for_update()
        )
    if not free_cell:
        raise HTTPException(status_code=409, detail="На складе нет подходящих свободных ячеек для размещения")

    last_pal_id = (await db.scalar(select(Pallet.id).order_by(desc(Pallet.id)).limit(1))) or 0
    pallet_code = f"PAL-{1001 + last_pal_id}"
    free_cell.occupied = True

    pallet = Pallet(
        warehouse_id=asn.warehouse_id,
        code=pallet_code,
        sku=asn.sku,
        sku_name=asn.sku_name,
        qty=asn.expected_qty,
        status="stored",
        cell_id=free_cell.id,
        tenant_id=asn.tenant_id,
        lot_number=f"LOT-{asn.code}",
        abc_class="A" if asn.sku in ("SKU-101", "SKU-309") else "B",
        storage_regime=asn.storage_regime,
        weight_kg=asn.weight_kg,
        frozen=False,
    )
    db.add(pallet)
    await db.flush()
    await db.refresh(pallet)

    asn.status = "putaway_done"
    asn.received_qty = asn.expected_qty
    asn.pallet_id = pallet.id
    asn.version += 1

    movement = StockMovement(
        warehouse_id=asn.warehouse_id,
        movement_type="inbound",
        pallet_code=pallet.code,
        sku=pallet.sku,
        qty_delta=pallet.qty,
        from_location="D-01",
        to_location=free_cell.code,
        ref_code=asn.code,
        tenant_id=asn.tenant_id,
    )
    db.add(movement)

    agv = await db.scalar(
        select(AgvRobot).where(AgvRobot.warehouse_id == asn.warehouse_id).order_by(AgvRobot.id).limit(1).with_for_update()
    )
    if agv:
        agv.status = "carrying"
        agv.current_task = f"Putaway {pallet.code} → {free_cell.code}"
        agv.target_x = free_cell.x
        agv.target_z = free_cell.z
        agv.tasks_completed += 1

    await db.flush()
    await db.refresh(asn)
    await db.refresh(movement)
    all_agvs = list(await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == asn.warehouse_id).order_by(AgvRobot.code)))

    asn_out = AsnNoticeOut.model_validate(asn)
    pallet_out = PalletOut.model_validate(pallet)
    cell_out = StorageCellOut.model_validate(free_cell)
    movement_out = StockMovementOut.model_validate(movement)
    kpis = await compute_kpis(db, asn.warehouse_id)

    patch = LivePatchPayload(
        asn=asn_out,
        pallet=pallet_out,
        cells=[cell_out],
        movement=movement_out,
        agvs=[AgvRobotOut.model_validate(a) for a in all_agvs],
        kpis=kpis,
    ).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="asn.putaway",
        entity_type="asn",
        entity_id=asn.id,
        actor_username=user.username,
        payload={
            "asn_code": asn.code,
            "pallet_code": pallet.code,
            "cell_code": free_cell.code,
            "message": f"{asn.code}: принята {pallet.code} → {free_cell.code}",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=asn_out.model_dump(mode="json"),
    )
    await db.commit()
    return asn_out


@router.post("/api/v1/orders", response_model=OutboundOrderOut, status_code=201, tags=["orders"])
async def create_order(
    body: OrderCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> OutboundOrderOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    wh = await _get_warehouse(db)
    # FEFO (First Expired, First Out) automatic pallet selection
    pallet = await db.scalar(
        select(Pallet)
        .where(
            Pallet.warehouse_id == wh.id,
            Pallet.frozen.is_(False),
            Pallet.sku == body.sku,
            Pallet.qty >= 1,
        )
        .order_by(Pallet.expiry_date.asc().nulls_last(), Pallet.id.asc())
        .limit(1)
    )
    if not pallet:
        pallet = await db.scalar(
            select(Pallet)
            .where(Pallet.warehouse_id == wh.id, Pallet.frozen.is_(False), Pallet.qty >= 1)
            .order_by(Pallet.expiry_date.asc().nulls_last(), Pallet.id.asc())
            .limit(1)
        )
    if not pallet:
        raise HTTPException(status_code=409, detail="Нет доступных незамороженных паллет для отбора")

    cell = await db.scalar(select(StorageCell).where(StorageCell.id == pallet.cell_id)) if pallet.cell_id else None
    last_id = (await db.scalar(select(OutboundOrder.id).order_by(desc(OutboundOrder.id)).limit(1))) or 0

    order = OutboundOrder(
        warehouse_id=wh.id,
        code=f"ORD-{3001 + last_id}",
        customer=body.customer,
        priority=body.priority,
        sku=pallet.sku,
        sku_name=pallet.sku_name,
        qty=min(body.qty, pallet.qty),
        status="new",
        pallet_id=pallet.id,
        source_cell_code=cell.code if cell else "STAGE",
    )
    db.add(order)
    await db.flush()
    await db.refresh(order)

    order_out = OutboundOrderOut.model_validate(order)
    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(order=order_out, kpis=kpis).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="order.created",
        entity_type="order",
        entity_id=order.id,
        actor_username=user.username,
        payload={
            "order_code": order.code,
            "customer": order.customer,
            "cell_code": order.source_cell_code,
            "message": f"Новый заказ {order.code} ({order.customer}) · ячейка {order.source_cell_code}",
        },
        patch=patch,
    )
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=201,
        response_body=order_out.model_dump(mode="json"),
    )
    await db.commit()
    return order_out


@router.post("/api/v1/orders/{order_id}/advance", response_model=OutboundOrderOut, tags=["orders"])
async def advance_order(
    order_id: int,
    body: OrderActionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher", "operator")),
    db: AsyncSession = Depends(get_db),
) -> OutboundOrderOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    order = await db.scalar(select(OutboundOrder).where(OutboundOrder.id == order_id).with_for_update())
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    if order.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Конфликт версий заказа")

    pallet_out: PalletOut | None = None
    movement_out: StockMovementOut | None = None
    changed_cells: list[StorageCellOut] | None = None

    if order.status == "new":
        order.status = "picking"
        msg = f"{order.code}: запущен отбор (ячейка {order.source_cell_code})"
        agv = await db.scalar(
            select(AgvRobot).where(AgvRobot.warehouse_id == order.warehouse_id).order_by(AgvRobot.id).limit(1).with_for_update()
        )
        cell = (
            await db.scalar(select(StorageCell).where(StorageCell.code == order.source_cell_code))
            if order.source_cell_code
            else None
        )
        if agv and cell:
            agv.status = "carrying"
            agv.current_task = f"Pick {order.code} @ {cell.code}"
            agv.target_x = cell.x
            agv.target_z = cell.z
            agv.tasks_completed += 1
    elif order.status == "picking":
        order.status = "packed"
        msg = f"{order.code}: заказ укомплектован и упакован"
    elif order.status == "packed":
        order.status = "shipped"
        msg = f"{order.code}: отгружен клиенту {order.customer}"
        if order.pallet_id:
            pallet = await db.scalar(select(Pallet).where(Pallet.id == order.pallet_id).with_for_update())
            if pallet:
                deduct = min(order.qty, pallet.qty)
                pallet.qty = max(1, pallet.qty - deduct)
                pallet.version += 1
                await db.flush()
                await db.refresh(pallet)
                pallet_out = PalletOut.model_validate(pallet)

                mv = StockMovement(
                    warehouse_id=order.warehouse_id,
                    movement_type="pick",
                    pallet_code=pallet.code,
                    sku=pallet.sku,
                    qty_delta=-deduct,
                    from_location=order.source_cell_code or "STAGE",
                    to_location="SHIPPING-DOCK",
                    ref_code=order.code,
                    tenant_id=order.tenant_id,
                )
                db.add(mv)
                await db.flush()
                await db.refresh(mv)
                movement_out = StockMovementOut.model_validate(mv)
    else:
        raise HTTPException(status_code=409, detail=f"Заказ {order.code} уже отгружен")

    order.version += 1
    await db.flush()
    await db.refresh(order)
    all_agvs = list(
        await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == order.warehouse_id).order_by(AgvRobot.code))
    )

    order_out = OutboundOrderOut.model_validate(order)
    kpis = await compute_kpis(db, order.warehouse_id)
    patch = LivePatchPayload(
        order=order_out,
        pallet=pallet_out,
        cells=changed_cells,
        movement=movement_out,
        agvs=[AgvRobotOut.model_validate(a) for a in all_agvs],
        kpis=kpis,
    ).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="order.updated",
        entity_type="order",
        entity_id=order.id,
        actor_username=user.username,
        payload={
            "order_code": order.code,
            "status": order.status,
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
        response_body=order_out.model_dump(mode="json"),
    )
    await db.commit()
    return order_out


@router.get("/api/v1/analytics", response_model=AnalyticsOverview, tags=["analytics"])
async def get_analytics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverview:
    wh = await _get_warehouse(db)
    cells = list(await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id)))
    pallets_stmt = select(Pallet).where(Pallet.warehouse_id == wh.id)
    asns_stmt = select(AsnNotice).where(AsnNotice.warehouse_id == wh.id)
    orders_stmt = select(OutboundOrder).where(OutboundOrder.warehouse_id == wh.id)
    mv_stmt = select(func.count(StockMovement.id)).where(StockMovement.warehouse_id == wh.id)
    if user.role == "client":
        pallets_stmt = pallets_stmt.where(Pallet.tenant_id == user.tenant_id)
        asns_stmt = asns_stmt.where(AsnNotice.tenant_id == user.tenant_id)
        orders_stmt = orders_stmt.where(OutboundOrder.tenant_id == user.tenant_id)
        mv_stmt = mv_stmt.where(StockMovement.tenant_id == user.tenant_id)
    pallets = list(await db.scalars(pallets_stmt))
    asns = list(await db.scalars(asns_stmt))
    orders = list(await db.scalars(orders_stmt))
    agvs = list(await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == wh.id)))
    movements_total = int((await db.scalar(mv_stmt)) or 0)

    cell_zone_map = {c.id: c.zone for c in cells}
    zones: list[ZoneUtilization] = []
    for z in ("A", "B", "C"):
        z_cells = [c for c in cells if c.zone == z]
        occ = sum(1 for c in z_cells if c.occupied)
        units = sum(p.qty for p in pallets if p.cell_id and cell_zone_map.get(p.cell_id) == z)
        zones.append(
            ZoneUtilization(
                zone=z,
                total_cells=len(z_cells),
                occupied_cells=occ,
                pct=round((occ / len(z_cells)) * 100, 1) if z_cells else 0.0,
                units=units,
            )
        )

    total_units = sum(p.qty for p in pallets) or 1
    abc: list[AbcBreakdown] = []
    for cls in ("A", "B", "C"):
        cls_pallets = [p for p in pallets if p.abc_class == cls]
        cls_units = sum(p.qty for p in cls_pallets)
        abc.append(
            AbcBreakdown(
                abc_class=cls,
                pallets=len(cls_pallets),
                units=cls_units,
                pct_units=round((cls_units / total_units) * 100, 1),
            )
        )

    asn_counts = {"expected": 0, "arrived": 0, "putaway_done": 0}
    for a in asns:
        asn_counts[a.status] = asn_counts.get(a.status, 0) + 1

    order_counts = {"new": 0, "picking": 0, "packed": 0, "shipped": 0}
    for o in orders:
        order_counts[o.status] = order_counts.get(o.status, 0) + 1

    return AnalyticsOverview(
        zones=zones,
        abc=abc,
        asn_counts=asn_counts,
        order_counts=order_counts,
        frozen_pallets=sum(1 for p in pallets if p.frozen),
        agv_active=sum(1 for r in agvs if r.status != "charging"),
        agv_total=len(agvs),
        agv_tasks_total=sum(r.tasks_completed for r in agvs),
        movements_total=movements_total,
    )


@router.post("/api/v1/simulate/scenario", tags=["simulation"])
async def run_simulation_scenario(
    body: FailureSimRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    wh = await _get_warehouse(db)
    patch_kwargs: dict[str, object] = {}
    msg = ""

    if body.scenario == "peak_wave":
        last_t = (await db.scalar(select(Truck.id).order_by(desc(Truck.id)).limit(1))) or 0
        truck = Truck(
            warehouse_id=wh.id,
            code=f"TRK-{401 + last_t}",
            carrier="Express Peak Wave",
            plate=f"KZ {700 + (last_t % 99)} PW 02",
            status="en_route",
            pallets_total=16,
            pallets_done=0,
            eta_minutes=5,
        )
        db.add(truck)

        pal = await db.scalar(
            select(Pallet).where(Pallet.warehouse_id == wh.id, Pallet.frozen.is_(False)).order_by(Pallet.id).limit(1)
        )
        last_o = (await db.scalar(select(OutboundOrder.id).order_by(desc(OutboundOrder.id)).limit(1))) or 0
        cell = await db.scalar(select(StorageCell).where(StorageCell.id == pal.cell_id)) if pal and pal.cell_id else None
        order = OutboundOrder(
            warehouse_id=wh.id,
            code=f"ORD-{3001 + last_o}",
            customer="Peak Flash Sale Hub",
            priority="urgent",
            sku=pal.sku if pal else "SKU-101",
            sku_name=pal.sku_name if pal else "OLED Дисплеи 55\"",
            qty=4,
            status="picking",
            pallet_id=pal.id if pal else None,
            source_cell_code=cell.code if cell else "A-11-01",
        )
        db.add(order)
        await db.flush()
        await db.refresh(truck)
        await db.refresh(order)
        patch_kwargs["truck"] = TruckOut.model_validate(truck)
        patch_kwargs["order"] = OutboundOrderOut.model_validate(order)
        msg = f"Симуляция «Пиковая волна»: фура {truck.code} + срочный заказ {order.code}"

    elif body.scenario == "dock_fault":
        dock = await db.scalar(
            select(Dock)
            .where(Dock.warehouse_id == wh.id, Dock.status == "free")
            .order_by(Dock.bay_index)
            .limit(1)
            .with_for_update()
        )
        if not dock:
            raise HTTPException(status_code=409, detail="Нет свободных доков для симуляции поломки")
        dock.status = "maintenance"
        dock.version += 1
        await db.flush()
        await db.refresh(dock)
        patch_kwargs["dock"] = DockOut.model_validate(dock)
        msg = f"Симуляция отказа: док {dock.code} переведён в аварию / ТО"

    else:  # agv_dispatch
        agvs = list(
            await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == wh.id).order_by(AgvRobot.code).with_for_update())
        )
        occ_cells = list(
            await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id, StorageCell.occupied.is_(True)).limit(6))
        )
        for idx, agv in enumerate(agvs):
            if occ_cells:
                target = occ_cells[(idx + agv.tasks_completed) % len(occ_cells)]
                agv.status = "carrying"
                agv.target_x = target.x
                agv.target_z = target.z
                agv.current_task = f"Волна отбора → {target.code}"
                agv.tasks_completed += 1
        await db.flush()
        patch_kwargs["agvs"] = [AgvRobotOut.model_validate(a) for a in agvs]
        msg = f"Симуляция флота: {len(agvs)} роботов AGV перенаправлены на ячейки"

    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(kpis=kpis, **patch_kwargs).model_dump(mode="json", exclude_none=True)  # type: ignore[arg-type]

    enqueue_outbox(
        db,
        event_type="simulation.triggered",
        entity_type="warehouse",
        entity_id=wh.id,
        actor_username=user.username,
        payload={"scenario": body.scenario, "message": msg},
        patch=patch,
    )
    resp_body = {"status": "ok", "scenario": body.scenario, "message": msg}
    save_idempotency(
        db,
        key=idempotency_key,
        method=request.method,
        path=request.url.path,
        status_code=200,
        response_body=resp_body,
    )
    await db.commit()
    return JSONResponse(status_code=200, content=resp_body)
