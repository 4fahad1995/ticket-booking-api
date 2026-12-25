from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from app.db import get_connection
from test_events import client, create_event, login
from test_holds import hold, new_event


def booked():
    event_id, seats = new_event()
    user = login()
    assert hold(user, event_id, seats[:2]) == 201
    booking_id = client.get("/bookings", headers=user).json()[0]["id"]
    return user, event_id, booking_id


def pay(user, booking_id, key):
    headers = {**user, "Idempotency-Key": key}
    return client.post(f"/bookings/{booking_id}/pay", headers=headers).status_code


def cancel(user, booking_id):
    return client.post(f"/bookings/{booking_id}/cancel", headers=user)


def test_repeat_payment():
    user, _, booking_id = booked()
    key = uuid4().hex
    assert pay(user, booking_id, key) == 200
    assert pay(user, booking_id, key) == 200
    assert pay(user, booking_id, uuid4().hex) == 409


def test_expired_hold_cannot_be_paid():
    user, _, booking_id = booked()
    with get_connection() as conn:
        conn.execute(
            "UPDATE bookings SET expires_at = now() - interval '1 minute' WHERE id = %s",
            (booking_id,),
        )
    assert pay(user, booking_id, uuid4().hex) == 409


def test_others_are_blocked():
    user, event_id, booking_id = booked()
    other = login()
    assert client.get("/bookings", headers=other).json() == []
    assert pay(other, booking_id, uuid4().hex) == 404
    assert cancel(other, booking_id).status_code == 404
    sales = client.get(f"/events/{event_id}/sales", headers=other)
    assert sales.status_code == 403


def test_only_one_refund():
    user, _, booking_id = booked()
    assert pay(user, booking_id, uuid4().hex) == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(cancel, user, booking_id) for _ in range(2)]
        codes = sorted(job.result().status_code for job in jobs)
    assert codes == [200, 409]
