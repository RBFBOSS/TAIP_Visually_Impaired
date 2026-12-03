from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import text
from app.database.session import SessionLocal
from app.database.config import settings
from .auth import hash_password


def main():
    if settings.APP_ENV != "development" or settings.DB_HOST not in (
        "localhost", "127.0.0.1", "::1"
    ):
        raise SystemExit("Default admin credentials are for local development only.")

    with SessionLocal() as db:
        admin = db.execute(text("""
            SELECT id FROM users
            WHERE role = 'admin'
            FOR UPDATE
        """)).mappings().one_or_none()

        if admin is None:
            raise SystemExit("Run admin_migration.sql first.")

        db.execute(text("""
            UPDATE users
            SET email = 'admin',
                full_name = 'Administrator',
                password_hash = :password,
                status = 'ACTIVE'
            WHERE id = :id
        """), {
            "id": admin["id"],
            "password": hash_password("admin")
        })

        db.execute(text("""
            DELETE FROM auth_sessions
            WHERE user_id = :id
        """), {"id": admin["id"]})

        db.commit()

        print("Administrator account configured successfully.")


if __name__ == "__main__":
    main()