from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user
from ..db import get_db
from ..models import (
    AgvRobot,
    Dock,
    OutboundOrder,
    Pallet,
    StockMovement,
    StorageCell,
    User,
    WarehouseZone,
)
from ..schemas import (
    CopilotRequest,
    CopilotResponse,
    SafetyStockItem,
    SlottingRecommendation,
    WaveRouteResponse,
    WaveRouteStop,
    WaveWaypoint,
)
from .warehouse import _get_warehouse

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])

SHIPPING_DEPOT = (-3.5, 0.38, 13.5)


def _aisle_dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Aisle-aware Manhattan-like walking distance in warehouse meters."""
    ax, az = a
    bx, bz = b
    # If crossing between left and right rack blocks, route through central aisle / front apron
    if (ax < -5 and bx > 5) or (ax > 5 and bx < -5):
        cross_z = 12.2
        return abs(az - cross_z) + abs(ax - bx) + abs(bz - cross_z)
    if abs(ax - bx) < 3.0:
        return abs(ax - bx) + abs(az - bz)
    # Route via front cross-aisle (z=12.2) or back cross-aisle (z=-12.5)
    via_front = abs(az - 12.2) + abs(ax - bx) + abs(bz - 12.2)
    via_back = abs(az + 12.5) + abs(ax - bx) + abs(bz + 12.5)
    return min(via_front, via_back)


def _tour_length(order_pts: list[tuple[float, float]], depot: tuple[float, float]) -> float:
    if not order_pts:
        return 0.0
    total = _aisle_dist(depot, order_pts[0])
    for i in range(len(order_pts) - 1):
        total += _aisle_dist(order_pts[i], order_pts[i + 1])
    total += _aisle_dist(order_pts[-1], depot)
    return total


def _nearest_neighbor_2opt(
    items: list[tuple[OutboundOrder, StorageCell]],
    depot: tuple[float, float],
) -> list[tuple[OutboundOrder, StorageCell]]:
    if len(items) <= 2:
        return list(items)

    remaining = list(items)
    route: list[tuple[OutboundOrder, StorageCell]] = []
    cur = depot
    while remaining:
        best_idx = 0
        best_d = float("inf")
        for idx, (_ord, cell) in enumerate(remaining):
            d = _aisle_dist(cur, (cell.x, cell.z))
            if d < best_d:
                best_d = d
                best_idx = idx
        nxt = remaining.pop(best_idx)
        route.append(nxt)
        cur = (nxt[1].x, nxt[1].z)

    # 2-opt local improvement
    improved = True
    iters = 0
    while improved and iters < 30:
        improved = False
        iters += 1
        pts = [(c.x, c.z) for _o, c in route]
        cur_len = _tour_length(pts, depot)
        for i in range(len(route) - 1):
            for j in range(i + 2, len(route)):
                cand_route = route[:i] + list(reversed(route[i : j + 1])) + route[j + 1 :]
                cand_pts = [(c.x, c.z) for _o, c in cand_route]
                cand_len = _tour_length(cand_pts, depot)
                if cand_len + 0.05 < cur_len:
                    route = cand_route
                    cur_len = cand_len
                    improved = True
    return route


def _build_corridor_waypoints(
    route: list[tuple[OutboundOrder, StorageCell]],
) -> list[WaveWaypoint]:
    dx, dy, dz = SHIPPING_DEPOT
    pts: list[WaveWaypoint] = [WaveWaypoint(x=dx, y=dy, z=dz)]
    prev_x, prev_z = dx, dz

    for _ord, cell in route:
        corridor_x = -7.2 if cell.x < 0 else 7.2
        if abs(prev_x - cell.x) > 3.5:
            pts.append(WaveWaypoint(x=prev_x, y=0.38, z=12.2))
            pts.append(WaveWaypoint(x=corridor_x, y=0.38, z=12.2))
        elif abs(prev_x - corridor_x) > 0.5:
            pts.append(WaveWaypoint(x=corridor_x, y=0.38, z=prev_z))
        pts.append(WaveWaypoint(x=corridor_x, y=0.38, z=cell.z))
        pts.append(WaveWaypoint(x=cell.x, y=0.38, z=cell.z))
        pts.append(WaveWaypoint(x=cell.x, y=max(0.5, cell.y + 0.35), z=cell.z))
        pts.append(WaveWaypoint(x=cell.x, y=0.38, z=cell.z))
        prev_x, prev_z = cell.x, cell.z

    pts.append(WaveWaypoint(x=prev_x, y=0.38, z=12.2))
    pts.append(WaveWaypoint(x=dx, y=dy, z=dz))
    return pts


@router.post("/wave-route", response_model=WaveRouteResponse)
async def compute_wave_route(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WaveRouteResponse:
    wh = await _get_warehouse(db)
    stmt = select(OutboundOrder).where(
        OutboundOrder.warehouse_id == wh.id,
        OutboundOrder.status.in_(["new", "picking"]),
    )
    if user.role == "client":
        stmt = stmt.where(OutboundOrder.tenant_id == user.tenant_id)
    orders = list(await db.scalars(stmt.order_by(OutboundOrder.priority.desc(), OutboundOrder.id.asc())))

    cells = list(await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id)))
    cell_by_code = {c.code: c for c in cells}

    pairs: list[tuple[OutboundOrder, StorageCell]] = []
    for o in orders:
        if o.source_cell_code and o.source_cell_code in cell_by_code:
            pairs.append((o, cell_by_code[o.source_cell_code]))

    # If no active orders exist, fall back to a demo sample of up to 4 occupied cells
    if not pairs:
        return WaveRouteResponse(
            stops=[],
            waypoints=[],
            stop_cells=[],
            naive_distance_m=0.0,
            optimized_distance_m=0.0,
            saved_distance_m=0.0,
            saved_pct=0.0,
            estimated_time_min=0.0,
        )

    depot_2d = (SHIPPING_DEPOT[0], SHIPPING_DEPOT[2])
    naive_len = _tour_length([(c.x, c.z) for _o, c in pairs], depot_2d)
    optimized = _nearest_neighbor_2opt(pairs, depot_2d)
    opt_len = _tour_length([(c.x, c.z) for _o, c in optimized], depot_2d)

    stops: list[WaveRouteStop] = []
    prev = depot_2d
    for o, c in optimized:
        d = _aisle_dist(prev, (c.x, c.z))
        stops.append(
            WaveRouteStop(
                order_id=o.id,
                order_code=o.code,
                customer=o.customer,
                priority=o.priority,
                sku=o.sku,
                qty=o.qty,
                cell_code=c.code,
                x=c.x,
                y=c.y,
                z=c.z,
                distance_from_prev_m=round(d, 1),
            )
        )
        prev = (c.x, c.z)

    saved = max(0.0, naive_len - opt_len)
    saved_pct = round((saved / naive_len) * 100, 1) if naive_len > 0 else 0.0
    est_time_min = round((opt_len / 55.0) + len(stops) * 0.65, 1)

    return WaveRouteResponse(
        stops=stops,
        waypoints=_build_corridor_waypoints(optimized),
        stop_cells=[s.cell_code for s in stops],
        naive_distance_m=round(naive_len, 1),
        optimized_distance_m=round(opt_len, 1),
        saved_distance_m=round(saved, 1),
        saved_pct=saved_pct,
        estimated_time_min=est_time_min,
    )


@router.get("/slotting", response_model=list[SlottingRecommendation])
async def get_slotting_recommendations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SlottingRecommendation]:
    wh = await _get_warehouse(db)
    zones = list(await db.scalars(select(WarehouseZone).where(WarehouseZone.warehouse_id == wh.id)))
    zone_regime = {z.code: z.temp_regime for z in zones}

    cells = list(await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id)))
    cell_by_id = {c.id: c for c in cells}
    free_cells = [c for c in cells if not c.occupied]

    p_stmt = select(Pallet).where(
        Pallet.warehouse_id == wh.id,
        Pallet.frozen.is_(False),
        Pallet.cell_id.is_not(None),
    )
    if user.role == "client":
        p_stmt = p_stmt.where(Pallet.tenant_id == user.tenant_id)
    pallets = list(await db.scalars(p_stmt))

    # Count historical movements per pallet_code to detect hot SKUs
    mv_rows = (
        await db.execute(
            select(StockMovement.pallet_code, func.count(StockMovement.id))
            .where(StockMovement.warehouse_id == wh.id)
            .group_by(StockMovement.pallet_code)
        )
    ).all()
    mv_counts = {row[0]: int(row[1]) for row in mv_rows}

    depot_2d = (SHIPPING_DEPOT[0], SHIPPING_DEPOT[2])

    def _cell_cost(c: StorageCell) -> float:
        return _aisle_dist(depot_2d, (c.x, c.z)) + (c.level - 1) * 4.5

    # Rank candidate hot pallets positioned deep or high
    candidates: list[tuple[float, Pallet, StorageCell]] = []
    for p in pallets:
        cell = cell_by_id.get(p.cell_id) if p.cell_id else None
        if not cell:
            continue
        is_hot = p.abc_class == "A" or mv_counts.get(p.code, 0) >= 2
        if not is_hot:
            continue
        if cell.bay >= 3 or cell.level >= 2:
            score = _cell_cost(cell) + (10 if p.abc_class == "A" else 0) + mv_counts.get(p.code, 0) * 2
            candidates.append((score, p, cell))

    candidates.sort(key=lambda x: x[0], reverse=True)
    used_cell_ids: set[int] = set()
    recs: list[SlottingRecommendation] = []

    for _score, p, from_cell in candidates[:8]:
        cur_cost = _cell_cost(from_cell)
        compat = [
            c
            for c in free_cells
            if c.id not in used_cell_ids
            and zone_regime.get(c.zone, p.storage_regime) == p.storage_regime
            and c.max_weight_kg >= p.weight_kg
            and _cell_cost(c) + 1.5 < cur_cost
        ]
        if not compat:
            continue
        compat.sort(key=_cell_cost)
        target = compat[0]
        used_cell_ids.add(target.id)
        weekly_saved = round((cur_cost - _cell_cost(target)) * (8 if p.abc_class == "A" else 4), 1)
        reason = (
            f"Хит класса {p.abc_class} находится далеко/высоко ({from_cell.code}, ярус {from_cell.level}). "
            f"Перенос в {target.code} (ярус {target.level}, ближе к докам) соблюдает режим «{p.storage_regime}» "
            f"и лимит веса {target.max_weight_kg:.0f} кг."
        )
        recs.append(
            SlottingRecommendation(
                pallet_id=p.id,
                pallet_code=p.code,
                sku=p.sku,
                sku_name=p.sku_name,
                abc_class=p.abc_class,
                storage_regime=p.storage_regime,
                weight_kg=p.weight_kg,
                from_cell=from_cell.code,
                to_cell_id=target.id,
                to_cell=target.code,
                pallet_version=p.version,
                estimated_meters_saved_week=weekly_saved,
                reason=reason,
            )
        )

    return recs


@router.get("/safety-stock", response_model=list[SafetyStockItem])
async def get_safety_stock(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyStockItem]:
    wh = await _get_warehouse(db)
    p_stmt = select(Pallet).where(Pallet.warehouse_id == wh.id, Pallet.frozen.is_(False))
    if user.role == "client":
        p_stmt = p_stmt.where(Pallet.tenant_id == user.tenant_id)
    pallets = list(await db.scalars(p_stmt))

    grouped: dict[str, dict] = defaultdict(
        lambda: {
            "sku_name": "",
            "abc_class": "B",
            "storage_regime": "dry",
            "qty": 0,
            "count": 0,
        }
    )
    for p in pallets:
        g = grouped[p.sku]
        g["sku_name"] = p.sku_name
        g["abc_class"] = "A" if (g["abc_class"] == "A" or p.abc_class == "A") else p.abc_class
        g["storage_regime"] = p.storage_regime
        g["qty"] += p.qty
        g["count"] += 1

    items: list[SafetyStockItem] = []
    for sku, info in sorted(grouped.items()):
        is_critical_class = info["abc_class"] == "A" or sku in ("SKU-101", "SKU-309")
        threshold = 45 if is_critical_class else 30
        avg_daily = 6.5 if is_critical_class else 3.2
        current_qty = int(info["qty"])
        days_of_cover = round(current_qty / avg_daily, 1) if avg_daily > 0 else 99.0

        if current_qty < threshold * 0.7:
            status = "critical"
        elif current_qty < threshold:
            status = "warning"
        else:
            status = "ok"

        recommended = max(0, int(math.ceil((threshold * 1.4 - current_qty) / 5.0) * 5)) if status != "ok" else 0
        items.append(
            SafetyStockItem(
                sku=sku,
                sku_name=info["sku_name"],
                abc_class=info["abc_class"],
                storage_regime=info["storage_regime"],
                current_qty=current_qty,
                threshold_qty=threshold,
                avg_daily_demand=avg_daily,
                days_of_cover=days_of_cover,
                status=status,
                recommended_order_qty=recommended,
                pallet_count=info["count"],
            )
        )

    order_map = {"critical": 0, "warning": 1, "ok": 2}
    items.sort(key=lambda x: (order_map[x.status], x.days_of_cover))
    return items


@router.post("/copilot", response_model=CopilotResponse)
async def ask_copilot(
    body: CopilotRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CopilotResponse:
    wh = await _get_warehouse(db)
    q = body.question.lower()

    cells = list(await db.scalars(select(StorageCell).where(StorageCell.warehouse_id == wh.id)))
    cell_by_id = {c.id: c for c in cells}

    p_stmt = select(Pallet).where(Pallet.warehouse_id == wh.id)
    o_stmt = select(OutboundOrder).where(OutboundOrder.warehouse_id == wh.id)
    if user.role == "client":
        p_stmt = p_stmt.where(Pallet.tenant_id == user.tenant_id)
        o_stmt = o_stmt.where(OutboundOrder.tenant_id == user.tenant_id)

    pallets = list(await db.scalars(p_stmt))
    orders = list(await db.scalars(o_stmt))
    docks = list(await db.scalars(select(Dock).where(Dock.warehouse_id == wh.id)))
    agvs = list(await db.scalars(select(AgvRobot).where(AgvRobot.warehouse_id == wh.id)))

    # Expiring / FEFO query
    if any(k in q for k in ("срок", "годн", "fefo", "просроч", "expir", "парти")):
        exp_pallets = [p for p in pallets if p.expiry_date and not p.frozen]
        exp_pallets.sort(key=lambda p: p.expiry_date or "9999-99-99")
        top = exp_pallets[:4]
        hl = [cell_by_id[p.cell_id].code for p in top if p.cell_id in cell_by_id]
        lines = [
            f"• {p.code} ({p.sku}, партия {p.lot_number}) — до {p.expiry_date} · ячейка {cell_by_id[p.cell_id].code if p.cell_id in cell_by_id else 'STAGE'}"
            for p in top
        ]
        now_year = datetime.now(timezone.utc).year
        return CopilotResponse(
            answer=(
                f"Найдено {len(exp_pallets)} активных паллет с контролируемым сроком годности (FEFO, {now_year}).\n"
                + ("Первыми к отгрузке:\n" + "\n".join(lines) if lines else "Нет паллет с истекающим сроком.")
            ),
            metrics={"tracked_lots": len(exp_pallets), "highlighted": len(hl)},
            highlight_cells=hl,
            suggested_action="Сформировать заказы в порядке FEFO и подсветить ячейки в 3D.",
        )

    # Quarantine / frozen pallets
    if any(k in q for k in ("карантин", "заморож", "блок", "frozen", "hold", "quarant")):
        frz = [p for p in pallets if p.frozen]
        hl = [cell_by_id[p.cell_id].code for p in frz if p.cell_id in cell_by_id]
        details = ", ".join(f"{p.code} ({p.sku})" for p in frz[:6]) or "нет"
        return CopilotResponse(
            answer=f"Сейчас на карантине (заморожено) паллет: {len(frz)}. Список: {details}. Они исключены из автоподбора FEFO.",
            metrics={"frozen_pallets": len(frz), "frozen_units": sum(p.qty for p in frz)},
            highlight_cells=hl,
            suggested_action="Проверить акты QC в разделе «Остатки и Стеллажи».",
        )

    # Dock bottlenecks
    if any(k in q for k in ("док", "рамп", "фур", "пробк", "dock", "truck", "bottleneck", "узк")):
        busy_d = [d for d in docks if d.status == "occupied"]
        maint_d = [d for d in docks if d.status == "maintenance"]
        free_d = [d for d in docks if d.status == "free"]
        return CopilotResponse(
            answer=(
                f"Статус рампы ({len(docks)} доков): свободно {len(free_d)}, занято {len(busy_d)}, на ТО {len(maint_d)}."
                + (f" Внимание: на ремонте {', '.join(d.code for d in maint_d)}." if maint_d else " Узких мест на доках нет.")
            ),
            metrics={"free": len(free_d), "occupied": len(busy_d), "maintenance": len(maint_d)},
            highlight_cells=[],
            suggested_action="При перегрузке перенаправьте прибывающие фуры в свободный док на экране «3D Двойник»."
            if len(free_d) <= 1
            else None,
        )

    # AGV fleet
    if any(k in q for k in ("робот", "agv", "батаре", "заряд", "техник")):
        carrying = [a for a in agvs if a.status == "carrying"]
        low_bat = [a for a in agvs if a.battery_pct < 35]
        avg_bat = round(sum(a.battery_pct for a in agvs) / len(agvs), 1) if agvs else 0.0
        return CopilotResponse(
            answer=(
                f"Флот AGV: {len(agvs)} роботов, в работе (carrying): {len(carrying)}, средний заряд: {avg_bat}%, "
                f"всего выполнено задач: {sum(a.tasks_completed for a in agvs)}."
                + (f" Низкий заряд у {', '.join(a.code for a in low_bat)}." if low_bat else " Батареи в норме.")
            ),
            metrics={"agv_total": len(agvs), "carrying": len(carrying), "avg_battery_pct": avg_bat},
            highlight_cells=[],
            suggested_action="Отправьте роботов с низким зарядом на док-станцию." if low_bat else None,
        )

    # Safety stock / shortages
    if any(k in q for k in ("запас", "дефицит", "нехват", "дозакуп", "stock", "shortag", "остат")):
        ss = await get_safety_stock(user=user, db=db)
        low = [x for x in ss if x.status != "ok"]
        lines = [
            f"• {x.sku} ({x.sku_name}): {x.current_qty} шт / порог {x.threshold_qty} шт (хватит на {x.days_of_cover} дн.) → дозаказать {x.recommended_order_qty} шт"
            for x in low
        ]
        return CopilotResponse(
            answer=(
                f"Анализ неснижаемого запаса: {len(low)} SKU требуют пополнения.\n"
                + ("\n".join(lines) if lines else "Все позиции выше минимального порога.")
            ),
            metrics={"total_sku": len(ss), "low_sku": len(low)},
            highlight_cells=[],
            suggested_action="Нажмите «Создать ASN-дозакупку» в таблице Safety Stock ниже." if low else None,
        )

    # Slotting tips
    if any(k in q for k in ("слот", "перестанов", "оптимиз", "абц", "abc", "slotting", "маршрут")):
        recs = await get_slotting_recommendations(user=user, db=db)
        hl = [r.from_cell for r in recs[:5]]
        total_saved = round(sum(r.estimated_meters_saved_week for r in recs), 1)
        return CopilotResponse(
            answer=(
                f"AI Slotting нашёл {len(recs)} перестановок с потенциальной экономией {total_saved} м/нед. "
                + (
                    f"Топ-рекомендация: перенести {recs[0].pallet_code} ({recs[0].sku}) из {recs[0].from_cell} → {recs[0].to_cell}."
                    if recs
                    else "Размещение уже близко к оптимальному."
                )
            ),
            metrics={"recommendations": len(recs), "saved_m_per_week": total_saved},
            highlight_cells=hl,
            suggested_action="Примените перестановку прямо из блока AI Slotting." if recs else None,
        )

    # Default: Urgent orders & overall shift briefing
    active_orders = [o for o in orders if o.status in ("new", "picking")]
    urgent = [o for o in active_orders if o.priority == "urgent"]
    hl = list(dict.fromkeys([o.source_cell_code for o in (urgent or active_orders) if o.source_cell_code]))
    occ = sum(1 for c in cells if c.occupied)
    occ_pct = round((occ / len(cells)) * 100, 1) if cells else 0.0
    return CopilotResponse(
        answer=(
            f"Сводка смены {wh.code}: заполненность склада {occ_pct}% ({occ}/{len(cells)} ячеек). "
            f"Активных заказов к отбору: {len(active_orders)} (срочных: {len(urgent)}). "
            f"Свободных доков: {sum(1 for d in docks if d.status == 'free')}/{len(docks)}, "
            f"активных роботов AGV: {sum(1 for a in agvs if a.status != 'charging')}/{len(agvs)}."
        ),
        metrics={
            "occupancy_pct": occ_pct,
            "active_orders": len(active_orders),
            "urgent_orders": len(urgent),
        },
        highlight_cells=hl,
        suggested_action="Постройте оптимальную волну отбора (TSP) и визуализируйте её в 3D." if active_orders else None,
    )
