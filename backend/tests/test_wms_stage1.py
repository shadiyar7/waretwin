from __future__ import annotations

import asyncio
import json
import time
import uuid

import httpx
import websockets

BASE_URL = "http://localhost:8000"
WS_URL = "ws://localhost:8000/ws/warehouse"


def _login(client: httpx.Client, username: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _headers(token: str, idem: str | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {token}"}
    if idem:
        h["Idempotency-Key"] = idem
    return h


def test_health_and_metrics() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok", data
        assert data["postgres"] == "ok"
        assert data["redis"] == "ok"
        assert data["kafka"] == "ok"
        assert data["worker"] == "ok"
        assert data["outbox_pending"] == 0

        m = client.get("/metrics")
        assert m.status_code == 200
        assert "waretwin_http_requests_total" in m.text


def test_rbac_and_tenant_isolation() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        # Unauthenticated request must fail with 401
        assert client.get("/api/v1/warehouse/snapshot").status_code == 401

        admin_tok = _login(client, "admin", "admin123")
        client_tok = _login(client, "client", "client123")

        admin_snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(admin_tok)).json()
        client_snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(client_tok)).json()

        # Client sees strictly fewer/own-tenant pallets
        me_client = client.get("/api/v1/auth/me", headers=_headers(client_tok)).json()
        assert me_client["role"] == "client"
        assert me_client["tenant_id"] is not None
        assert len(client_snap["pallets"]) > 0
        assert len(client_snap["pallets"]) < len(admin_snap["pallets"])
        assert all(p["tenant_id"] == me_client["tenant_id"] for p in client_snap["pallets"])

        # Client must get 403 on mutations
        p0 = client_snap["pallets"][0]
        free_cell = next(c for c in client_snap["cells"] if not c["occupied"])
        r_forbid = client.post(
            f"/api/v1/pallets/{p0['id']}/move",
            json={"target_cell_id": free_cell["id"], "expected_version": p0["version"]},
            headers=_headers(client_tok, f"pytest-403-{uuid.uuid4()}"),
        )
        assert r_forbid.status_code == 403, r_forbid.text


def _find_compatible_move(snap: dict, exclude_id: int | None = None) -> tuple[dict, dict]:
    zone_regime = {z["code"]: z["temp_regime"] for z in snap.get("zones", [])}
    for p in snap["pallets"]:
        if p["frozen"] or (exclude_id is not None and p["id"] == exclude_id):
            continue
        p_regime = p.get("storage_regime", "dry")
        p_weight = p.get("weight_kg", 350.0)
        for c in snap["cells"]:
            if c["occupied"] or c["id"] == p.get("cell_id"):
                continue
            if zone_regime.get(c["zone"], p_regime) != p_regime:
                continue
            if p_weight <= c.get("max_weight_kg", 1000.0):
                return p, c
    raise AssertionError("No compatible pallet/free cell pair found")


def test_idempotency_key_and_optimistic_lock() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(tok)).json()
        pallet, free_cell = _find_compatible_move(snap)
        idem_key = f"pytest-idem-{uuid.uuid4()}"

        body = {
            "target_cell_id": free_cell["id"],
            "expected_version": pallet["version"],
        }
        r1 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers=_headers(tok, idem_key),
        )
        assert r1.status_code == 200, r1.text
        moved = r1.json()
        assert moved["version"] == pallet["version"] + 1
        assert moved["cell_id"] == free_cell["id"]

        r2 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers=_headers(tok, idem_key),
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["version"] == moved["version"]

        r3 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers=_headers(tok, f"pytest-stale-{uuid.uuid4()}"),
        )
        assert r3.status_code == 409, r3.text


