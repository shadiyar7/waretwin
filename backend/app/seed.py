from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import hash_password
from .models import (
    AgvRobot,
    AsnNotice,
    AuditEvent,
    Dock,
    GateAnprLog,
    IntegrationConnector,
    IotSensor,
    OutboundOrder,
    Pallet,
    StockMovement,
    StorageCell,
    Tenant,
    Truck,
    User,
    Warehouse,
    WarehouseZone,
)

SKUS = [
    ("SKU-101", "OLED Дисплеи 55\""),
    ("SKU-204", "Серверные стойки 42U"),
    ("SKU-309", "Вакцина ThermoCold"),
    ("SKU-412", "Йогурт фермерский (4°C)"),
    ("SKU-518", "Гофротара и стрейч-плёнка"),
    ("SKU-625", "Литий-ионные АКБ 48V"),
]


async def seed_if_empty(session: AsyncSession) -> None:
    count = await session.scalar(select(func.count()).select_from(Warehouse))
    if count and count > 0:
        return

    wh = Warehouse(
        code="WH-01",
        name="Центральный распределительный центр",
        width_m=48.0,
        depth_m=32.0,
        height_m=10.0,
    )
    session.add(wh)
    await session.flush()

    trucks = [
        Truck(warehouse_id=wh.id, code="TRK-401", carrier="Nordic Logistics", plate="KZ 741 AA 02", status="unloading", pallets_total=12, pallets_done=7, eta_minutes=0),
        Truck(warehouse_id=wh.id, code="TRK-402", carrier="Steppe Freight", plate="KZ 208 BB 01", status="docked", pallets_total=16, pallets_done=0, eta_minutes=0),
        Truck(warehouse_id=wh.id, code="TRK-403", carrier="SilkRoad Express", plate="KZ 519 CC 02", status="en_route", pallets_total=14, pallets_done=0, eta_minutes=8),
        Truck(warehouse_id=wh.id, code="TRK-404", carrier="ColdChain Pro", plate="KZ 883 DD 05", status="en_route", pallets_total=10, pallets_done=0, eta_minutes=14),
        Truck(warehouse_id=wh.id, code="TRK-405", carrier="Atlas Cargo", plate="KZ 104 EE 02", status="en_route", pallets_total=18, pallets_done=0, eta_minutes=22),
    ]
    session.add_all(trucks)
    await session.flush()

    dock_xs = [-17.5, -10.5, -3.5, 3.5, 10.5, 17.5]
    docks: list[Dock] = []
    for idx, dx in enumerate(dock_xs, start=1):
        status = "free"
        truck_id = None
        if idx == 1:
            status = "occupied"
            truck_id = trucks[0].id
        elif idx == 3:
            status = "occupied"
            truck_id = trucks[1].id
        elif idx == 5:
            status = "maintenance"
        docks.append(Dock(warehouse_id=wh.id, code=f"D-{idx:02d}", bay_index=idx, x=dx, z=16.0, status=status, truck_id=truck_id))
    session.add_all(docks)
    await session.flush()

    trucks[0].dock_id = docks[0].id
    trucks[1].dock_id = docks[2].id

    zone_x_bases = {"A": (-16.2, -12.2), "B": (-2.0, 2.0), "C": (12.2, 16.2)}
    bay_zs = [-10.5, -5.0, 0.5, 6.0]
    level_ys = [0.45, 2.95, 5.45]

    cells: list[StorageCell] = []
    for zone, aisle_xs in zone_x_bases.items():
        for aisle_idx, cx in enumerate(aisle_xs, start=1):
            for bay_idx, cz in enumerate(bay_zs, start=1):
                for level_idx, cy in enumerate(level_ys, start=1):
                    cells.append(
                        StorageCell(
                            warehouse_id=wh.id,
                            code=f"{zone}-{aisle_idx}{bay_idx}-0{level_idx}",
                            zone=zone,
                            aisle=aisle_idx,
                            bay=bay_idx,
                            level=level_idx,
                            x=cx,
                            y=cy,
                            z=cz,
                            occupied=False,
                        )
                    )
    session.add_all(cells)
    await session.flush()

    pallets: list[Pallet] = []
    p_seq = 1001
    for idx, cell in enumerate(cells):
        if cell.bay == 4 and cell.level >= 2:
            continue
        if len(pallets) >= 42:
            break
        sku, sku_name = SKUS[idx % len(SKUS)]
        cell.occupied = True
        abc = "A" if idx % 6 in (0, 2) else ("B" if idx % 6 in (1, 3, 5) else "C")
        pallets.append(
            Pallet(
                warehouse_id=wh.id,
                code=f"PAL-{p_seq}",
                sku=sku,
                sku_name=sku_name,
                qty=16 + (idx * 3) % 24,
                status="stored",
                cell_id=cell.id,
                lot_number=f"LOT-2026-{chr(65 + (idx % 4))}{(idx % 9) + 1}",
                expiry_date=f"2027-0{(idx % 8) + 1}-15" if sku in ("SKU-309", "SKU-412") else None,
                abc_class=abc,
                frozen=idx in (4, 17),
            )
        )
        p_seq += 1
    session.add_all(pallets)

    session.add(
        AuditEvent(
            event_type="system.seeded",
            entity_type="warehouse",
            entity_id=wh.id,
            actor_username="system",
            payload={
                "warehouse": wh.code,
                "cells": len(cells),
                "pallets": len(pallets),
                "docks": len(docks),
                "message": "Инициализация 3D-склада WH-01 завершена",
            },
        )
    )
    await session.commit()


