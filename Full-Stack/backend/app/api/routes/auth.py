from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import LoginRequest, UserResponse
from app.core.config import get_settings
from app.core.limits import consume_quota
from app.core.security import (
    COOKIE_NAME,
    DUMMY_HASH,
    PASSWORD_HASH,
    create_session,
    get_current_session,
    get_current_user,
    require_csrf,
    require_origin,
    token_hash,
)
from db.models import User, UserSession
from db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserResponse, dependencies=[Depends(require_origin)])
def login(
    body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> UserResponse:
    consume_quota(
        db,
        f"login/{request.client.host if request.client else 'unknown'}",
        get_settings().login_requests_per_minute,
    )
    db.commit()
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    valid = PASSWORD_HASH.verify(
        body.password.get_secret_value(), user.password_hash if user else DUMMY_HASH
    )
    if not user or not valid:
        raise HTTPException(401, "Email or password is incorrect")
    previous = request.cookies.get(COOKIE_NAME)
    if previous:
        old_session = db.get(UserSession, token_hash(previous))
        if old_session:
            db.delete(old_session)
    token, record = create_session(db, user.id)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/",
    )
    return UserResponse(id=user.id, email=user.email, csrf_token=record.csrf_token)


@router.get("/me", response_model=UserResponse)
def me(
    user: User = Depends(get_current_user), session: UserSession = Depends(get_current_session)
) -> UserResponse:
    return UserResponse(id=user.id, email=user.email, csrf_token=session.csrf_token)


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])
def logout(
    response: Response,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> None:
    db.delete(session)
    db.commit()
    response.delete_cookie(
        COOKIE_NAME, path="/", secure=get_settings().cookie_secure, httponly=True, samesite="lax"
    )
