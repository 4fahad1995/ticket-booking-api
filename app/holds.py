from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import current_user
from app.db import get_connection

router = APIRouter()


class NewHold(BaseModel):
    event_id: int
    seat_ids: list[int] = Field(min_length=1, max_length=6)


def seats_taken(conn, seat_ids):
    taken = conn.execute(
        "SELECT 1 FROM seats s JOIN bookings b ON b.id = s.booking_id "
        "WHERE s.id = ANY(%s) AND (b.status = 'paid' "
        "OR (b.status = 'pending' AND b.expires_at > clock_timestamp()))",
        (seat_ids,),
    ).fetchone()
    return taken is not None


@router.post("/holds", status_code=201)
def create_hold(body: NewHold, user_id: int = Depends(current_user)):
    seat_ids = sorted(set(body.seat_ids))
    with get_connection() as conn:
        event = conn.execute(
            "SELECT price_paise FROM events WHERE id = %s AND starts_at > clock_timestamp()",
            (body.event_id,),
        ).fetchone()
        if not event:
            raise HTTPException(404, "Event not found or already started")

        # one hold at a time per user and event, so the seat limit holds
        conn.execute("SELECT pg_advisory_xact_lock(%s, %s)", (user_id, body.event_id))

        locked = conn.execute(
            "SELECT id FROM seats WHERE event_id = %s AND id = ANY(%s) "
            "ORDER BY id FOR UPDATE",
            (body.event_id, seat_ids),
        ).fetchall()
        if len(locked) != len(seat_ids):
            raise HTTPException(404, "Seat not found for this event")

        if seats_taken(conn, seat_ids):
            raise HTTPException(409, "Seat already taken")

        owned = conn.execute(
            "SELECT count(*) FROM seats s JOIN bookings b ON b.id = s.booking_id "
            "WHERE b.user_id = %s AND b.event_id = %s AND (b.status = 'paid' "
            "OR (b.status = 'pending' AND b.expires_at > clock_timestamp()))",
            (user_id, body.event_id),
        ).fetchone()[0]
        if owned + len(seat_ids) > 6:
            raise HTTPException(409, "Limit is 6 seats per event")

        amount = event[0] * len(seat_ids)
        booking_id = conn.execute(
            "INSERT INTO bookings (user_id, event_id, status, amount_paise, expires_at) "
            "VALUES (%s, %s, 'pending', %s, clock_timestamp() + interval '5 minutes') RETURNING id",
            (user_id, body.event_id, amount),
        ).fetchone()[0]
        conn.execute(
            "UPDATE seats SET booking_id = %s WHERE id = ANY(%s)", (booking_id, seat_ids)
        )
    return {"booking_id": booking_id, "amount_paise": amount}
