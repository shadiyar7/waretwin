# WareTwin 3D — WMS Digital Twin (FastAPI + PostgreSQL + Redis + Kafka + Vue 3 + Three.js)

Чистая MIT-реализация 3D-склада (Digital Twin + реальный WMS-учёт), спроектированная с учётом всех узких мест типичных 3D-демо:
- **Real ACID Persistence (PostgreSQL):** блокировка строк (`SELECT ... FOR UPDATE`) и Optimistic Locking (`version`) против гонок операторов.
- **Event-Driven Pipeline (Kafka + Redis):** `REST Command -> PostgreSQL Commit -> Kafka (wms.events) -> Kafka Consumer -> Audit Log + Redis Pub/Sub (wms:live) -> WebSocket Broadcast -> Vue 3 + Three.js`.
- **Безопасный Vue 3 + Three.js:** движок `WarehouseEngine` изолирован от Vue Reactivity (никаких `ref`/`reactive` над Three.js-объектами), `InstancedMesh` для паллет/стеллажей, 2048px тени, строгий `dispose()`, пауза при сворачивании вкладки, режим **«Срез крыши»** и автоматический **2D-фоллбэк** при потере WebGL.

> Рекомендуется открыть директорию `/Users/shadiyar/.gemini/antigravity/scratch/waretwin` как активный workspace в IDE.

---

## Архитектура потока событий

```text
[Vue 3 + Three.js / 2D Fallback]
   │  REST (expected_version)             ▲ WebSocket (/ws/warehouse)
   ▼                                      │
[FastAPI Backend] ──(SELECT FOR UPDATE)──▶ [PostgreSQL]
   │
   └─▶ Kafka Producer (wms.events)
          │
          ▼
     [Apache Kafka KRaft]
          │
          ▼
     Kafka Consumer ──▶ [PostgreSQL: audit_events]
          │
          └─▶ Redis Pub/Sub (wms:live) ──▶ FastAPI WS Fan-out
```

---

## Быстрый старт (Quickstart)

### 1. Поднять инфраструктуру и FastAPI-бэкенд
```bash
cd /Users/shadiyar/.gemini/antigravity/scratch/waretwin
docker compose up --build -d
```

Проверка здоровья (PostgreSQL + Redis + Kafka):
```bash
curl http://localhost:8000/api/v1/health
```

### 2. Запустить фронтенд (Vue 3 + Vite + Three.js)
```bash
cd frontend
npm install
npm run dev
```
Откройте в браузере: `http://localhost:5173`

---

## Основные API-эндпоинты

- `GET /api/v1/health` — статус PostgreSQL, Redis и Kafka
- `GET /api/v1/warehouse/snapshot` — полный снимок склада (доки, 72 адресные ячейки, паллеты, фуры, KPI, последние 25 записей `audit_events`)
- `POST /api/v1/pallets/{pallet_id}/move` — перемещение паллеты в свободную ячейку (`target_cell_id`, `expected_version`, при конфликте версий возвращает `409 Conflict`)
- `POST /api/v1/docks/{dock_id}/assign` — назначение фуры `en_route` в свободный док
- `POST /api/v1/docks/{dock_id}/release` — освобождение дока и отправка фуры (`departed`)
- `PATCH /api/v1/docks/{dock_id}/maintenance` — переключение техобслуживания дока
- `POST /api/v1/trucks` — приём новой фуры в рейс (`en_route`)
- `POST /api/v1/trucks/{truck_id}/advance` — перевод фуры по этапам (`en_route -> docked -> unloading -> departed`)
- `WS /ws/warehouse` — поток событий в реальном времени из Redis Pub/Sub
