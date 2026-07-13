"""
Shared DB connection scaffolding only (declarative Base, engine, session factory).

No business logic and no models live here — per architecture.md D2, each service owns its
own tables. This module exists purely because all services point at the same physical
Postgres instance (a v1 simplification) and therefore need to share one SQLAlchemy engine
config and one declarative Base so Alembic can see every table's metadata in one place.
"""
import os

from sqlalchemy import Enum, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/refund_agent")

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

Base = declarative_base()


def pg_enum(enum_cls, name: str) -> Enum:
    """SQLAlchemy's Enum column type stores a Python enum member's `.name` by default, even
    for `str`-mixin enums - but every migration in alembic/versions/ declares the Postgres
    enum type's values using `.value` (e.g. "delivered", not "DELIVERED"). Without
    `values_callable`, every insert/read of an enum column raises InvalidTextRepresentation
    against a real Postgres instance. Centralized here since it applies to all 7 enum
    columns across the 3 services' models.py files."""
    return Enum(enum_cls, name=name, values_callable=lambda obj: [e.value for e in obj])


def get_db():
    """FastAPI dependency: yields a session, always closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
