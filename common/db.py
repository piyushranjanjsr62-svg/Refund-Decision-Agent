"""
Shared DB connection scaffolding only (declarative Base, engine, session factory).

No business logic and no models live here — per architecture.md D2, each service owns its
own tables. This module exists purely because all services point at the same physical
Postgres instance (a v1 simplification) and therefore need to share one SQLAlchemy engine
config and one declarative Base so Alembic can see every table's metadata in one place.
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/refund_agent")

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a session, always closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
