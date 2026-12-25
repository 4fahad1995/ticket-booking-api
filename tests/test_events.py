from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def login():
    user = {"email": f"{uuid4().hex}@example.com", "password": "password123"}
    client.post("/signup", json=user)
    token = client.post("/login", json=user).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def create_event(headers):
    starts_at = datetime.now(timezone.utc) + timedelta(days=30)
    body = {
        "name": f"Show {uuid4().hex}",
        "starts_at": starts_at.isoformat(),
        "price_paise": 50000,
        "seat_count": 10,
    }
    response = client.post("/events", json=body, headers=headers)
    assert response.status_code == 201
    return response.json()["id"], body["name"]


def test_create_search_and_seats():
    event_id, name = create_event(login())
    found = client.get("/events", params={"search": name}).json()
    assert [event["id"] for event in found] == [event_id]
    seats = client.get(f"/events/{event_id}/seats").json()
    assert len(seats) == 10
    assert all(seat["available"] for seat in seats)


def test_only_organiser_can_edit():
    owner = login()
    event_id, _ = create_event(owner)
    url = f"/events/{event_id}"
    assert client.patch(url, json={"name": "Hacked"}, headers=login()).status_code == 403
    assert client.patch(url, json={"name": "Renamed"}, headers=owner).status_code == 200
