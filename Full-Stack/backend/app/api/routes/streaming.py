import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool

from app.agent.control import TERMINAL
from app.api.routes.investigations import owned_investigation
from app.api.schemas import EventResponse
from app.core.security import get_current_session, get_current_user
from db.models import Investigation, InvestigationEvent, User, UserSession, utcnow
from db.session import get_db

router = APIRouter(prefix="/investigations", tags=["streaming"])


def event_frame(event: EventResponse) -> str:
    return f"id: {event.sequence}\nevent: investigation\ndata: {event.model_dump_json()}\n\n"


@router.get("/{investigation_id}/stream")
def stream_events(
    investigation_id: uuid.UUID,
    request: Request,
    after: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    owned_investigation(db, investigation_id, user)
    try:
        cursor = int(request.headers.get("last-event-id", str(after)))
        if cursor < 0:
            raise ValueError()
    except ValueError:
        raise HTTPException(400, "Invalid event cursor") from None
    latest = (
        db.scalar(
            select(func.max(InvestigationEvent.sequence)).where(
                InvestigationEvent.investigation_id == investigation_id
            )
        )
        or 0
    )
    if cursor > latest:
        raise HTTPException(409, "Event cursor is ahead of saved history; reconnect from zero")
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    token, owner = session.token_hash, user.id
    # Do not hold a request transaction/connection for the lifetime of an SSE connection.
    db.rollback()

    def batch(position: int) -> tuple[list[EventResponse], str]:
        with factory() as connection:
            valid = connection.scalar(
                select(UserSession.token_hash).where(
                    UserSession.token_hash == token, UserSession.expires_at > utcnow()
                )
            )
            record = connection.get(Investigation, investigation_id)
            if not valid or not record or record.owner_id != owner:
                return [], "unauthorized"
            rows = connection.scalars(
                select(InvestigationEvent)
                .where(
                    InvestigationEvent.investigation_id == investigation_id,
                    InvestigationEvent.sequence > position,
                )
                .order_by(InvestigationEvent.sequence)
                .limit(100)
            )
            return [EventResponse.model_validate(row) for row in rows], record.status

    async def generate() -> AsyncIterator[str]:
        position, heartbeat = cursor, time.monotonic()
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            events, status = await run_in_threadpool(batch, position)
            for event in events:
                yield event_frame(event)
                position = event.sequence
            if status == "unauthorized":
                yield 'event: stream.closed\ndata: {"status":"unauthorized"}\n\n'
                return
            if len(events) < 100 and status in TERMINAL:
                yield "event: stream.closed\ndata: " + json.dumps({"status": status}) + "\n\n"
                return
            if time.monotonic() - heartbeat >= 10:
                yield ": heartbeat\n\n"
                heartbeat = time.monotonic()
            if len(events) < 100:
                await asyncio.sleep(0.4)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )
