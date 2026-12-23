from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user, require_roles
from ..db import get_db
from ..models import BillingInvoice, Pallet, StockMovement, StorageCell, Tenant, User
from ..outbox import compute_kpis, enqueue_outbox, save_idempotency
from ..schemas import (
    BillingInvoiceOut,
    InvoiceCreateRequest,
    LivePatchPayload,
    PalletLabelOut,
    TenantBillingSummary,
)
from .warehouse import _check_idempotency, _get_warehouse

router = APIRouter()


async def _calc_tenant_summary(db: AsyncSession, tenant: Tenant, period_days: int) -> TenantBillingSummary:
    active_pallets = int(
        (await db.scalar(select(func.count(Pallet.id)).where(Pallet.tenant_id == tenant.id))) or 0
    )
    ops_count = int(
        (await db.scalar(select(func.count(StockMovement.id)).where(StockMovement.tenant_id == tenant.id))) or 0
    )
    pallet_days = active_pallets * period_days
    storage_amount = round(pallet_days * tenant.storage_rate_per_pallet_day, 2)
    handling_amount = round(ops_count * tenant.handling_fee_per_op, 2)
    return TenantBillingSummary(
        tenant_id=tenant.id,
        tenant_code=tenant.code,
        tenant_name=tenant.name,
        period_days=period_days,
        active_pallets=active_pallets,
        pallet_days=pallet_days,
        operations_count=ops_count,
        storage_rate_per_pallet_day=tenant.storage_rate_per_pallet_day,
        handling_fee_per_op=tenant.handling_fee_per_op,
        storage_amount=storage_amount,
        handling_amount=handling_amount,
        total_amount=round(storage_amount + handling_amount, 2),
        currency="KZT",
    )


@router.get("/api/v1/billing/summary", response_model=list[TenantBillingSummary], tags=["billing"])
async def billing_summary(
    period_days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TenantBillingSummary]:
    stmt = select(Tenant).order_by(Tenant.id)
    if user.role == "client":
        stmt = stmt.where(Tenant.id == user.tenant_id)
    tenants = list(await db.scalars(stmt))
    return [await _calc_tenant_summary(db, t, period_days) for t in tenants]


@router.get("/api/v1/billing/invoices", response_model=list[BillingInvoiceOut], tags=["billing"])
async def list_invoices(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[BillingInvoiceOut]:
    stmt = select(BillingInvoice).order_by(desc(BillingInvoice.id))
    if user.role == "client":
        stmt = stmt.where(BillingInvoice.tenant_id == user.tenant_id)
    rows = list(await db.scalars(stmt))
    return [BillingInvoiceOut.model_validate(inv) for inv in rows]


@router.post("/api/v1/billing/invoices", response_model=BillingInvoiceOut, status_code=201, tags=["billing"])
async def create_invoice(
    body: InvoiceCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
) -> BillingInvoiceOut | JSONResponse:
    cached = await _check_idempotency(db, idempotency_key, request)
    if cached is not None:
        return cached

    tenant = await db.scalar(select(Tenant).where(Tenant.id == body.tenant_id))
    if not tenant:
        raise HTTPException(status_code=404, detail="Поклажедатель (tenant) не найден")

    summary = await _calc_tenant_summary(db, tenant, body.period_days)
    last_id = (await db.scalar(select(BillingInvoice.id).order_by(desc(BillingInvoice.id)).limit(1))) or 0
    inv_num = f"INV-2026-{last_id + 1:04d}"

    inv = BillingInvoice(
        invoice_number=inv_num,
        tenant_id=tenant.id,
        period_days=summary.period_days,
        pallet_days=summary.pallet_days,
        operations_count=summary.operations_count,
        storage_amount=summary.storage_amount,
        handling_amount=summary.handling_amount,
        total_amount=summary.total_amount,
        currency="KZT",
        status="issued",
        created_by=user.username,
    )
    db.add(inv)
    await db.flush()
    await db.refresh(inv)

    out = BillingInvoiceOut.model_validate(inv)
    wh = await _get_warehouse(db)
    kpis = await compute_kpis(db, wh.id)
    enqueue_outbox(
        db,
        event_type="billing.invoice_issued",
        entity_type="invoice",
        entity_id=inv.id,
        actor_username=user.username,
        payload={
            "invoice_number": inv.invoice_number,
            "tenant_code": tenant.code,
            "total_amount": inv.total_amount,
            "message": f"Выставлен счёт {inv.invoice_number} ({tenant.code}) на {inv.total_amount:,.0f} KZT",
        },
        patch=LivePatchPayload(kpis=kpis).model_dump(mode="json", exclude_none=True),
    )
    save_idempotency(db, key=idempotency_key, method=request.method, path=request.url.path, status_code=201, response_body=out.model_dump(mode="json"))
    await db.commit()
    return out


@router.get("/api/v1/pallets/{pallet_id}/label", response_model=PalletLabelOut, tags=["labels"])
async def get_pallet_label(
    pallet_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PalletLabelOut:
    pallet = await db.scalar(select(Pallet).where(Pallet.id == pallet_id))
    if not pallet:
        raise HTTPException(status_code=404, detail="Паллета не найдена")
    if user.role == "client" and pallet.tenant_id != user.tenant_id:
        raise HTTPException(status_code=403, detail="Нет доступа к этикетке чужого поклажедателя")

    cell = await db.scalar(select(StorageCell).where(StorageCell.id == pallet.cell_id)) if pallet.cell_id else None
    tenant = await db.scalar(select(Tenant).where(Tenant.id == pallet.tenant_id)) if pallet.tenant_id else None
    cell_code = cell.code if cell else "STAGE"
    tenant_code = tenant.code if tenant else "WH-01"
    barcode = f"WT|{pallet.code}|{pallet.sku}|{cell_code}|{pallet.lot_number}"

    zpl = (
        "^XA\n"
        "^CI28\n"
        f"^FO40,30^A0N,42,42^FD{pallet.code}^FS\n"
        f"^FO40,85^A0N,28,28^FDSKU: {pallet.sku}  QTY: {pallet.qty}^FS\n"
        f"^FO40,125^A0N,24,24^FDCELL: {cell_code}  REGIME: {pallet.storage_regime.upper()}^FS\n"
        f"^FO40,160^A0N,24,24^FDLOT: {pallet.lot_number}  WT: {pallet.weight_kg:.0f}kg^FS\n"
        f"^FO40,195^A0N,22,22^FDTENANT: {tenant_code}  EXP: {pallet.expiry_date or 'N/A'}^FS\n"
        f"^FO460,40^BQN,2,6^FDQA,{barcode}^FS\n"
        f"^FO40,245^BY2^BCN,60,Y,N,N^FD{pallet.code}^FS\n"
        "^XZ"
    )
    return PalletLabelOut(
        pallet_id=pallet.id,
        pallet_code=pallet.code,
        sku=pallet.sku,
        sku_name=pallet.sku_name,
        lot_number=pallet.lot_number,
        expiry_date=pallet.expiry_date,
        storage_regime=pallet.storage_regime,
        weight_kg=pallet.weight_kg,
        qty=pallet.qty,
        cell_code=cell_code,
        tenant_code=tenant_code,
        barcode=barcode,
        zpl=zpl,
    )
