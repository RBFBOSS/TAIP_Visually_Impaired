from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.APP_ENV == "development",
    # Outside development, keep row values (e-mails, password hashes) out of the
    # log when SQLAlchemy reports a failed statement.
    hide_parameters=settings.APP_ENV != "development",
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    pool_recycle=1800,
    pool_pre_ping=True,
)
