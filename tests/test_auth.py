from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_signup_and_login():
    user = {"email": f"{uuid4().hex}@example.com", "password": "password123"}
    assert client.post("/signup", json=user).status_code == 201
    assert client.post("/signup", json=user).status_code == 409
    assert "token" in client.post("/login", json=user).json()
    wrong = {**user, "password": "wrongpass123"}
    assert client.post("/login", json=wrong).status_code == 401
