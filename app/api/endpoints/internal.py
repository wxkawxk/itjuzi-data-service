from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import db_session, verify_crawler_token
from app.models.company import Company
from app.services.import_service import ImportService


router = APIRouter()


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