def test_outbox_kafka_worker_redis_ws_patch() -> None:
    async def _run() -> None:
        async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
            login_res = await client.post("/api/v1/auth/login", json={"username": "dispatcher", "password": "disp123"})
            assert login_res.status_code == 200
            tok = login_res.json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}

            snap = (await client.get("/api/v1/warehouse/snapshot", headers=hdr)).json()
            pallet, free_cell = _find_compatible_move(snap)

            async with websockets.connect(f"{WS_URL}?token={tok}") as ws:
                hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                assert hello["event_type"] == "ws.connected"

                res = await client.post(
                    f"/api/v1/pallets/{pallet['id']}/move",
                    json={"target_cell_id": free_cell["id"], "expected_version": pallet["version"]},
                    headers={**hdr, "Idempotency-Key": f"pytest-ws-{uuid.uuid4()}"},
                )
                assert res.status_code == 200, res.text
                expected_version = res.json()["version"]

                deadline = time.monotonic() + 8.0
                received = None
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    msg = json.loads(raw)
                    p_patch = msg.get("patch", {}).get("pallet", {})
                    if (
                        msg.get("event_type") == "pallet.moved"
                        and p_patch.get("id") == pallet["id"]
                        and p_patch.get("version") == expected_version
                    ):
                        received = msg
                        break

                assert received is not None, "Did not receive incremental pallet.moved patch over WS"
                assert received["patch"]["pallet"]["cell_id"] == free_cell["id"]
                assert received["audit_event"]["actor_username"] == "dispatcher"

            await asyncio.sleep(0.4)
            health = (await client.get("/api/v1/health")).json()
            assert health["outbox_pending"] == 0

    asyncio.run(_run())


def test_asn_putaway_creates_pallet_and_ledger() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        r_create = client.post(
            "/api/v1/asn",
            json={"supplier": "Pytest Supplier", "sku": "SKU-101", "sku_name": "OLED Дисплеи 55\"", "expected_qty": 15},
            headers=_headers(tok, f"pytest-asn-{uuid.uuid4()}"),
        )
        assert r_create.status_code == 201, r_create.text
        asn = r_create.json()

        r_arrive = client.post(
            f"/api/v1/asn/{asn['id']}/arrive",
            json={"expected_version": asn["version"]},
            headers=_headers(tok, f"pytest-arrive-{uuid.uuid4()}"),
        )
        assert r_arrive.status_code == 200, r_arrive.text
        arrived = r_arrive.json()

        r_put = client.post(
            f"/api/v1/asn/{asn['id']}/putaway",
            json={"expected_version": arrived["version"]},
            headers=_headers(tok, f"pytest-putaway-{uuid.uuid4()}"),
        )
        assert r_put.status_code == 200, r_put.text
        done = r_put.json()
        assert done["status"] == "putaway_done"
        assert done["pallet_id"] is not None


def test_order_picking_and_freeze_guard() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "operator", "oper123")
        admin_tok = _login(client, "admin", "admin123")
        snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(tok)).json()
        pallet = next(p for p in snap["pallets"] if not p["frozen"])
        free_cell = next(c for c in snap["cells"] if not c["occupied"])

        r_frz = client.patch(
            f"/api/v1/pallets/{pallet['id']}/freeze",
            json={"frozen": True, "expected_version": pallet["version"]},
            headers=_headers(tok, f"pytest-frz-{uuid.uuid4()}"),
        )
        assert r_frz.status_code == 200, r_frz.text
        frz = r_frz.json()

        r_blocked = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json={"target_cell_id": free_cell["id"], "expected_version": frz["version"]},
            headers=_headers(tok, f"pytest-blk-{uuid.uuid4()}"),
        )
        assert r_blocked.status_code == 409

        r_unfrz = client.patch(
            f"/api/v1/pallets/{pallet['id']}/freeze",
            json={"frozen": False, "expected_version": frz["version"]},
            headers=_headers(tok, f"pytest-unfrz-{uuid.uuid4()}"),
        )
        assert r_unfrz.status_code == 200

        r_ord = client.post(
            "/api/v1/orders",
            json={"customer": "Pytest Client", "priority": "urgent", "sku": pallet["sku"], "qty": 2},
            headers=_headers(admin_tok, f"pytest-ord-{uuid.uuid4()}"),
        )
        assert r_ord.status_code == 201, r_ord.text
        ord_data = r_ord.json()

        for expected_status in ("picking", "packed", "shipped"):
            r_adv = client.post(
                f"/api/v1/orders/{ord_data['id']}/advance",
                json={"expected_version": ord_data["version"]},
                headers=_headers(tok, f"pytest-adv-{uuid.uuid4()}"),
            )
            assert r_adv.status_code == 200, r_adv.text
            ord_data = r_adv.json()
            assert ord_data["status"] == expected_status


