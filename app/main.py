from fastapi import FastAPI

from app.db import get_connection

app = FastAPI(title="Ticket Booking API")


@app.get("/health")
def health():
    with get_connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}
