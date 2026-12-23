# WareTwin 3D WMS — Дорожная карта (ROADMAP)

Все запланированные фазы (1–4) полностью реализованы, покрыты интеграционными тестами `pytest` и верифицированы в браузере.

---

## Фаза 1 — Фундамент и 3D Control Tower ✅ (Завершено)

- [x] Чистый MIT-каркас: FastAPI + PostgreSQL 16 + Redis 7 + Apache Kafka (KRaft) + Vue 3 + TypeScript + Three.js
- [x] `WarehouseEngine.ts` вне Vue-реактивности (`InstancedMesh`, тени 2048px, пауза при скрытой вкладке, `dispose()`, 2D-резерв при потере WebGL)
- [x] Alembic-миграции (`0001_stage1_schema`, `0002_enterprise_wms_screens`)
- [x] Transactional Outbox + выделенный Kafka-воркер (ручной `commit`, дедупликация `event_id`, DLQ `wms.events.dlq`)
- [x] `Idempotency-Key`, JSON-логи с `X-Request-ID`, Prometheus `/metrics`
- [x] Инкрементальные diff-патчи по WebSocket (без перезагрузки всего снапшота)
- [x] 6 экранов: `3D Двойник` (с режимами Зоны / ABC-теплокарта / Карантин и 3D-маршрутом отбора), `Приёмка (ASN)`, `Заказы и Отбор`, `Остатки и Матрица стеллажей + Stock Ledger`, `Аналитика и What-If`, `ТСД Кладовщика`

---

## Фаза 2 — Бизнес-ядро (Business Core) ✅ (Завершено)

- [x] Спецификация (`docs/SPEC.md`), дорожная карта (`docs/ROADMAP.md`) и репозиторий GitHub
- [x] **2.1. Auth, JWT, RBAC и Мультитенантность:**
  - [x] Таблицы `tenants` и `users`, миграция `0003_auth_rbac_tenants`
  - [x] `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, CRUD пользователей (`admin`)
  - [x] Изоляция данных по `tenant_id` для роли `client` (REST + WS)
  - [x] Запись `actor_username` в `outbox_events` и `audit_events`
  - [x] Экран входа `/login` с быстрыми демо-ролями и отображение пользователя/роли в сайдбаре
- [x] **2.2. Правила совместимости зон, FEFO и No-Code Конструктор склада:**
  - [x] `warehouse_zones`, температурные режимы (`dry`/`chilled`/`frozen`) и лимит веса на ярус (`max_weight_kg`), миграция `0004_zones_fefo_layout`
  - [x] Валидация температуры и веса при перемещении и размещении (`409 Conflict`)
  - [x] FEFO-автоподбор паллет по ближайшему сроку годности при создании заказов
  - [x] No-Code Конструктор `/layout` (редактирование зон + добавление/удаление стеллажных секций с живой пересборкой в 3D)
- [x] **2.3. 3PL-Биллинг, счета и печать этикеток ZPL-II / QR:**
  - [x] Таблица `billing_invoices`, миграция `0005_billing_invoices`
  - [x] Расчёт паллето-дней и складских операций по каждому поклажедателю, выставление счетов
  - [x] Генерация и печать этикеток Zebra ZPL-II + QR-кода для паллет
  - [x] Экран `/billing` и модальное окно печати этикетки

---

## Фаза 3 — AI и Оптимизация ✅ (Завершено)

- [x] Волновая комплектация и оптимизация маршрута отбора (**Nearest-Neighbor + 2-opt TSP** с учётом проходов) и визуализация волны в 3D
- [x] **AI Slotting:** автоматические рекомендации по перестановке горячих SKU (класс A / частые движения) ближе к докам с соблюдением температуры и лимита веса
- [x] **AI Ops Copilot:** операционный чат-ассистент поверх живых данных PostgreSQL с прямой 3D-подсветкой ячеек
- [x] Прогнозирование страхового запаса (**Safety Stock**) и создание ASN-дозакупки в один клик

---

## Фаза 4 — Оборудование, IoT и Enterprise-масштаб ✅ (Завершено)

- [x] Офлайн-очередь ТСД на `/mobile` (`localStorage` + идемпотентный replay с `Idempotency-Key`) и панель сканера (`BarcodeDetector` / эмуляция камеры)
- [x] **IoT-датчики температуры/влажности** (таблица `iot_sensors`, миграция `0006_iot_integrations_replay`) + 4-й 3D-режим **`Температура IoT`** с пульсирующей индикацией перегрева
- [x] **ANPR-камеры на воротах** (симулятор распознавания госномера → авто-открытие шлагбаума и назначение свободного дока)
- [x] Коннекторы к **1С-ERP / Kaspi FBS / Ozon / Wildberries / Telegram Alerts** (включение/выключение + запуск синхронизации с Outbox/WS)
- [x] **Time-Travel Replay:** перемотка смены в 3D по истории `audit_events` (`ReplayBar.vue`)
- [x] CI/CD (`docs/ci/github-actions-ci.yml`), конфиг Prometheus (`monitoring/prometheus.yml`) и дашборд Grafana (`monitoring/grafana-dashboard.json`)
