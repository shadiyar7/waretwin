from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user, require_roles
from ..db import get_db
from ..models import (
    AsnNotice,
    AuditEvent,
    Dock,
    GateAnprLog,
    IntegrationConnector,
    IotSensor,
    OutboundOrder,
    Pallet,
    StorageCell,
    Truck,
    User,
)
from ..outbox import compute_kpis, enqueue_outbox
from ..schemas import (
    AnprSimulateRequest,
    AsnNoticeOut,
    AuditEventOut,
    ConnectorSyncResponse,
    ConnectorToggleRequest,
    DockOut,
    GateAnprLogOut,
    IntegrationConnectorOut,
    IotSensorOut,
    IotTelemetryRequest,
    LivePatchPayload,
    OutboundOrderOut,
    TruckOut,
)
from .warehouse import _get_warehouse

router = APIRouter(prefix="/api/v1", tags=["iot-integrations"])


@router.get("/iot/sensors", response_model=list[IotSensorOut])
async def list_sensors(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[IotSensorOut]:
    wh = await _get_warehouse(db)
    sensors = list(
        await db.scalars(
            select(IotSensor).where(IotSensor.warehouse_id == wh.id).order_by(IotSensor.zone_code, IotSensor.code)
        )
    )
    return [IotSensorOut.model_validate(s) for s in sensors]


@router.post("/iot/telemetry", response_model=IotSensorOut)
async def ingest_telemetry(
    body: IotTelemetryRequest,
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> IotSensorOut:
    wh = await _get_warehouse(db)
    sensor = await db.scalar(
        select(IotSensor)
        .where(IotSensor.warehouse_id == wh.id, IotSensor.code == body.sensor_code)
        .with_for_update()
    )
    if not sensor:
        raise HTTPException(status_code=404, detail=f"Датчик {body.sensor_code} не найден")

    sensor.temperature_c = round(body.temperature_c, 1)
    if body.humidity_pct is not None:
        sensor.humidity_pct = round(body.humidity_pct, 1)

    if sensor.temperature_c < sensor.min_temp_c or sensor.temperature_c > sensor.max_temp_c:
        sensor.status = "alert"
    elif (
        sensor.temperature_c < sensor.min_temp_c + 1.0
        or sensor.temperature_c > sensor.max_temp_c - 1.0
    ):
        sensor.status = "warning"
    else:
        sensor.status = "ok"

    await db.flush()
    await db.refresh(sensor)

    all_sensors = list(
        await db.scalars(select(IotSensor).where(IotSensor.warehouse_id == wh.id).order_by(IotSensor.zone_code))
    )
    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(
        sensors=[IotSensorOut.model_validate(s) for s in all_sensors],
        kpis=kpis,
    ).model_dump(mode="json", exclude_none=True)

    ev_type = "iot.temp_alert" if sensor.status == "alert" else "iot.telemetry"
    msg = (
        f"ALERT IoT {sensor.code} (Зона {sensor.zone_code}): {sensor.temperature_c:+.1f}°C "
        f"вне нормы [{sensor.min_temp_c}..{sensor.max_temp_c}°C]"
        if sensor.status == "alert"
        else f"IoT {sensor.code} (Зона {sensor.zone_code}): {sensor.temperature_c:+.1f}°C · {sensor.status.upper()}"
    )
    enqueue_outbox(
        db,
        event_type=ev_type,
        entity_type="sensor",
        entity_id=sensor.id,
        actor_username=user.username,
        payload={
            "sensor_code": sensor.code,
            "zone_code": sensor.zone_code,
            "temperature_c": sensor.temperature_c,
            "status": sensor.status,
            "message": msg,
        },
        patch=patch,
    )
    await db.commit()
    return IotSensorOut.model_validate(sensor)


@router.get("/iot/anpr", response_model=list[GateAnprLogOut])
async def list_anpr_logs(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GateAnprLogOut]:
    wh = await _get_warehouse(db)
    logs = list(
        await db.scalars(
            select(GateAnprLog)
            .where(GateAnprLog.warehouse_id == wh.id)
            .order_by(desc(GateAnprLog.id))
            .limit(30)
        )
    )
    return [GateAnprLogOut.model_validate(l) for l in logs]


@router.post("/iot/anpr", response_model=GateAnprLogOut, status_code=201)
async def simulate_anpr_gate(
    body: AnprSimulateRequest,
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> GateAnprLogOut:
    wh = await _get_warehouse(db)
    plate_norm = body.plate.strip().upper()

    truck = await db.scalar(
        select(Truck)
        .where(Truck.warehouse_id == wh.id, Truck.plate == plate_norm, Truck.status != "departed")
        .with_for_update()
    )
    assigned_dock: Dock | None = None

    if body.direction == "in":
        if not truck:
            last_id = (await db.scalar(select(Truck.id).order_by(desc(Truck.id)).limit(1))) or 0
            truck = Truck(
                warehouse_id=wh.id,
                code=f"TRK-{401 + last_id}",
                carrier=body.carrier,
                plate=plate_norm,
                status="en_route",
                pallets_total=12,
                pallets_done=0,
                eta_minutes=0,
            )
            db.add(truck)
            await db.flush()

        if truck.dock_id is None:
            assigned_dock = await db.scalar(
                select(Dock)
                .where(Dock.warehouse_id == wh.id, Dock.status == "free")
                .order_by(Dock.bay_index)
                .limit(1)
                .with_for_update()
            )
            if assigned_dock:
                assigned_dock.status = "occupied"
                assigned_dock.truck_id = truck.id
                assigned_dock.version += 1
                truck.status = "docked"
                truck.dock_id = assigned_dock.id
                truck.eta_minutes = 0
                truck.version += 1
        else:
            assigned_dock = await db.scalar(select(Dock).where(Dock.id == truck.dock_id))
    else:
        if truck and truck.dock_id is not None:
            assigned_dock = await db.scalar(select(Dock).where(Dock.id == truck.dock_id).with_for_update())
            if assigned_dock:
                assigned_dock.status = "free"
                assigned_dock.truck_id = None
                assigned_dock.version += 1
            truck.status = "departed"
            truck.dock_id = None
            truck.pallets_done = truck.pallets_total
            truck.version += 1

    log = GateAnprLog(
        warehouse_id=wh.id,
        plate=plate_norm,
        carrier=truck.carrier if truck else body.carrier,
        confidence_pct=round(body.confidence_pct, 1),
        direction=body.direction,
        assigned_dock_code=assigned_dock.code if assigned_dock else None,
        truck_code=truck.code if truck else None,
        gate_opened=True,
    )
    db.add(log)
    await db.flush()
    await db.refresh(log)
    if truck:
        await db.refresh(truck)
    if assigned_dock:
        await db.refresh(assigned_dock)

    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(
        dock=DockOut.model_validate(assigned_dock) if assigned_dock else None,
        truck=TruckOut.model_validate(truck) if truck else None,
        kpis=kpis,
    ).model_dump(mode="json", exclude_none=True)

    enqueue_outbox(
        db,
        event_type="anpr.gate_opened",
        entity_type="gate",
        entity_id=log.id,
        actor_username=user.username,
        payload={
            "plate": log.plate,
            "direction": log.direction,
            "dock_code": log.assigned_dock_code,
            "truck_code": log.truck_code,
            "confidence_pct": log.confidence_pct,
            "message": (
                f"ANPR КПП ({'въезд' if log.direction == 'in' else 'выезд'}): {log.plate} "
                f"({log.confidence_pct}%) → {log.assigned_dock_code or 'ожидание'}"
            ),
        },
        patch=patch,
    )
    await db.commit()
    return GateAnprLogOut.model_validate(log)


@router.get("/integrations", response_model=list[IntegrationConnectorOut])
async def list_integrations(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[IntegrationConnectorOut]:
    conns = list(await db.scalars(select(IntegrationConnector).order_by(IntegrationConnector.id)))
    return [IntegrationConnectorOut.model_validate(c) for c in conns]


@router.patch("/integrations/{conn_id}", response_model=IntegrationConnectorOut)
async def toggle_integration(
    conn_id: int,
    body: ConnectorToggleRequest,
    _user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> IntegrationConnectorOut:
    conn = await db.scalar(select(IntegrationConnector).where(IntegrationConnector.id == conn_id).with_for_update())
    if not conn:
        raise HTTPException(status_code=404, detail="Коннектор не найден")
    conn.enabled = body.enabled
    conn.status = "connected" if body.enabled else "paused"
    conn.last_message = "Канал активирован" if body.enabled else "Канал приостановлен"
    await db.commit()
    await db.refresh(conn)
    return IntegrationConnectorOut.model_validate(conn)


@router.post("/integrations/{conn_id}/sync", response_model=ConnectorSyncResponse)
async def sync_integration(
    conn_id: int,
    user: User = Depends(require_roles("admin", "manager", "dispatcher")),
    db: AsyncSession = Depends(get_db),
) -> ConnectorSyncResponse:
    wh = await _get_warehouse(db)
    conn = await db.scalar(select(IntegrationConnector).where(IntegrationConnector.id == conn_id).with_for_update())
    if not conn:
        raise HTTPException(status_code=404, detail="Коннектор не найден")
    if not conn.enabled:
        raise HTTPException(status_code=409, detail=f"Коннектор {conn.code} выключен")

    patch_kwargs: dict[str, object] = {}
    created_entity = "notification"
    now = datetime.now(timezone.utc)

    if conn.code == "1C-ERP":
        last_id = (await db.scalar(select(AsnNotice.id).order_by(desc(AsnNotice.id)).limit(1))) or 0
        asn = AsnNotice(
            warehouse_id=wh.id,
            code=f"ASN-{2001 + last_id}",
            supplier="1С:ERP Импорт (Алматы-Холод)",
            sku="SKU-412",
            sku_name="Йогурт фермерский (4°C)",
            expected_qty=20,
            received_qty=0,
            storage_regime="chilled",
            weight_kg=320.0,
            status="expected",
        )
        db.add(asn)
        await db.flush()
        await db.refresh(asn)
        patch_kwargs["asn"] = AsnNoticeOut.model_validate(asn)
        created_entity = asn.code
        msg = f"1C-ERP: импортирована накладная {asn.code}"
    elif conn.code in ("KASPI-FBS", "OZON-API", "WB-API"):
        pallet = await db.scalar(
            select(Pallet)
            .where(Pallet.warehouse_id == wh.id, Pallet.frozen.is_(False), Pallet.qty >= 1)
            .order_by(Pallet.expiry_date.asc().nulls_last(), Pallet.id.asc())
            .limit(1)
        )
        if not pallet:
            raise HTTPException(status_code=409, detail="Нет доступных паллет для создания заказа из маркетплейса")
        cell = await db.scalar(select(StorageCell).where(StorageCell.id == pallet.cell_id)) if pallet.cell_id else None
        last_o = (await db.scalar(select(OutboundOrder.id).order_by(desc(OutboundOrder.id)).limit(1))) or 0
        order = OutboundOrder(
            warehouse_id=wh.id,
            code=f"ORD-{3001 + last_o}",
            customer=f"{conn.name} Express",
            priority="urgent" if conn.code == "KASPI-FBS" else "normal",
            sku=pallet.sku,
            sku_name=pallet.sku_name,
            qty=min(4, pallet.qty),
            status="new",
            pallet_id=pallet.id,
            source_cell_code=cell.code if cell else "STAGE",
        )
        db.add(order)
        await db.flush()
        await db.refresh(order)
        patch_kwargs["order"] = OutboundOrderOut.model_validate(order)
        created_entity = order.code
        msg = f"{conn.code}: создан FEFO-заказ {order.code} (ячейка {order.source_cell_code})"
    else:
        alerts = int(
            len(
                list(
                    await db.scalars(
                        select(IotSensor).where(IotSensor.warehouse_id == wh.id, IotSensor.status == "alert")
                    )
                )
            )
        )
        created_entity = f"tg-digest-{alerts}"
        msg = f"TG-ALERTS: отправлена сводка смены (активных IoT-алертов: {alerts})"

    conn.events_synced += 1
    conn.last_sync_at = now
    conn.last_message = msg
    await db.flush()
    await db.refresh(conn)

    kpis = await compute_kpis(db, wh.id)
    patch = LivePatchPayload(**patch_kwargs, kpis=kpis).model_dump(mode="json", exclude_none=True)
    enqueue_outbox(
        db,
        event_type="integration.synced",
        entity_type="integration",
        entity_id=conn.id,
        actor_username=user.username,
        payload={"connector_code": conn.code, "created_entity": created_entity, "message": msg},
        patch=patch,
    )
    await db.commit()
    return ConnectorSyncResponse(
        connector=IntegrationConnectorOut.model_validate(conn),
        created_entity=created_entity,
        message=msg,
    )


@router.get("/replay/timeline", response_model=list[AuditEventOut])
async def get_replay_timeline(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AuditEventOut]:
    rows = list(await db.scalars(select(AuditEvent).order_by(desc(AuditEvent.id)).limit(60)))
    rows.reverse()
    return [AuditEventOut.model_validate(r) for r in rows]
