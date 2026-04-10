from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import db_session
from app.models.candidate import Candidate
from app.models.company import Company
from app.services.serializers import serialize_candidate, serialize_company


router = APIRouter()


@router.get("")
def list_companies(
    q: str | None = Query(None),
    itjuzi_id: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(db_session),
) -> dict:
    query = db.query(Company)

    if itjuzi_id:
        query = query.filter(Company.itjuzi_id == itjuzi_id)

    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Company.name.ilike(like),
                Company.short_name.ilike(like),
                Company.legal_name.ilike(like),
                Company.credit_code.ilike(like),
            )
        )

    total = query.count()
    items = (
        query.order_by(Company.updated_at.desc().nullslast(), Company.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [serialize_company(item) for item in items],
    }


@router.get("/by-itjuzi/{itjuzi_id}")
def get_company_by_itjuzi_id(
    itjuzi_id: str,
    db: Session = Depends(db_session),
) -> dict:
    company = db.query(Company).filter(Company.itjuzi_id == itjuzi_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="company not found")
    return serialize_company(company, include_candidates=True)


@router.get("/{company_id}/founders")
def get_company_founders(
    company_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    db: Session = Depends(db_session),
) -> dict:
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="company not found")

    query = db.query(Candidate).filter(
        Candidate.company_id == company_id,
        Candidate.is_founder.is_(True),
    )
    total = query.count()
    items = (
        query.order_by(Candidate.updated_at.desc().nullslast(), Candidate.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "company_id": company.id,
        "company_name": company.name,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [serialize_candidate(item) for item in items],
    }


@router.get("/{company_id}")
def get_company(
    company_id: int,
    db: Session = Depends(db_session),
) -> dict:
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="company not found")
    return serialize_company(company, include_candidates=True)