async def seed_enterprise_data(session: AsyncSession) -> None:
    wh = await session.scalar(select(Warehouse).order_by(Warehouse.id).limit(1))
    if not wh:
        return

    pallets = list(await session.scalars(select(Pallet).where(Pallet.warehouse_id == wh.id).order_by(Pallet.id)))
    cells = {c.id: c for c in await session.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id))}
    docks = list(await session.scalars(select(Dock).where(Dock.warehouse_id == wh.id).order_by(Dock.bay_index)))

    if pallets and all(p.lot_number == "LOT-2026-A" and not p.frozen for p in pallets):
        for idx, p in enumerate(pallets):
            p.abc_class = "A" if idx % 6 in (0, 2) else ("B" if idx % 6 in (1, 3, 5) else "C")
            p.lot_number = f"LOT-2026-{chr(65 + (idx % 4))}{(idx % 9) + 1}"
            if p.sku in ("SKU-309", "SKU-412"):
                p.expiry_date = f"2027-0{(idx % 8) + 1}-15"
            if idx in (4, 17):
                p.frozen = True

    agv_count = await session.scalar(select(func.count()).select_from(AgvRobot))
    if not agv_count:
        session.add_all(
            [
                AgvRobot(warehouse_id=wh.id, code="AGV-01", status="carrying", battery_pct=88, current_task="Отбор заказа ORD-3002", x=-14.2, z=10.0, target_x=-14.2, target_z=-4.5, tasks_completed=19),
                AgvRobot(warehouse_id=wh.id, code="AGV-02", status="idle", battery_pct=95, current_task="Ожидание в аллее B", x=0.0, z=11.0, target_x=0.0, target_z=11.0, tasks_completed=24),
                AgvRobot(warehouse_id=wh.id, code="AGV-03", status="carrying", battery_pct=73, current_task="Размещение паллеты в зону C", x=14.2, z=8.5, target_x=14.2, target_z=-2.0, tasks_completed=31),
                AgvRobot(warehouse_id=wh.id, code="AGV-04", status="charging", battery_pct=34, current_task="Зарядка у рампы D-02", x=-7.0, z=12.8, target_x=-7.0, target_z=12.8, tasks_completed=14),
            ]
        )

    asn_count = await session.scalar(select(func.count()).select_from(AsnNotice))
    if not asn_count:
        dock1 = docks[0].id if len(docks) > 0 else None
        dock3 = docks[2].id if len(docks) > 2 else None
        first_pal = pallets[0].id if pallets else None
        session.add_all(
            [
                AsnNotice(warehouse_id=wh.id, code="ASN-2001", supplier="Samsung Display Korea", sku="SKU-101", sku_name="OLED Дисплеи 55\"", expected_qty=24, received_qty=0, status="arrived", dock_id=dock1),
                AsnNotice(warehouse_id=wh.id, code="ASN-2002", supplier="ThermoPharma Europe", sku="SKU-309", sku_name="Вакцина ThermoCold", expected_qty=18, received_qty=0, status="arrived", dock_id=dock3),
                AsnNotice(warehouse_id=wh.id, code="ASN-2003", supplier="Dell Enterprise Supply", sku="SKU-204", sku_name="Серверные стойки 42U", expected_qty=12, received_qty=0, status="expected"),
                AsnNotice(warehouse_id=wh.id, code="ASN-2004", supplier="CATL Battery Co.", sku="SKU-625", sku_name="Литий-ионные АКБ 48V", expected_qty=30, received_qty=0, status="expected"),
                AsnNotice(warehouse_id=wh.id, code="ASN-2005", supplier="Almaty Pack Ltd", sku="SKU-518", sku_name="Гофротара и стрейч-плёнка", expected_qty=28, received_qty=28, status="putaway_done", dock_id=dock1, pallet_id=first_pal),
            ]
        )

    order_count = await session.scalar(select(func.count()).select_from(OutboundOrder))
    if not order_count and pallets:
        unfrozen = [p for p in pallets if not p.frozen] or pallets

        def cell_code_of(pal: Pallet) -> str:
            c = cells.get(pal.cell_id) if pal.cell_id else None
            return c.code if c else "STAGE"

        samples = [
            ("ORD-3001", "Kaspi Retail Hub", "urgent", "new", 4, unfrozen[0]),
            ("ORD-3002", "Astana MedCenter", "urgent", "picking", 6, unfrozen[min(2, len(unfrozen) - 1)]),
            ("ORD-3003", "Technodom Almaty", "normal", "new", 5, unfrozen[min(5, len(unfrozen) - 1)]),
            ("ORD-3004", "Magnum Cash & Carry", "normal", "packed", 8, unfrozen[min(3, len(unfrozen) - 1)]),
            ("ORD-3005", "Sulpak Logistics", "normal", "picking", 4, unfrozen[min(7, len(unfrozen) - 1)]),
            ("ORD-3006", "DataCenter Qazaqstan", "urgent", "shipped", 6, unfrozen[min(1, len(unfrozen) - 1)]),
        ]
        session.add_all(
            [
                OutboundOrder(
                    warehouse_id=wh.id,
                    code=code,
                    customer=customer,
                    priority=priority,
                    sku=pal.sku,
                    sku_name=pal.sku_name,
                    qty=min(qty, max(1, pal.qty)),
                    status=status,
                    pallet_id=pal.id,
                    source_cell_code=cell_code_of(pal),
                )
                for code, customer, priority, status, qty, pal in samples
            ]
        )

    move_count = await session.scalar(select(func.count()).select_from(StockMovement))
    if not move_count and pallets:
        session.add_all(
            [
                StockMovement(
                    warehouse_id=wh.id,
                    movement_type="inbound",
                    pallet_code=pallets[0].code,
                    sku=pallets[0].sku,
                    qty_delta=28,
                    from_location="D-01",
                    to_location=cells[pallets[0].cell_id].code if pallets[0].cell_id in cells else "A-11-01",
                    ref_code="ASN-2005",
                ),
                StockMovement(
                    warehouse_id=wh.id,
                    movement_type="pick",
                    pallet_code=pallets[min(1, len(pallets) - 1)].code,
                    sku=pallets[min(1, len(pallets) - 1)].sku,
                    qty_delta=-6,
                    from_location=cells[pallets[min(1, len(pallets) - 1)].cell_id].code
                    if pallets[min(1, len(pallets) - 1)].cell_id in cells
                    else "A-11-02",
                    to_location="D-03",
                    ref_code="ORD-3006",
                ),
                StockMovement(
                    warehouse_id=wh.id,
                    movement_type="freeze",
                    pallet_code=pallets[min(4, len(pallets) - 1)].code,
                    sku=pallets[min(4, len(pallets) - 1)].sku,
                    qty_delta=0,
                    from_location="QA-CHECK",
                    to_location="QUARANTINE",
                    ref_code="QC-104",
                ),
            ]
        )

    await session.commit()


