from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://waretwin:waretwin@localhost:5432/waretwin"
    redis_url: str = "redis://localhost:6379/0"
    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_topic: str = "wms.events"
    kafka_dlq_topic: str = "wms.events.dlq"
    redis_channel: str = "wms:live"
    worker_heartbeat_key: str = "waretwin:worker:heartbeat"
    outbox_poll_interval_sec: float = 0.25
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    jwt_secret: str = "waretwin-dev-secret-change-in-prod"
    jwt_expire_hours: int = 24

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
