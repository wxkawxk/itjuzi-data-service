from typing import Any

from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.ingest import CompanyRawSnapshot
from app.services.import_service import ImportService


def _snapshot_identity(snapshot: CompanyRawSnapshot) -> str:
    return snapshot.company_itjuzi_id or snapshot.company_name or str(snapshot.id)


def select_latest_company_snapshots(
    db: Session,
    *,
    company_id: int | None = None,
    company_itjuzi_id: str | None = None,
    limit: int | None = None,
) -> list[CompanyRawSnapshot]:
    query = db.query(CompanyRawSnapshot).order_by(CompanyRawSnapshot.id.desc())

    if company_itjuzi_id:
        query = query.filter(CompanyRawSnapshot.company_itjuzi_id == company_itjuzi_id)
    elif company_id:
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            return []
        if company.itjuzi_id:
            query = query.filter(CompanyRawSnapshot.company_itjuzi_id == company.itjuzi_id)
        else:
            query = query.filter(CompanyRawSnapshot.company_name == company.name)

    snapshots: list[CompanyRawSnapshot] = []
    seen: set[str] = set()
    for snapshot in query.all():
        identity = _snapshot_identity(snapshot)
        if identity in seen:
            continue
        seen.add(identity)
        snapshots.append(snapshot)
        if limit and len(snapshots) >= limit:
            break

    snapshots.reverse()
    return snapshots


def rebuild_companies_from_snapshots(
    db: Session,
    *,
    company_id: int | None = None,
    company_itjuzi_id: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    snapshots = select_latest_company_snapshots(
        db,
        company_id=company_id,
        company_itjuzi_id=company_itjuzi_id,
        limit=limit,
    )
    payloads = [snapshot.raw_payload for snapshot in snapshots if isinstance(snapshot.raw_payload, dict)]
    if not payloads:
        return {
            "total": 0,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "candidate_count": 0,
            "errors": [],
            "rebuilt_from_snapshots": 0,
        }

    service = ImportService(db)
    result = service.batch_upsert_companies(
        payloads,
        source_platform="snapshot_rebuild",
        record_snapshot=False,
        record_founder_raw_profiles=False,
    )
    result["rebuilt_from_snapshots"] = len(payloads)
    return result
