# WareTwin 3D — Enterprise WMS Digital Twin

[![WareTwin CI](https://github.com/shadiyar7/waretwin/actions/workflows/ci.yml/badge.svg)](https://github.com/shadiyar7/waretwin/actions/workflows/ci.yml)

Чистая MIT-реализация 3D-склада (Digital Twin + реальный WMS-учёт) на **FastAPI + PostgreSQL 16 + Redis 7 + Apache Kafka (KRaft) + Vue 3 + TypeScript + Three.js**.

---

## Ключевые архитектурные решения

- **ACID + Concurrency:** `SELECT ... FOR UPDATE` и Optimistic Locking (`version`) против гонок операторов.
- **Transactional Outbox + Kafka Worker:** мутации пишутся в `outbox_events` в той же транзакции PostgreSQL; выделенный `worker` читает `FOR UPDATE SKIP LOCKED`, публикует в Kafka (`wms.events`), делает ручной `commit` offset с дедупликацией `event_id` и DLQ (`wms.events.dlq`).
- **Idempotency & Observability:** заголовок `Idempotency-Key`, структурированные JSON-логи с `X-Request-ID`, Prometheus `/metrics`, Grafana dashboard (`monitoring/grafana-dashboard.json`), GitHub Actions CI (`.github/workflows/ci.yml`).
- **Безопасный Vue 3 + Three.js:** движок `WarehouseEngine.ts` изолирован от Vue Reactivity, использует `InstancedMesh`, тени 2048px, паузу при скрытой вкладке, строгий `dispose()`, режим **«Срез крыши»** и автоматический **2D-фоллбэк** при потере WebGL.

---

## Все 10 экранов системы

| Маршрут | Экран | Назначение |
| --- | --- | --- |
| `/login` | Вход (JWT + RBAC) | Авторизация с быстрым выбором демо-ролей |
| `/` | 3D Двойник (Control Tower) | Интерактивный 3D-склад, режимы **Зоны / ABC-теплокарта / Карантин / Температура IoT**, **Реплей смены (Time-Travel)**, 4 AGV, инспектор доков и паллет |
| `/inbound` | Приёмка (ASN) | Ожидаемые поставки, прибытие на рампу, авто-размещение (Putaway) с проверкой температуры и веса |
| `/orders` | Заказы и Отбор | Отгрузки с FEFO-автоподбором, 3D-маршрут до ячейки, переход к волне отбора |
| `/inventory` | Остатки и Стеллажи | 2D-матрица стеллажей, таблица паллет, карантин, печать этикеток ZPL-II/QR и журнал движений (Stock Ledger) |
| `/analytics` | Аналитика и What-If | Утилизация зон, ABC-анализ и сценарный симулятор (`peak_wave`, `dock_fault`, `agv_dispatch`) |
| `/ai` | AI-Оптимизация | Wave Picking Optimizer (**TSP + 2-opt** с 3D-маршрутом), **AI Slotting**, **Safety Stock** и **AI Ops Copilot** с подсветкой ячеек в 3D |
| `/integrations` | IoT и Интеграции | Датчики температуры зон (тест перегрева / Alert), симулятор **ANPR-камеры КПП** и коннекторы **1С / Kaspi / Ozon / WB / Telegram** |
| `/layout` | Конструктор | No-Code редактор температурных зон и динамическое добавление/удаление стеллажных секций |
| `/billing` | Биллинг 3PL | Расчёт паллето-дней и операций по поклажедателям, выставление счетов и печать ZPL-II этикеток |
| `/mobile` | ТСД Кладовщика | Мобильный терминал со сканером (`BarcodeDetector` / эмуляция камеры), **офлайн-очередью** в `localStorage` и идемпотентной синхронизацией |

---

## Демо-аккаунты

| Логин | Пароль | Роль | Доступ |
| --- | --- | --- | --- |
| `admin` | `admin123` | `admin` | Полный доступ |
| `dispatcher` | `disp123` | `dispatcher` | Доки, фуры, ASN, заказы, IoT/ANPR, симуляции |
| `operator` | `oper123` | `operator` | ТСД, отбор, размещение, перемещения, инвентаризация |
| `client` | `client123` | `client` | Read-only кабинет поклажедателя `KASPI` (изоляция по `tenant_id`) |

---

## Быстрый старт (Quickstart)

```bash
git clone https://github.com/shadiyar7/waretwin.git
cd waretwin
docker compose up --build -d
curl http://localhost:8000/api/v1/health
```

Запуск интеграционных тестов (внутри Docker-контейнера):
```bash
docker compose exec -T backend pytest -v
```

Запуск фронтенда:
```bash
cd frontend
npm install
npm run dev
```

Открыть в браузере: `http://localhost:5173` (Redis на хосте проброшен на порт `16379`).

---

## CI/CD и Мониторинг

- `.github/workflows/ci.yml` — автоматическая проверка TypeScript/Vite сборки фронтенда и синтаксиса/импортов Python-бэкенда.
- `monitoring/prometheus.yml` — scrape-конфиг для `backend:8000/metrics`.
- `monitoring/grafana-dashboard.json` — готовый дашборд: HTTP RPS, p95 latency, активные WS-соединения, Outbox publish rate, Kafka consumed vs DLQ.
