from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import load_settings


settings = load_settings()
db_url = settings.database_url

connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}

engine = create_engine(db_url, connect_args=connect_args, future=True)

if db_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_sqlite_columns() -> None:
    if not db_url.startswith("sqlite"):
        return
    migrations = {
        "master_items": [
            ("currency", "VARCHAR(16) DEFAULT 'IDR'"),
            ("fx_rate_idr", "FLOAT DEFAULT 1.0"),
            ("price_valid_until", "DATETIME"),
        ],
        "projects": [
            ("valid_until", "DATETIME"),
            ("approved_by", "VARCHAR(120)"),
            ("approved_at", "DATETIME"),
            ("risk_tier", "VARCHAR(32) DEFAULT 'MEDIUM'"),
            ("data_verified_by_engineer", "BOOLEAN DEFAULT 0"),
        ],
    }
    with engine.begin() as conn:
        for tbl, cols in migrations.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({tbl})")).fetchall()
            }
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_def}"))


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
