"""Administrator-only account management and read-only application database viewer."""
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_db
from .auth import CurrentUser, PUBLIC_FIELDS, require_admin

router = APIRouter(prefix="/admin", tags=["Administration"], dependencies=[Depends(require_admin)])

TABLES = (
    "users", "student_validators", "documents", "document_sections",
    "global_summaries", "section_summaries", "decks", "flashcards", "citations",
    "document_processing_summaries", "review_sessions", "review_logs",
    "review_skips", "fsrs_states", "auth_sessions",
)
# Never return credential material, including password hashes and token hashes.
SAFE_COLUMNS = {
    "users": PUBLIC_FIELDS,
    "auth_sessions": "user_id, expires_at",
}


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text(f"SELECT {PUBLIC_FIELDS} FROM users ORDER BY created_at DESC")).mappings()]


@router.patch("/users/{user_id}/{action}")
def change_status(user_id: UUID, action: Literal["approve", "block", "unblock"],
                  admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.execute(text("""
        SELECT role::text AS role, status::text AS status, verified_at
        FROM users WHERE id = :id FOR UPDATE
    """), {"id": user_id}).mappings().first()
    if user is None:
        raise HTTPException(404, "Account not found")
    if user["role"] == "admin":
        raise HTTPException(403, "The administrator account cannot be modified here")
    if action == "approve":
        if user["role"] != "validator" or user["status"] != "PENDING":
            raise HTTPException(409, "Only pending validator accounts can be approved")
        db.execute(text("""
            UPDATE users SET status = 'ACTIVE', verified_by = :admin, verified_at = CURRENT_TIMESTAMP
            WHERE id = :id
        """), {"id": user_id, "admin": admin.id})
    elif action == "block":
        if user["status"] == "SUSPENDED":
            raise HTTPException(409, "Account is already blocked")
        db.execute(text("UPDATE users SET status = 'SUSPENDED' WHERE id = :id"), {"id": user_id})
        db.execute(text("DELETE FROM auth_sessions WHERE user_id = :id"), {"id": user_id})
    else:
        if user["status"] != "SUSPENDED":
            raise HTTPException(409, "Account is not blocked")
        new_status = "PENDING" if user["role"] == "validator" and user["verified_at"] is None else "ACTIVE"
        db.execute(text("UPDATE users SET status = CAST(:status AS account_status) WHERE id = :id"),
                   {"id": user_id, "status": new_status})
    db.commit()
    return {"message": "Account updated"}


@router.get("/tables")
def list_tables(db: Session = Depends(get_db)):
    return [{"name": name, "count": db.execute(text(f"SELECT count(*) FROM {name}")).scalar_one()}
            for name in TABLES]


@router.get("/tables/{table}")
def inspect_table(table: str, limit: int = Query(25, ge=1, le=100),
                  offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    if table not in TABLES:
        raise HTTPException(404, "Unknown application table")
    columns = SAFE_COLUMNS.get(table, "*")
    order = "user_id, expires_at" if table == "auth_sessions" else "document_id" if table == "document_processing_summaries" else "id"
    result = db.execute(text(f"SELECT {columns} FROM {table} ORDER BY {order} LIMIT :limit OFFSET :offset"),
                        {"limit": limit, "offset": offset})
    names = list(result.keys())
    rows = [dict(row) for row in result.mappings()]
    count = db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    return {"columns": names, "rows": rows, "count": count}
