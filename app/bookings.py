import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException
from psycopg.rows import dict_row

from app.auth import current_user
from app.db import get_connection

router = APIRouter()


@router.post("/bookings/{booking_id}/pay")
def pay(
    booking_id: int,
    idempotency_key: str = Header(min_length=8, max_length=100),
    user_id: int = Depends(current_user),
):
    try:
        with get_connection() as conn:
            booking = conn.execute(
                "SELECT event_id FROM bookings WHERE id = %s AND user_id = %s",
                (booking_id, user_id),
            ).fetchone()
            if booking:
                conn.execute(
                    "SELECT pg_advisory_xact_lock(%s, %s)", (user_id, booking[0])
                )
            # lock the seats first, so a new hold cannot take them mid payment
            conn.execute(
                "SELECT id FROM seats WHERE booking_id = %s ORDER BY id FOR UPDATE",
                (booking_id,),
            )
            row = conn.execute(
                "SELECT b.status, b.payment_key, b.expires_at > clock_timestamp(), "
                "e.starts_at > clock_timestamp() "
                "FROM bookings b JOIN events e ON e.id = b.event_id "
                "WHERE b.id = %s AND b.user_id = %s FOR UPDATE OF b",
                (booking_id, user_id),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Booking not found")
            status, key, hold_active, upcoming = row
            if status == "paid" and key == idempotency_key:
                return {"booking_id": booking_id, "status": "paid"}
            if status != "pending" or not hold_active or not upcoming:
                raise HTTPException(409, "Booking cannot be paid")
            conn.execute(
                "UPDATE bookings SET status = 'paid', payment_key = %s WHERE id = %s",
                (idempotency_key, booking_id),
            )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Payment key already used")
    return {"booking_id": booking_id, "status": "paid"}


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: int, user_id: int = Depends(current_user)):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT b.status, b.amount_paise, "
            "e.starts_at > clock_timestamp(), "
            "e.starts_at >= clock_timestamp() + interval '12 hours' "
            "FROM bookings b JOIN events e ON e.id = b.event_id "
            "WHERE b.id = %s AND b.user_id = %s FOR UPDATE OF b",
            (booking_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Booking not found")
        status, amount, upcoming, refundable = row
        if status not in ("pending", "paid") or not upcoming:
            raise HTTPException(409, "Booking cannot be cancelled")
        refund = amount if status == "paid" and refundable else 0
        conn.execute(
            "UPDATE bookings SET status = 'cancelled', "
            "refunded_at = CASE WHEN %s > 0 THEN now() END WHERE id = %s",
            (refund, booking_id),
        )
    return {"booking_id": booking_id, "refund_paise": refund}


@router.get("/bookings")
def my_bookings(user_id: int = Depends(current_user)):
    with get_connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        return cursor.execute(
            "SELECT id, event_id, amount_paise, expires_at, refunded_at, "
            "CASE WHEN status = 'pending' AND expires_at <= now() "
            "THEN 'expired' ELSE status END AS status "
            "FROM bookings WHERE user_id = %s ORDER BY id DESC",
            (user_id,),
        ).fetchall()


@router.get("/events/{event_id}/sales")
def sales(event_id: int, user_id: int = Depends(current_user)):
    with get_connection() as conn:
        event = conn.execute(
            "SELECT organiser_id FROM events WHERE id = %s", (event_id,)
        ).fetchone()
        if not event:
            raise HTTPException(404, "Event not found")
        if event[0] != user_id:
            raise HTTPException(403, "Only the organiser can see sales")
        paid, revenue = conn.execute(
            "SELECT count(*) FILTER (WHERE status = 'paid'), "
            "COALESCE(sum(amount_paise) FILTER "
            "(WHERE payment_key IS NOT NULL AND refunded_at IS NULL), 0) "
            "FROM bookings WHERE event_id = %s",
            (event_id,),
        ).fetchone()
    return {"paid_bookings": paid, "revenue_paise": revenue}
