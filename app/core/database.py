import json
from functools import partial

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.base import Base


_json_serializer = partial(json.dumps, ensure_ascii=False)


def build_engine():
    if settings.DATABASE_URL.startswith("sqlite"):
        return create_engine(
            settings.DATABASE_URL,
            connect_args={"check_same_thread": False},
            json_serializer=_json_serializer,
        )
    return create_engine(settings.DATABASE_URL, json_serializer=_json_serializer)


engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


COMPANY_EXTRA_COLUMNS = {
    "operating_status": "VARCHAR(50)",
    "english_name": "VARCHAR(255)",
    "taxpayer_id": "VARCHAR(64)",
    "organization_code": "VARCHAR(64)",
    "business_status": "VARCHAR(50)",
    "legal_representative": "VARCHAR(100)",
    "established_at": "DATE",
    "registered_capital": "VARCHAR(100)",
    "paid_in_capital": "VARCHAR(100)",
    "business_term": "VARCHAR(100)",
    "company_type": "VARCHAR(100)",
    "business_industry": "TEXT",
    "staff_size": "VARCHAR(50)",
    "insured_count": "VARCHAR(50)",
    "former_names": "TEXT",
    "registration_authority": "VARCHAR(200)",
    "business_basic_info": "JSON",
    "shareholder_info": "JSON",
    "founder_sync_status": "VARCHAR(20)",
    "founder_count": "INTEGER",
    "last_founder_sync_at": "DATETIME",
}

CANDIDATE_EXTRA_COLUMNS = {
    "normalized_name": "VARCHAR(100)",
    "raw_source_platform": "VARCHAR(50)",
    "is_founder": "BOOLEAN",
    "founder_role": "VARCHAR(100)",
    "profile_stage": "VARCHAR(20)",
    "search_status": "VARCHAR(20)",
    "search_error": "TEXT",
    "last_enriched_at": "DATETIME",
}


def _ensure_sqlite_columns(conn, table_name: str, columns: dict[str, str]) -> None:
    existing_columns = {
        row[1]
        for row in conn.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()
    }
    for column_name, column_type in columns.items():
        if column_name not in existing_columns:
            conn.exec_driver_sql(
                f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
            )


def _ensure_information_schema_columns(conn, table_name: str, columns: dict[str, str]) -> None:
    rows = conn.execute(
        text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = :table_name
            """
        ),
        {"table_name": table_name},
    ).fetchall()
    existing_columns = {row[0] for row in rows}
    for column_name, column_type in columns.items():
        if column_name not in existing_columns:
            conn.execute(
                text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
            )


def ensure_schema() -> None:
    with engine.begin() as conn:
        dialect = conn.dialect.name

        if dialect == "sqlite":
            _ensure_sqlite_columns(conn, "companies", COMPANY_EXTRA_COLUMNS)
            _ensure_sqlite_columns(conn, "candidates", CANDIDATE_EXTRA_COLUMNS)
            return

        if dialect in {"postgresql", "mysql"}:
            _ensure_information_schema_columns(conn, "companies", COMPANY_EXTRA_COLUMNS)
            _ensure_information_schema_columns(conn, "candidates", CANDIDATE_EXTRA_COLUMNS)


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app.models import candidate, company, ingest  # noqa: F401

    Base.metadata.create_all(bind=engine)
    ensure_schema()
