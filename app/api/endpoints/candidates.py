from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import db_session
from app.models.candidate import Candidate
from app.services.serializers import serialize_candidate


router = APIRouter()


@router.get("")
def list_candidates(
    q: str | None = Query(None),
    itjuzi_id: str | None = Query(None),
    company_id: int | None = Query(None),
    is_founder: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(db_session),
) -> dict:
    query = db.query(Candidate)

    if itjuzi_id:
        query = query.filter(Candidate.itjuzi_id == itjuzi_id)

    if company_id:
        query = query.filter(Candidate.company_id == company_id)

    if is_founder is not None:
        query = query.filter(Candidate.is_founder.is_(is_founder))

    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Candidate.name.ilike(like),
                Candidate.current_company_name.ilike(like),
                Candidate.current_position.ilike(like),
            )
        )

    total = query.count()
    items = (
        query.order_by(Candidate.updated_at.desc().nullslast(), Candidate.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [serialize_candidate(item) for item in items],
    }


@router.get("/by-itjuzi/{itjuzi_id}")
def get_candidate_by_itjuzi_id(
    itjuzi_id: str,
    db: Session = Depends(db_session),
) -> dict:
    candidate = db.query(Candidate).filter(Candidate.itjuzi_id == itjuzi_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="candidate not found")
    return serialize_candidate(candidate, include_details=True)


@router.get("/{candidate_id}")
def get_candidate(
    candidate_id: int,
    db: Session = Depends(db_session),
) -> dict:
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="candidate not found")
    return serialize_candidate(candidate, include_details=True)