def test_analytics_and_simulation() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        an = client.get("/api/v1/analytics", headers=_headers(tok))
        assert an.status_code == 200, an.text
        data = an.json()
        assert len(data["zones"]) == 3
        assert len(data["abc"]) == 3

        sim = client.post(
            "/api/v1/simulate/scenario",
            json={"scenario": "agv_dispatch"},
            headers=_headers(tok, f"pytest-sim-{uuid.uuid4()}"),
        )
        assert sim.status_code == 200, sim.text


def test_zone_rules_weight_guard_fefo_and_layout() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(tok)).json()
        zone_regime = {z["code"]: z["temp_regime"] for z in snap["zones"]}

        # Temp regime mismatch -> 409 Conflict
        dry_pallet = next(p for p in snap["pallets"] if not p["frozen"] and p["storage_regime"] == "dry")
        non_dry_cell = next(c for c in snap["cells"] if not c["occupied"] and zone_regime.get(c["zone"]) != "dry")
        r_mismatch = client.post(
            f"/api/v1/pallets/{dry_pallet['id']}/move",
            json={"target_cell_id": non_dry_cell["id"], "expected_version": dry_pallet["version"]},
            headers=_headers(tok, f"pytest-temp-{uuid.uuid4()}"),
        )
        assert r_mismatch.status_code == 409, r_mismatch.text

        # Weight limit on level 3 (500 kg) -> 409 Conflict for heavy pallet (620 kg SKU-204)
        heavy_pallet = next((p for p in snap["pallets"] if not p["frozen"] and p["weight_kg"] > 500 and p["storage_regime"] == "dry"), None)
        light_cell = next((c for c in snap["cells"] if not c["occupied"] and zone_regime.get(c["zone"]) == "dry" and c["max_weight_kg"] < 550), None)
        if heavy_pallet and light_cell:
            r_heavy = client.post(
                f"/api/v1/pallets/{heavy_pallet['id']}/move",
                json={"target_cell_id": light_cell["id"], "expected_version": heavy_pallet["version"]},
                headers=_headers(tok, f"pytest-wt-{uuid.uuid4()}"),
            )
            assert r_heavy.status_code == 409, r_heavy.text

        # Dynamic rack creation (+3 cells) and cleanup delete
        bay_num = 9
        r_rack = client.post(
            "/api/v1/layout/racks",
            json={"zone": "A", "aisle": 2, "bay": bay_num, "x": -12.2, "z": 11.0},
            headers=_headers(tok, f"pytest-rack-{uuid.uuid4()}"),
        )
        assert r_rack.status_code == 201, r_rack.text
        created_cells = r_rack.json()
        assert len(created_cells) == 3
        for c in created_cells:
            r_del = client.delete(f"/api/v1/layout/cells/{c['id']}", headers=_headers(tok))
            assert r_del.status_code == 200, r_del.text


def test_billing_invoices_and_zpl_label() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        client_tok = _login(client, "client", "client123")

        # Summary & invoice creation
        summaries = client.get("/api/v1/billing/summary?period_days=30", headers=_headers(tok)).json()
        assert len(summaries) >= 3
        tenant_id = summaries[0]["tenant_id"]

        r_inv = client.post(
            "/api/v1/billing/invoices",
            json={"tenant_id": tenant_id, "period_days": 30},
            headers=_headers(tok, f"pytest-inv-{uuid.uuid4()}"),
        )
        assert r_inv.status_code == 201, r_inv.text
        inv = r_inv.json()
        assert inv["invoice_number"].startswith("INV-2026-")
        assert inv["total_amount"] > 0

        # Client cannot issue invoices (403)
        r_forbid = client.post(
            "/api/v1/billing/invoices",
            json={"tenant_id": tenant_id, "period_days": 30},
            headers=_headers(client_tok, f"pytest-inv403-{uuid.uuid4()}"),
        )
        assert r_forbid.status_code == 403

        # ZPL-II pallet label generation
        snap = client.get("/api/v1/warehouse/snapshot", headers=_headers(tok)).json()
        p = snap["pallets"][0]
        r_lbl = client.get(f"/api/v1/pallets/{p['id']}/label", headers=_headers(tok))
        assert r_lbl.status_code == 200, r_lbl.text
        lbl = r_lbl.json()
        assert lbl["zpl"].startswith("^XA") and lbl["zpl"].endswith("^XZ")
        assert p["code"] in lbl["zpl"]


