from concurrent.futures import ThreadPoolExecutor

from test_events import client, create_event, login


def new_event():
    event_id, _ = create_event(login())
    seats = client.get(f"/events/{event_id}/seats").json()
    return event_id, [seat["id"] for seat in seats]


def hold(headers, event_id, seat_ids):
    body = {"event_id": event_id, "seat_ids": seat_ids}
    return client.post("/holds", json=body, headers=headers).status_code


def at_once(first, second):
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(hold, *first), pool.submit(hold, *second)]
        return sorted(job.result() for job in jobs)


def test_two_users_same_seat():
    for _ in range(5):
        event_id, seats = new_event()
        a, b = login(), login()
        assert at_once((a, event_id, seats[:1]), (b, event_id, seats[:1])) == [201, 409]


def test_parallel_requests_cannot_pass_limit():
    for _ in range(5):
        event_id, seats = new_event()
        user = login()
        result = at_once((user, event_id, seats[:4]), (user, event_id, seats[4:8]))
        assert result == [201, 409]


def test_seat_limit():
    event_id, seats = new_event()
    user = login()
    assert hold(user, event_id, seats[:6]) == 201
    assert hold(user, event_id, seats[6:7]) == 409
