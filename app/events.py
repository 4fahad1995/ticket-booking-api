from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from psycopg.rows import dict_row
from pydantic import AwareDatetime, BaseModel, Field

from app.auth import current_user
from app.db import get_connection

router = APIRouter()


class NewEvent(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    starts_at: AwareDatetime
    price_paise: int = Field(gt=0, le=10_000_000)
    seat_count: int = Field(gt=0, le=200)


class EventChange(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    starts_at: AwareDatetime | None = None
    price_paise: int | None = Field(default=None, gt=0, le=10_000_000)


def require_future(starts_at):
    if starts_at and starts_at <= datetime.now(timezone.utc):
        raise HTTPException(422, "starts_at must be in the future")


@router.post("/events", status_code=201)
def create_event(body: NewEvent, user_id: int = Depends(current_user)):
    require_future(body.starts_at)
    with get_connection() as conn:
        event_id = conn.execute(
            "INSERT INTO events (organiser_id, name, starts_at, price_paise) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (user_id, body.name, body.starts_at, body.price_paise),
        ).fetchone()[0]
        for number in range(1, body.seat_count + 1):
            conn.execute(
                "INSERT INTO seats (event_id, label) VALUES (%s, %s)",
                (event_id, f"S{number}"),
            )
    return {"id": event_id}


@router.get("/events")
def list_events(search: str = ""):
    with get_connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        return cursor.execute(
            "SELECT id, name, starts_at, price_paise FROM events "
            "WHERE strpos(lower(name), lower(%s)) > 0 OR %s = '' "
            "ORDER BY starts_at LIMIT 50",
            (search, search),
        ).fetchall()


@router.patch("/events/{event_id}")
def edit_event(event_id: int, body: EventChange, user_id: int = Depends(current_user)):
    require_future(body.starts_at)
    with get_connection() as conn:
        event = conn.execute(
            "SELECT organiser_id FROM events WHERE id = %s", (event_id,)
        ).fetchone()
        if not event:
            raise HTTPException(404, "Event not found")
        if event[0] != user_id:
            raise HTTPException(403, "Only the organiser can edit this event")
        conn.execute(
            "UPDATE events SET name = COALESCE(%s, name), "
            "starts_at = COALESCE(%s, starts_at), "
            "price_paise = COALESCE(%s, price_paise) WHERE id = %s",
            (body.name, body.starts_at, body.price_paise, event_id),
        )
    return {"id": event_id}


@router.get("/events/{event_id}/seats")
def list_seats(event_id: int):
    with get_connection() as conn:
        if not conn.execute("SELECT 1 FROM events WHERE id = %s", (event_id,)).fetchone():
            raise HTTPException(404, "Event not found")
        cursor = conn.cursor(row_factory=dict_row)
        return cursor.execute(
            "SELECT s.id, s.label, "
            "(b.id IS NULL OR b.status IN ('cancelled', 'expired') "
            "OR (b.status = 'pending' AND b.expires_at <= now())) AS available "
            "FROM seats s LEFT JOIN bookings b ON b.id = s.booking_id "
            "WHERE s.event_id = %s ORDER BY s.id",
            (event_id,),
        ).fetchall()
