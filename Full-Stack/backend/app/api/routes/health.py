from fastapi import APIRouter, HTTPException
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from db.session import engine

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        with Redis.from_url(
            get_settings().redis_url.get_secret_value(), socket_connect_timeout=2, socket_timeout=2
        ) as client:
            client.ping()
    except Exception:
        raise HTTPException(503, "Database or queue is unavailable") from None
    return {"status": "ready", "database": "ok", "queue": "ok"}