async def seed_business_core(session: AsyncSession) -> None:
    tenant_count = await session.scalar(select(func.count()).select_from(Tenant))
    if not tenant_count:
        tenants = [
            Tenant(code="KASPI", name="Kaspi Retail Hub", storage_rate_per_pallet_day=450.0, handling_fee_per_op=180.0),
            Tenant(code="PHARMA", name="MedCold Pharma", storage_rate_per_pallet_day=750.0, handling_fee_per_op=250.0),
            Tenant(code="TECH", name="TechnoDistro KZ", storage_rate_per_pallet_day=520.0, handling_fee_per_op=200.0),
        ]
        session.add_all(tenants)
        await session.flush()
    else:
        tenants = list(await session.scalars(select(Tenant).order_by(Tenant.id)))

    tenant_by_code = {t.code: t for t in tenants}
    kaspi_id = tenant_by_code["KASPI"].id
    pharma_id = tenant_by_code["PHARMA"].id
    tech_id = tenant_by_code["TECH"].id

    pallets = list(await session.scalars(select(Pallet).order_by(Pallet.id)))
    for idx, p in enumerate(pallets):
        if p.tenant_id is None:
            if p.sku in ("SKU-309", "SKU-412"):
                p.tenant_id = pharma_id
            elif p.sku in ("SKU-204", "SKU-625"):
                p.tenant_id = tech_id
            else:
                p.tenant_id = kaspi_id if idx % 2 == 0 else tech_id

    for a in await session.scalars(select(AsnNotice).where(AsnNotice.tenant_id.is_(None))):
        if a.sku in ("SKU-309", "SKU-412"):
            a.tenant_id = pharma_id
        elif a.sku in ("SKU-204", "SKU-625"):
            a.tenant_id = tech_id
        else:
            a.tenant_id = kaspi_id

    for o in await session.scalars(select(OutboundOrder).where(OutboundOrder.tenant_id.is_(None))):
        if o.sku in ("SKU-309", "SKU-412"):
            o.tenant_id = pharma_id
        else:
            o.tenant_id = kaspi_id

    for m in await session.scalars(select(StockMovement).where(StockMovement.tenant_id.is_(None))):
        m.tenant_id = pharma_id if m.sku in ("SKU-309", "SKU-412") else kaspi_id

    user_count = await session.scalar(select(func.count()).select_from(User))
    if not user_count:
        session.add_all(
            [
                User(username="admin", full_name="Администратор WMS", password_hash=hash_password("admin123"), role="admin", tenant_id=None),
                User(username="dispatcher", full_name="Диспетчер двора", password_hash=hash_password("disp123"), role="dispatcher", tenant_id=None),
                User(username="operator", full_name="Кладовщик ТСД", password_hash=hash_password("oper123"), role="operator", tenant_id=None),
                User(username="client", full_name="Кабинет Kaspi Retail", password_hash=hash_password("client123"), role="client", tenant_id=kaspi_id),
            ]
        )

    wh = await session.scalar(select(Warehouse).order_by(Warehouse.id).limit(1))
    if wh:
        zone_count = await session.scalar(select(func.count()).select_from(WarehouseZone))
        if not zone_count:
            session.add_all(
                [
                    WarehouseZone(warehouse_id=wh.id, code="A", name="Сухая зона (Электроника/Тара)", temp_regime="dry", max_weight_kg=1000.0, color_hex="#3b82f6"),
                    WarehouseZone(warehouse_id=wh.id, code="B", name="Охлаждение (+4°C)", temp_regime="chilled", max_weight_kg=800.0, color_hex="#06b6d4"),
                    WarehouseZone(warehouse_id=wh.id, code="C", name="Заморозка (-18°C / Фарма)", temp_regime="frozen", max_weight_kg=600.0, color_hex="#10b981"),
                ]
            )
            await session.flush()

    for c in await session.scalars(select(StorageCell)):
        target_w = 1000.0 if c.level == 1 else (750.0 if c.level == 2 else 500.0)
        if c.max_weight_kg == 1000.0 and c.level > 1:
            c.max_weight_kg = target_w

    for p in pallets:
        if p.sku == "SKU-309" and p.storage_regime == "dry":
            p.storage_regime = "frozen"
            p.weight_kg = 280.0
        elif p.sku == "SKU-412" and p.storage_regime == "dry":
            p.storage_regime = "chilled"
            p.weight_kg = 320.0
        elif p.sku == "SKU-204" and p.weight_kg == 350.0:
            p.weight_kg = 620.0

    for a in await session.scalars(select(AsnNotice)):
        if a.sku == "SKU-309" and a.storage_regime == "dry":
            a.storage_regime = "frozen"
            a.weight_kg = 280.0
        elif a.sku == "SKU-412" and a.storage_regime == "dry":
            a.storage_regime = "chilled"
            a.weight_kg = 320.0

    await session.commit()


