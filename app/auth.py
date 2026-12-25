import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.db import get_connection

router = APIRouter()
bearer = HTTPBearer()


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\x00]*$")
    password: str = Field(min_length=8, max_length=128)


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


@router.post("/signup", status_code=201)
def signup(body: Credentials):
    try:
        with get_connection() as conn:
            row = conn.execute(
                "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                (body.email.lower(), hash_password(body.password)),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Email already registered")
    return {"id": row[0]}


@router.post("/login")
def login(body: Credentials):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = %s",
            (body.email.lower(),),
        ).fetchone()
    if not row or not check_password(body.password, row[1]):
        raise HTTPException(401, "Wrong email or password")
    expires = datetime.now(timezone.utc) + timedelta(hours=1)
    token = jwt.encode(
        {"sub": str(row[0]), "exp": expires}, os.environ["SECRET_KEY"], algorithm="HS256"
    )
    return {"token": token}


def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        data = jwt.decode(creds.credentials, os.environ["SECRET_KEY"], algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid or expired token")
    return int(data["sub"])
