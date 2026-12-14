"""Shared, atomic quotas; PostgreSQL is authoritative across API processes."""

import hashlib
import hmac
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from db.models import RequestQuota, utcnow


def consume_quota(db: Session, actor: str, maximum: int) -> None:
    now = utcnow()
    minute = int(now.timestamp()) // 60
    key = hmac.new(
        get_settings().app_secret_key.get_secret_value().encode(),
        f"{actor}/{minute}".encode(),
        hashlib.sha256,
    ).hexdigest()
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = insert(RequestQuota).values(key=key, count=1, expires_at=now + timedelta(minutes=2))
    used = db.scalar(
        statement.on_conflict_do_update(
            index_elements=[RequestQuota.key], set_={"count": RequestQuota.count + 1}
        ).returning(RequestQuota.count)
    )
    db.execute(delete(RequestQuota).where(RequestQuota.expires_at < now))
    if used is not None and used > maximum:
        raise HTTPException(
            429,
            "Too many requests. Try again shortly.",
            headers={"Retry-After": str(60 - int(now.timestamp()) % 60)},
        )