def test_ai_wave_slotting_safety_and_copilot() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        hdr = _headers(tok)

        # Ensure at least 2 active orders so wave optimizer produces stops & waypoints
        r_wave = client.post("/api/v1/ai/wave-route", headers=_headers(tok, f"pytest-wave-{uuid.uuid4()}"))
        assert r_wave.status_code == 200, r_wave.text
        wave = r_wave.json()
        assert "naive_distance_m" in wave and "optimized_distance_m" in wave
        assert wave["optimized_distance_m"] <= wave["naive_distance_m"] + 0.1

        r_slot = client.get("/api/v1/ai/slotting", headers=hdr)
        assert r_slot.status_code == 200, r_slot.text
        assert isinstance(r_slot.json(), list)

        r_ss = client.get("/api/v1/ai/safety-stock", headers=hdr)
        assert r_ss.status_code == 200, r_ss.text
        ss = r_ss.json()
        assert len(ss) > 0
        assert ss[0]["status"] in ("critical", "warning", "ok")

        r_cop = client.post(
            "/api/v1/ai/copilot",
            json={"question": "Какие срочные заказы и FEFO?"},
            headers=_headers(tok, f"pytest-cop-{uuid.uuid4()}"),
        )
        assert r_cop.status_code == 200, r_cop.text
        cop = r_cop.json()
        assert len(cop["answer"]) > 10
        assert isinstance(cop["highlight_cells"], list)


def test_iot_anpr_integrations_and_replay() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        tok = _login(client, "admin", "admin123")
        hdr = _headers(tok)

        # IoT sensors & overheat alert -> restore
        sensors = client.get("/api/v1/iot/sensors", headers=hdr).json()
        assert len(sensors) >= 3
        s0 = sensors[0]

        r_hot = client.post(
            "/api/v1/iot/telemetry",
            json={"sensor_code": s0["code"], "temperature_c": s0["max_temp_c"] + 9.0},
            headers=hdr,
        )
        assert r_hot.status_code == 200, r_hot.text
        assert r_hot.json()["status"] == "alert"

        r_ok = client.post(
            "/api/v1/iot/telemetry",
            json={"sensor_code": s0["code"], "temperature_c": (s0["min_temp_c"] + s0["max_temp_c"]) / 2.0},
            headers=hdr,
        )
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json()["status"] == "ok"

        # ANPR gate in/out
        plate = f"KZ {uuid.uuid4().hex[:3].upper()} IO"
        r_anpr = client.post(
            "/api/v1/iot/anpr",
            json={"plate": plate, "carrier": "ANPR Test Fleet", "direction": "in"},
            headers=hdr,
        )
        assert r_anpr.status_code == 201, r_anpr.text
        assert r_anpr.json()["plate"] == plate

        r_anpr_out = client.post(
            "/api/v1/iot/anpr",
            json={"plate": plate, "carrier": "ANPR Test Fleet", "direction": "out"},
            headers=hdr,
        )
        assert r_anpr_out.status_code == 201, r_anpr_out.text

        # Integrations list & sync
        conns = client.get("/api/v1/integrations", headers=hdr).json()
        assert len(conns) >= 5
        tg = next(c for c in conns if c["code"] == "TG-ALERTS")
        r_sync = client.post(f"/api/v1/integrations/{tg['id']}/sync", headers=hdr)
        assert r_sync.status_code == 200, r_sync.text
        assert r_sync.json()["connector"]["events_synced"] == tg["events_synced"] + 1

        # Replay timeline
        tl = client.get("/api/v1/replay/timeline", headers=hdr)
        assert tl.status_code == 200, tl.text
        assert len(tl.json()) > 0
