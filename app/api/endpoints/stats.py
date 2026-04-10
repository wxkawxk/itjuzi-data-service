from fastapi import APIRouter, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import db_session
from app.models.candidate import Candidate
from app.models.company import Company


router = APIRouter()


@router.get("/stats")
def get_stats(db: Session = Depends(db_session)) -> dict:
    founders_query = db.query(Candidate).filter(Candidate.is_founder.is_(True))
    enriched_query = founders_query.filter(
        or_(
            Candidate.profile_stage == "enriched",
            Candidate.last_enriched_at.isnot(None),
        )
    )

    return {
        "companies": db.query(func.count(Company.id)).scalar() or 0,
        "candidates": db.query(func.count(Candidate.id)).scalar() or 0,
        "founders": founders_query.count(),
        "enriched_founders": enriched_query.count(),
    }
