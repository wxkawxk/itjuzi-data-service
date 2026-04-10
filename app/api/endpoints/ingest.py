from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_session, verify_crawler_token
from app.schemas.candidate import BatchCandidateImport, CandidateImportData
from app.schemas.company import BatchCompanyImport, CompanyImportData
from app.services.import_service import ImportService


router = APIRouter()


@router.get("/health")
def import_health() -> dict:
    return {"status": "ok", "service": "itjuzi-data-service"}


@router.post("/companies")
def import_company(
    data: CompanyImportData,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    service = ImportService(db)
    return service.upsert_company(data.model_dump(exclude_none=True), source_platform="crawler_api")


@router.post("/companies/batch")
def import_companies_batch(
    payload: BatchCompanyImport,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    service = ImportService(db)
    return service.batch_upsert_companies(
        [item.model_dump(exclude_none=True) for item in payload.companies],
        source_platform=payload.source_platform,
    )


@router.post("/candidates")
def import_candidate(
    data: CandidateImportData,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    service = ImportService(db)
    return service.upsert_candidate(data.model_dump(exclude_none=True), source_platform="crawler_api")


@router.post("/candidates/batch")
def import_candidates_batch(
    payload: BatchCandidateImport,
    db: Session = Depends(db_session),
    _: str = Depends(verify_crawler_token),
) -> dict:
    service = ImportService(db)
    return service.batch_upsert_candidates(
        [item.model_dump(exclude_none=True) for item in payload.candidates],
        source_platform=payload.source_platform,
    )
