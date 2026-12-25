import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.db import get_connection
from test_bookings import booked, cancel, pay
from test_events import client, create_event, login
from test_holds import hold, new_event


def test_started_event_cannot_be_edited():
    owner = login()
    event_id, _ = create_event(owner)
    with get_connection() as conn:
        conn.execute(
            "UPDATE events SET starts_at = now() - interval '1 hour' WHERE id = %s",
            (event_id,),
        )
    later = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    response = client.patch(f"/events/{event_id}", json={"starts_at": later}, headers=owner)
    assert response.status_code == 409


def test_refund_is_visible_later():
    user, _, booking_id = booked()
    assert pay(user, booking_id, uuid4().hex) == 200
    assert cancel(user, booking_id).status_code == 200
    assert client.get("/bookings", headers=user).json()[0].get("refunded_at")


def test_extreme_timestamp_is_rejected():
    name = f"Far {uuid4().hex}"
    body = {"name": name, "starts_at": "9999-12-31T23:59:59-01:00",
            "price_paise": 100, "seat_count": 1}
    status = client.post("/events", json=body, headers=login()).status_code
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM seats WHERE event_id IN (SELECT id FROM events WHERE name = %s)",
            (name,),
        )
        conn.execute("DELETE FROM events WHERE name = %s", (name,))
    assert status == 422


def test_nul_character_is_rejected():
    assert client.get("/events", params={"search": "A\x00B"}).status_code == 422


def test_hold_gets_full_time_after_waiting():
    event_id, seats = new_event()
    user = login()
    with ThreadPoolExecutor() as pool:
        with get_connection() as blocker:
            blocker.execute("SELECT 1 FROM seats WHERE id = %s FOR UPDATE", (seats[0],))
            job = pool.submit(hold, user, event_id, seats[:1])
            time.sleep(2)
        assert job.result() == 201
    with get_connection() as conn:
        left = conn.execute(
            "SELECT extract(epoch FROM b.expires_at - clock_timestamp()) "
            "FROM seats s JOIN bookings b ON b.id = s.booking_id WHERE s.id = %s",
            (seats[0],),
        ).fetchone()[0]
    assert left > 299


def test_payment_and_new_hold_cannot_pass_limit():
    event_id, seats = new_event()
    user = login()
    assert hold(user, event_id, seats[:4]) == 201
    booking_id = client.get("/bookings", headers=user).json()[0]["id"]
    _, _, other_id = booked()
    key = uuid4().hex

    with ThreadPoolExecutor() as pool:
        with get_connection() as blocker:
            # using the same key first makes the payment pause before it commits
            blocker.execute(
                "UPDATE bookings SET payment_key = %s WHERE id = %s", (key, other_id)
            )
            with get_connection() as conn:
                conn.execute(
                    "UPDATE bookings SET expires_at = now() + interval '2 seconds' "
                    "WHERE id = %s",
                    (booking_id,),
                )
            paying = pool.submit(pay, user, booking_id, key)
            time.sleep(3)
            holding = pool.submit(hold, user, event_id, seats[4:10])
            time.sleep(1)
            blocker.rollback()
        assert (paying.result(), holding.result()) == (200, 409)
