"""Database-backed sign-in; passwords and session tokens are never stored in plaintext."""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)
PUBLIC_FIELDS = "id, email, full_name, role::text AS role, status::text AS status, verified_by, verified_at, created_at"


@dataclass
class CurrentUser:
    id: UUID
    role: str


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{digest.hex()}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    salt, digest = encoded.split(":")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return hmac.compare_digest(actual.hex(), digest)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> CurrentUser:
    if credentials is None:
        raise HTTPException(401, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    row = db.execute(text("""
        SELECT u.id, u.role::text AS role, u.status::text AS status
        FROM auth_sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = :token AND s.expires_at > CURRENT_TIMESTAMP
    """), {"token": token_hash(credentials.credentials)}).mappings().first()
    if row is None:
        raise HTTPException(401, "Session expired or invalid")
    if row["status"] != "ACTIVE":
        raise HTTPException(403, "Account is not active")
    return CurrentUser(row["id"], row["role"])


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)
    keep_signed_in: bool = False


class Registration(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=1024)
    role: Literal["student", "validator"] = "student"


def public_session(row, token: str) -> dict:
    return {"id": str(row["id"]), "fullName": row["full_name"],
            "email": row["email"], "role": row["role"], "token": token}


def issue_session(db: Session, row, persistent: bool = False) -> dict:
    token = secrets.token_urlsafe(32)
    db.execute(text("DELETE FROM auth_sessions WHERE expires_at <= CURRENT_TIMESTAMP"))
    db.execute(text("""
        INSERT INTO auth_sessions (token_hash, user_id, expires_at)
        VALUES (:token, :id, :expiry)
    """), {"token": token_hash(token), "id": row["id"],
           "expiry": datetime.now(UTC) + timedelta(days=30 if persistent else 1)})
    db.commit()
    return public_session(row, token)


@router.post("/login")
def login(body: Login, db: Session = Depends(get_db)):
    row = db.execute(text(f"SELECT {PUBLIC_FIELDS}, password_hash FROM users WHERE lower(email) = :email"),
                     {"email": body.email.strip().lower()}).mappings().first()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    if row["status"] == "PENDING":
        raise HTTPException(403, "Your validator account is awaiting administrator approval")
    if row["status"] != "ACTIVE":
        raise HTTPException(403, "Your account has been blocked")
    return issue_session(db, row, body.keep_signed_in)


@router.post("/register", status_code=201)
def register(body: Registration, db: Session = Depends(get_db)):
    email, name = body.email.strip().lower(), body.full_name.strip()
    if not name or email.count("@") != 1 or "." not in email.split("@")[-1] or any(c.isspace() for c in email):
        raise HTTPException(422, "Invalid name or email address")
    state = "PENDING" if body.role == "validator" else "ACTIVE"
    try:
        row = db.execute(text(f"""
            INSERT INTO users (email, full_name, password_hash, role, status)
            VALUES (:email, :name, :password, CAST(:role AS user_role), CAST(:status AS account_status))
            RETURNING {PUBLIC_FIELDS}
        """), {"email": email, "name": name, "password": hash_password(body.password),
               "role": body.role, "status": state}).mappings().one()
        if state == "PENDING":
            db.commit()
            return {"status": "pending"}
        return {"status": "success", "session": issue_session(db, row)}
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email address is already registered")


@router.post("/logout", status_code=204)
def logout(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if credentials:
        db.execute(text("DELETE FROM auth_sessions WHERE token_hash = :token"),
                   {"token": token_hash(credentials.credentials)})
        db.commit()
