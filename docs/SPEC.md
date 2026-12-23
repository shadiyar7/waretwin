# WareTwin 3D WMS — Техническая спецификация (SPEC)

**Версия:** 2.0 (Business Core)  
**Лицензия:** MIT  
**Репозиторий:** `https://github.com/shadi-atasu/waretwin`

---

## 1. Назначение и архитектура

**WareTwin 3D WMS** — система управления складом (WMS) с интерактивным 3D-цифровым двойником в реальном времени, рассчитанная на **3PL-операторов, фулфилмент-центры, фарма- и холодовые склады**.

### Поток данных и событий (Event-Driven Architecture)

```text
[Vue 3 + TypeScript + Pinia + Three.js]
    │  REST + JWT Bearer + Idempotency-Key        ▲ WebSocket (/ws/warehouse?token=JWT)
    ▼                                             │
[FastAPI API] ──(SELECT FOR UPDATE + Outbox)──▶ [PostgreSQL 16 + Alembic]
                                                  │
                                          [Dedicated Worker]
                                            │            ▲
                                            ▼            │
                                  [Apache Kafka KRaft]  [Outbox Relay]
                                    (wms.events / DLQ)
                                            │
                                            ▼
                                   [Audit Log (Postgres)]
                                            │
                                            ▼
                                 [Redis Pub/Sub (wms:live)]
```

### Ключевые инженерные гарантии
* **Отсутствие Dual-Write:** каждое изменение доменной сущности и запись в `outbox_events` выполняются в одной транзакции PostgreSQL.
* **Конкурентность:** блокировка строк (`SELECT ... FOR UPDATE`), оптимистичные блокировки (`expected_version → 409 Conflict`) и заголовок `Idempotency-Key` для защиты от дублей.
* **Надёжность Kafka:** выделенный контейнер-воркер (`python -m app.worker`), `enable_auto_commit=False`, дедупликация по `event_id` (`ON CONFLICT DO NOTHING`) и Dead Letter Queue (`wms.events.dlq`).
* **Наблюдаемость:** структурированные JSON-логи с `X-Request-ID`, Prometheus-метрики на `GET /metrics`, проверка здоровья всех узлов на `GET /api/v1/health`.

---

## 2. Бизнес-ядро (Business Core — Фаза 2)

### 2.1. Мультитенантность (3PL Поклажедатели), JWT и RBAC

Каждый товарный объект (`Pallet`, `AsnNotice`, `OutboundOrder`, `StockMovement`, `BillingInvoice`) привязывается к поклажедателю (`Tenant`).

| Роль | Доступ |
| :--- | :--- |
| `admin` | Полный доступ: операции, симуляции, конструктор склада, биллинг, управление пользователями. |
| `manager` | Управление операциями, конструктором склада, биллингом и счетами, симуляциями. |
| `dispatcher` | Управление доками, фурами, ASN, заказами, просмотр аналитики и биллинга. |
| `operator` | Выполнение складских операций: перемещение/карантин паллет, Putaway, сборка заказов (в т.ч. через ТСД). |
| `client` | **Read-only личный кабинет поклажедателя:** видит только паллеты, ASN, заказы, движения и счета **своего `tenant_id`**. Любая мутация возвращает `403 Forbidden`. |

Аудит: каждое действие фиксирует `actor_username` в `outbox_events` → Kafka → `audit_events` → WebSocket.

### 2.2. Правила совместимости зон, ограничения по весу и FEFO

1. **Температурные режимы зон (`WarehouseZone.temp_regime`):**
   * `dry` — сухая зона (электроника, упаковка).
   * `chilled` — охлаждённая зона (`+4°C`, молочная/скоропорт).
   * `frozen` — заморозка (`-18°C`, термолабильная фарма).
   * Перемещение или размещение паллеты в зону с несовместимым режимом блокируется с `409 Conflict`.
2. **Ограничения по весу (`StorageCell.max_weight_kg`):**
   * Ярус 1: `1000 кг`, Ярус 2: `750 кг`, Ярус 3: `500 кг`.
   * Превышение допустимой нагрузки на ячейку блокируется с `409 Conflict`.
3. **FEFO (First Expired, First Out):**
   * При создании заказа (`POST /api/v1/orders`) система автоматически подбирает незамороженную паллету нужного SKU с **минимальным `expiry_date`** (`ASC NULLS LAST`).

### 2.3. No-Code Конструктор склада (`/layout`)

* Редактирование названий, температурных режимов и лимитов веса зон (`PATCH /api/v1/layout/zones/{id}`).
* Динамическое добавление новых стеллажных секций (+3 яруса/ячейки) с координатами `(x, z)` (`POST /api/v1/layout/racks`).
* Удаление пустых ячеек (`DELETE /api/v1/layout/cells/{id}`, занятые защищены `409 Conflict`).
* 3D-движок (`WarehouseEngine.ts`) автоматически пересобирает стеллажи `InstancedMesh` при изменении количества ячеек через WebSocket-патч.

### 2.4. 3PL-Биллинг и этикетки ZPL-II / QR (`/billing`)

* Тарифы поклажедателя (`Tenant`): `storage_rate_per_pallet_day` (₸/паллето-день) и `handling_fee_per_op` (₸/операция).
* Расчёт начислений (`GET /api/v1/billing/summary?period_days=N`) на основе реальных `pallets` и `stock_movements`.
* Выставление и хранение счетов (`BillingInvoice`, `INV-2026-XXXX`) с отправкой события `billing.invoice_issued` в Kafka.
* Генерация термопринтерных этикеток Zebra **ZPL-II + QR/штрихкод** (`GET /api/v1/pallets/{id}/label`) и печать из браузера (`window.print()`).

---

## 3. Безопасность и стандарты API

* Пароли хешируются через `hashlib.scrypt` с криптографической солью (`secrets.token_hex`) и проверкой `hmac.compare_digest`.
* JWT-токены (`HS256`, `PyJWT`), срок жизни настраивается через `JWT_EXPIRE_HOURS`.
* WebSocket `/ws/warehouse?token=<jwt>` закрывается с кодом `4401` при отсутствии или недействительности токена.
* Все миграции схемы выполняются строго через `Alembic` (`alembic upgrade head`).
