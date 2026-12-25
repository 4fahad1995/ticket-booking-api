from fastapi import FastAPI

from app.auth import router as auth_router
from app.bookings import router as bookings_router
from app.db import get_connection
from app.events import router as events_router
from app.holds import router as holds_router

app = FastAPI(title="Ticket Booking API")
app.include_router(auth_router)
app.include_router(events_router)
app.include_router(bookings_router)
app.include_router(holds_router)


@app.get("/health")
def health():
    with get_connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}
