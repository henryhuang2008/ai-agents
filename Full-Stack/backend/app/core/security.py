import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from db.models import User, UserSession, utcnow
from db.session import get_db

PASSWORD_HASH = PasswordHash.recommended()
DUMMY_HASH = PASSWORD_HASH.hash("not-a-real-account")
COOKIE_NAME = "incident_session"


def token_hash(token: str) -> str:
    return hmac.new(
        get_settings().app_secret_key.get_secret_value().encode(), token.encode(), hashlib.sha256
    ).hexdigest()


def create_session(db: Session, user_id: uuid.UUID) -> tuple[str, UserSession]:
    db.execute(delete(UserSession).where(UserSession.expires_at <= utcnow()))
    token = secrets.token_urlsafe(32)
    record = UserSession(
        token_hash=token_hash(token),
        user_id=user_id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=utcnow() + timedelta(hours=get_settings().session_hours),
    )
    db.add(record)
    return token, record


def get_current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    token = request.cookies.get(COOKIE_NAME)
    record = (
        db.scalar(
            select(UserSession).where(
                UserSession.token_hash == token_hash(token), UserSession.expires_at > utcnow()
            )
        )
        if token
        else None
    )
    if record is None:
        raise HTTPException(401, "Sign in to continue")
    return record


def get_current_user(
    session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)
) -> User:
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    return user


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != get_settings().frontend_origin:
        raise HTTPException(403, "Request origin is not allowed")


def require_csrf(
    request: Request,
    session: UserSession = Depends(get_current_session),
    _: None = Depends(require_origin),
) -> None:
    supplied = request.headers.get("x-csrf-token", "")
    if not secrets.compare_digest(supplied, session.csrf_token):
        raise HTTPException(403, "Refresh the page and try again")
