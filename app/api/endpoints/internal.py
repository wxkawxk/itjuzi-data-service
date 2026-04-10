from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import db_session, verify_crawler_token
from app.models.company import Company
from app.services.founder_rebuild_service import rebuild_companies_from_snapshots
from app.services.import_service import ImportService


router = APIRouter()


class FounderRebuildRequest(BaseModel):
    company_id: int | None = None
    company_itjuzi_id: str | None = None
    limit: int | None = None


@router.post("/companies/{company_id}/sync-founders")
def sync_company_founders(
    company_id: int,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="company not found")

    service = ImportService(db)
    result = service.sync_founders_for_company(company)
    return {
        "company_id": company.id,
        "company_name": company.name,
        **result,
    }


@router.post("/founders/rebuild")
def rebuild_founders_from_snapshots(
    payload: FounderRebuildRequest,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    result = rebuild_companies_from_snapshots(
        db,
        company_id=payload.company_id,
        company_itjuzi_id=payload.company_itjuzi_id,
        limit=payload.limit,
    )
    return result
