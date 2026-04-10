from datetime import date, datetime
from typing import Any


def _serialize_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def serialize_company(company, include_candidates: bool = False) -> dict:
    data = {column.name: _serialize_value(getattr(company, column.name)) for column in company.__table__.columns}
    if include_candidates:
        data["candidates"] = [
            {
                "id": candidate.id,
                "name": candidate.name,
                "current_position": candidate.current_position,
                "itjuzi_id": candidate.itjuzi_id,
            }
            for candidate in company.candidates
        ]
        data["founders"] = [
            {
                "id": candidate.id,
                "name": candidate.name,
                "founder_role": candidate.founder_role,
                "current_position": candidate.current_position,
                "resume_summary": candidate.resume_summary,
                "itjuzi_id": candidate.itjuzi_id,
                "itjuzi_url": candidate.itjuzi_url,
                "profile_stage": candidate.profile_stage,
            }
            for candidate in company.candidates
            if getattr(candidate, "is_founder", False)
        ]
    return data


def serialize_candidate(candidate, include_details: bool = False) -> dict:
    data = {column.name: _serialize_value(getattr(candidate, column.name)) for column in candidate.__table__.columns}
    if include_details:
        data["educations"] = [
            {column.name: _serialize_value(getattr(item, column.name)) for column in item.__table__.columns}
            for item in candidate.educations
        ]
        data["work_experiences"] = [
            {column.name: _serialize_value(getattr(item, column.name)) for column in item.__table__.columns}
            for item in candidate.work_experiences
        ]
        data["source_records"] = [
            {column.name: _serialize_value(getattr(item, column.name)) for column in item.__table__.columns}
            for item in candidate.source_records
        ]
    return data
