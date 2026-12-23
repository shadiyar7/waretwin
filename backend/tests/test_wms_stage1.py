from __future__ import annotations

import asyncio
import json
import time
import uuid

import httpx
import websockets

BASE_URL = "http://localhost:8000"
WS_URL = "ws://localhost:8000/ws/warehouse"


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


def test_idempotency_key_and_optimistic_lock() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        snap = client.get("/api/v1/warehouse/snapshot").json()
        pallet = next(p for p in snap["pallets"] if not p["frozen"])
        free_cell = next(c for c in snap["cells"] if not c["occupied"])
        idem_key = f"pytest-idem-{uuid.uuid4()}"

        body = {
            "target_cell_id": free_cell["id"],
            "expected_version": pallet["version"],
        }
        r1 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers={"Idempotency-Key": idem_key},
        )
        assert r1.status_code == 200, r1.text
        moved = r1.json()
        assert moved["version"] == pallet["version"] + 1
        assert moved["cell_id"] == free_cell["id"]

        r2 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers={"Idempotency-Key": idem_key},
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["version"] == moved["version"]

        r3 = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json=body,
            headers={"Idempotency-Key": f"pytest-stale-{uuid.uuid4()}"},
        )
        assert r3.status_code == 409, r3.text


def test_outbox_kafka_worker_redis_ws_patch() -> None:
    async def _run() -> None:
        async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
            snap = (await client.get("/api/v1/warehouse/snapshot")).json()
            pallet = next(p for p in snap["pallets"] if not p["frozen"])
            free_cell = next(c for c in snap["cells"] if not c["occupied"])

            async with websockets.connect(WS_URL) as ws:
                hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                assert hello["event_type"] == "ws.connected"

                res = await client.post(
                    f"/api/v1/pallets/{pallet['id']}/move",
                    json={
                        "target_cell_id": free_cell["id"],
                        "expected_version": pallet["version"],
                    },
                    headers={"Idempotency-Key": f"pytest-ws-{uuid.uuid4()}"},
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
                assert len(received["patch"]["cells"]) >= 1
                assert "kpis" in received["patch"]
                assert received["audit_event"]["event_id"] == received["event_id"]

            await asyncio.sleep(0.5)
            health = (await client.get("/api/v1/health")).json()
            assert health["outbox_pending"] == 0

    asyncio.run(_run())


def test_asn_putaway_creates_pallet_and_ledger() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        r_create = client.post(
            "/api/v1/asn",
            json={
                "supplier": "Pytest Supplier",
                "sku": "SKU-101",
                "sku_name": "OLED Дисплеи 55\"",
                "expected_qty": 15,
            },
            headers={"Idempotency-Key": f"pytest-asn-{uuid.uuid4()}"},
        )
        assert r_create.status_code == 201, r_create.text
        asn = r_create.json()
        assert asn["status"] == "expected"

        r_arrive = client.post(
            f"/api/v1/asn/{asn['id']}/arrive",
            json={"expected_version": asn["version"]},
            headers={"Idempotency-Key": f"pytest-arrive-{uuid.uuid4()}"},
        )
        assert r_arrive.status_code == 200, r_arrive.text
        arrived = r_arrive.json()
        assert arrived["status"] == "arrived"

        r_put = client.post(
            f"/api/v1/asn/{asn['id']}/putaway",
            json={"expected_version": arrived["version"]},
            headers={"Idempotency-Key": f"pytest-putaway-{uuid.uuid4()}"},
        )
        assert r_put.status_code == 200, r_put.text
        done = r_put.json()
        assert done["status"] == "putaway_done"
        assert done["pallet_id"] is not None

        snap = client.get("/api/v1/warehouse/snapshot").json()
        assert any(
            m["movement_type"] == "inbound" and m["ref_code"] == done["code"]
            for m in snap["stock_movements"]
        )


def test_order_picking_and_freeze_guard() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        snap = client.get("/api/v1/warehouse/snapshot").json()
        pallet = next(p for p in snap["pallets"] if not p["frozen"])
        free_cell = next(c for c in snap["cells"] if not c["occupied"])

        # Freeze pallet -> move must return 409 Conflict
        r_frz = client.patch(
            f"/api/v1/pallets/{pallet['id']}/freeze",
            json={"frozen": True, "expected_version": pallet["version"]},
            headers={"Idempotency-Key": f"pytest-frz-{uuid.uuid4()}"},
        )
        assert r_frz.status_code == 200, r_frz.text
        frz = r_frz.json()
        assert frz["frozen"] is True

        r_blocked = client.post(
            f"/api/v1/pallets/{pallet['id']}/move",
            json={"target_cell_id": free_cell["id"], "expected_version": frz["version"]},
            headers={"Idempotency-Key": f"pytest-blk-{uuid.uuid4()}"},
        )
        assert r_blocked.status_code == 409

        # Unfreeze pallet
        r_unfrz = client.patch(
            f"/api/v1/pallets/{pallet['id']}/freeze",
            json={"frozen": False, "expected_version": frz["version"]},
            headers={"Idempotency-Key": f"pytest-unfrz-{uuid.uuid4()}"},
        )
        assert r_unfrz.status_code == 200

        # Create outbound order and advance to shipped
        r_ord = client.post(
            "/api/v1/orders",
            json={"customer": "Pytest Client", "priority": "urgent", "sku": pallet["sku"], "qty": 2},
            headers={"Idempotency-Key": f"pytest-ord-{uuid.uuid4()}"},
        )
        assert r_ord.status_code == 201, r_ord.text
        ord_data = r_ord.json()

        for expected_status in ("picking", "packed", "shipped"):
            r_adv = client.post(
                f"/api/v1/orders/{ord_data['id']}/advance",
                json={"expected_version": ord_data["version"]},
                headers={"Idempotency-Key": f"pytest-adv-{uuid.uuid4()}"},
            )
            assert r_adv.status_code == 200, r_adv.text
            ord_data = r_adv.json()
            assert ord_data["status"] == expected_status

        snap2 = client.get("/api/v1/warehouse/snapshot").json()
        assert any(
            m["movement_type"] == "pick" and m["ref_code"] == ord_data["code"]
            for m in snap2["stock_movements"]
        )


def test_analytics_and_simulation() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        an = client.get("/api/v1/analytics")
        assert an.status_code == 200, an.text
        data = an.json()
        assert len(data["zones"]) == 3
        assert len(data["abc"]) == 3
        assert data["agv_total"] >= 4

        sim = client.post(
            "/api/v1/simulate/scenario",
            json={"scenario": "agv_dispatch"},
            headers={"Idempotency-Key": f"pytest-sim-{uuid.uuid4()}"},
        )
        assert sim.status_code == 200, sim.text
        assert sim.json()["status"] == "ok"