async def seed_iot_and_integrations(session: AsyncSession) -> None:
    wh = await session.scalar(select(Warehouse).order_by(Warehouse.id).limit(1))
    if not wh:
        return

    sensor_count = await session.scalar(select(func.count()).select_from(IotSensor))
    if not sensor_count:
        session.add_all(
            [
                IotSensor(
                    warehouse_id=wh.id,
                    code="SENS-A1",
                    zone_code="A",
                    sensor_type="temperature",
                    temperature_c=20.4,
                    humidity_pct=42.0,
                    min_temp_c=15.0,
                    max_temp_c=25.0,
                    status="ok",
                ),
                IotSensor(
                    warehouse_id=wh.id,
                    code="SENS-B1",
                    zone_code="B",
                    sensor_type="temperature",
                    temperature_c=3.8,
                    humidity_pct=58.0,
                    min_temp_c=1.0,
                    max_temp_c=6.0,
                    status="ok",
                ),
                IotSensor(
                    warehouse_id=wh.id,
                    code="SENS-C1",
                    zone_code="C",
                    sensor_type="temperature",
                    temperature_c=-18.2,
                    humidity_pct=35.0,
                    min_temp_c=-22.0,
                    max_temp_c=-15.0,
                    status="ok",
                ),
            ]
        )

    conn_count = await session.scalar(select(func.count()).select_from(IntegrationConnector))
    if not conn_count:
        session.add_all(
            [
                IntegrationConnector(
                    code="1C-ERP",
                    name="1С:Предприятие / ERP",
                    category="erp",
                    endpoint_url="https://erp.local/api/wms/asn",
                    enabled=True,
                    status="connected",
                    events_synced=14,
                    last_message="Синхронизация накладных ASN",
                ),
                IntegrationConnector(
                    code="KASPI-FBS",
                    name="Kaspi.kz FBS API",
                    category="marketplace",
                    endpoint_url="https://kaspi.kz/shop/api/v2/orders",
                    enabled=True,
                    status="connected",
                    events_synced=42,
                    last_message="Поток экспресс-заказов активен",
                ),
                IntegrationConnector(
                    code="OZON-API",
                    name="Ozon Seller API",
                    category="marketplace",
                    endpoint_url="https://api-seller.ozon.ru/v3/posting",
                    enabled=True,
                    status="connected",
                    events_synced=21,
                    last_message="Ожидание новых отправлений",
                ),
                IntegrationConnector(
                    code="WB-API",
                    name="Wildberries Marketplace",
                    category="marketplace",
                    endpoint_url="https://marketplace-api.wildberries.ru/api/v3",
                    enabled=False,
                    status="paused",
                    events_synced=9,
                    last_message="Канал приостановлен оператором",
                ),
                IntegrationConnector(
                    code="TG-ALERTS",
                    name="Telegram Bot Alerts",
                    category="alerts",
                    endpoint_url="https://api.telegram.org/bot***/sendMessage",
                    enabled=True,
                    status="connected",
                    events_synced=6,
                    last_message="Канал инцидентов и IoT-алертов",
                ),
            ]
        )

    anpr_count = await session.scalar(select(func.count()).select_from(GateAnprLog))
    if not anpr_count:
        session.add_all(
            [
                GateAnprLog(
                    warehouse_id=wh.id,
                    plate="KZ 741 AA 02",
                    carrier="Nordic Logistics",
                    confidence_pct=99.1,
                    direction="in",
                    assigned_dock_code="D-01",
                    truck_code="TRK-401",
                    gate_opened=True,
                ),
                GateAnprLog(
                    warehouse_id=wh.id,
                    plate="KZ 208 BB 01",
                    carrier="Steppe Freight",
                    confidence_pct=97.8,
                    direction="in",
                    assigned_dock_code="D-03",
                    truck_code="TRK-402",
                    gate_opened=True,
                ),
            ]
        )

    await session.commit()
