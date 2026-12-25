from fastapi import FastAPI

from app.auth import router as auth_router
from app.db import get_connection

app = FastAPI(title="Ticket Booking API")
app.include_router(auth_router)


@app.get("/health")
def health():
    with get_connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "database": "connected"}
