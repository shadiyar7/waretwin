# WareTwin 3D WMS — Дорожная карта (ROADMAP)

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

## Фаза 2 — Бизнес-ядро (Business Core) 🚧 (Текущий спринт)

- [x] Спецификация (`docs/SPEC.md`), дорожная карта (`docs/ROADMAP.md`) и репозиторий GitHub
- [ ] **2.1. Auth, JWT, RBAC и Мультитенантность:**
  - [ ] Таблицы `tenants` и `users`, миграция `0003_auth_rbac_tenants`
  - [ ] `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, CRUD пользователей (`admin`)
  - [ ] Изоляция данных по `tenant_id` для роли `client` (REST + WS)
  - [ ] Запись `actor_username` в `outbox_events` и `audit_events`
  - [ ] Экран входа `/login` с быстрыми демо-ролями и отображение пользователя/роли в сайдбаре
- [ ] **2.2. Правила совместимости зон, FEFO и No-Code Конструктор склада:**
  - [ ] `warehouse_zones`, температурные режимы (`dry`/`chilled`/`frozen`) и лимит веса на ярус (`max_weight_kg`), миграция `0004_zones_fefo_layout`
  - [ ] Валидация температуры и веса при перемещении и размещении (`409 Conflict`)
  - [ ] FEFO-автоподбор паллет по ближайшему сроку годности при создании заказов
  - [ ] No-Code Конструктор `/layout` (редактирование зон + добавление/удаление стеллажных секций с живой пересборкой в 3D)
- [ ] **2.3. 3PL-Биллинг, счета и печать этикеток ZPL-II / QR:**
  - [ ] Таблица `billing_invoices`, миграция `0005_billing_invoices`
  - [ ] Расчёт паллето-дней и складских операций по каждому поклажедателю, выставление счетов
  - [ ] Генерация и печать этикеток Zebra ZPL-II + QR-кода для паллет
  - [ ] Экран `/billing` и модальное окно печати этикетки

---

## Фаза 3 — AI и Оптимизация ⏭️ (Следующий этап)

- [ ] Волновая комплектация и оптимизация маршрута отбора на **Google OR-Tools** (общий маршрут на 20–50 заказов в 3D)
- [ ] **AI Slotting:** автоматические рекомендации по перестановке горячих SKU ближе к докам на основе `stock_movements`
- [ ] **AI Ops Copilot:** чат-ассистент поверх PostgreSQL + WebSocket с прямой подсветкой ячеек в 3D
- [ ] Прогнозирование страхового запаса (Safety Stock) и авто-черновики закупок

---

## Фаза 4 — Оборудование, IoT и Enterprise-масштаб 🔮 (Перспектива)

- [ ] Полноценный **PWA-сканер** на `/mobile` (`BarcodeDetector` / камера телефона + офлайн-очередь в `IndexedDB`)
- [ ] **IoT-датчики температуры/влажности** (MQTT → Kafka) + температурная теплокарта в 3D + алерты в Telegram
- [ ] **ANPR-камеры на воротах** (распознавание госномера фуры → авто-открытие ворот и назначение дока)
- [ ] Коннекторы через Kafka к **1С / МойСклад / Kaspi / Ozon / WB**
- [ ] **Time-Travel Replay:** перемотка смены в 3D по истории `audit_events` + `stock_movements`
- [ ] Grafana-дашборды поверх `/metrics`, OpenTelemetry-трейсинг и CI/CD (GitHub Actions)
