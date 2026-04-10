import hashlib
import json
import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.candidate import Candidate, Education, WorkExperience
from app.models.company import Company
from app.models.ingest import (
    CandidateMergeLog,
    CandidateRawProfile,
    CandidateSourceRecord,
    CompanyRawSnapshot,
    IngestRun,
)


COMPANY_FIELDS = {
    column.name
    for column in Company.__table__.columns
    if column.name not in {"id", "created_at", "updated_at"}
}

CANDIDATE_FIELDS = {
    column.name
    for column in Candidate.__table__.columns
    if column.name not in {"id", "created_at", "updated_at"}
}

FOUNDER_TITLE_HINTS = (
    "创始",
    "联合创始",
    "founder",
    "co-founder",
    "ceo",
    "cto",
    "合伙人",
    "董事长",
)

INVALID_TEAM_TITLE_HINTS = ("人物简介", "反馈")

FOUNDER_TITLE_HINTS = (
    "\u521b\u59cb",
    "\u8054\u5408\u521b\u59cb",
    "\u5408\u4f19\u4eba",
    "\u8463\u4e8b\u957f",
    "founder",
    "co-founder",
    "cofounder",
    "ceo",
    "cto",
)

INVALID_TEAM_TITLE_HINTS = (
    "\u4eba\u7269\u7b80\u4ecb",
    "\u53cd\u9988",
    "profile",
    "intro",
    "feedback",
)

LONG_TEXT_FIELDS = {
    "resume_summary",
    "resume_raw",
    "education_experience",
    "founder_background",
    "description",
}

MERGE_LIST_FIELDS = {
    "investors",
    "industry_tags",
    "itjuzi_tags",
    "education_tags",
    "career_tags",
    "skills",
    "ai_risk_points",
    "ai_sources",
}


def clean_text(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def normalize_name(value: Any) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    text = str(text).strip().lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[()（）\[\]【】<>《》\"'`·,，。.;；:：/\\|_-]+", "", text)
    return text or None


def parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        text = value.strip()
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m", "%Y/%m"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
    return None


def parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, str):
        text = value.strip()
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
    return None


def parse_year(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    match = re.search(r"(\d{4})", str(value))
    if match:
        return int(match.group(1))
    return None


def to_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [to_jsonable(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def make_hash(value: Any) -> str:
    text = json.dumps(to_jsonable(value), ensure_ascii=False, sort_keys=True)
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def default_itjuzi_company_url(itjuzi_id: str | None) -> str | None:
    if not itjuzi_id:
        return None
    return f"https://www.itjuzi.com/company/{itjuzi_id}"


def default_itjuzi_person_url(itjuzi_id: str | None) -> str | None:
    if not itjuzi_id:
        return None
    return f"https://www.itjuzi.com/person/{itjuzi_id}"


def merge_unique_list(existing: Any, incoming: Any) -> list[Any] | None:
    values: list[Any] = []
    seen: set[str] = set()
    for item in (existing or []) + (incoming or []):
        item = to_jsonable(item)
        key = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        values.append(item)
    return values or None


def merge_field_value(field: str, current: Any, incoming: Any) -> Any:
    if incoming is None:
        return current
    if field in LONG_TEXT_FIELDS:
        if not current:
            return incoming
        return incoming if len(str(incoming)) > len(str(current)) else current
    if field in MERGE_LIST_FIELDS or field == "funding_rounds":
        return merge_unique_list(current, incoming)
    if field == "founding_team":
        return incoming or current
    return incoming


def build_identity_hash(data: dict[str, Any]) -> str:
    parts = [
        normalize_name(data.get("name")) or "",
        normalize_name(data.get("current_company_name")) or "",
        clean_text(data.get("current_position")) or "",
    ]
    return hashlib.md5("||".join(parts).encode("utf-8")).hexdigest()


def extract_primary_founder(team_members: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    if not team_members:
        return None
    for member in team_members:
        title = (clean_text(member.get("title")) or "").lower()
        if any(hint in title for hint in FOUNDER_TITLE_HINTS):
            return member
    return team_members[0] if team_members else None


def is_valid_team_member(member: dict[str, Any]) -> bool:
    name = clean_text(member.get("name"))
    title = (clean_text(member.get("title")) or "").lower()
    if not name:
        return False
    return not any(hint in title for hint in INVALID_TEAM_TITLE_HINTS)


def summarize_text(value: Any, limit: int = 500) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 3] + "..."


def normalize_company_payload(data: dict[str, Any], source_platform: str) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field, value in data.items():
        if field not in COMPANY_FIELDS:
            continue
        payload[field] = clean_text(value)

    payload["name"] = (
        clean_text(payload.get("name"))
        or clean_text(payload.get("short_name"))
        or clean_text(payload.get("legal_name"))
    )
    payload["credit_code"] = clean_text(payload.get("credit_code"))
    payload["founded_year"] = parse_year(payload.get("founded_year"))
    payload["established_at"] = parse_date(payload.get("established_at"))
    payload["funding_date"] = parse_date(payload.get("funding_date"))
    payload["next_contact_date"] = parse_date(payload.get("next_contact_date"))
    payload["tech_info_updated_at"] = parse_date(payload.get("tech_info_updated_at"))
    payload["last_founder_sync_at"] = parse_datetime(payload.get("last_founder_sync_at"))
    payload["itjuzi_crawled_at"] = parse_date(payload.get("itjuzi_crawled_at")) or date.today()
    payload["source"] = clean_text(payload.get("source")) or source_platform
    payload["itjuzi_id"] = clean_text(payload.get("itjuzi_id"))
    payload["itjuzi_url"] = clean_text(payload.get("itjuzi_url")) or default_itjuzi_company_url(payload.get("itjuzi_id"))
    payload["source_url"] = clean_text(payload.get("source_url")) or payload.get("itjuzi_url")

    founding_team = payload.get("founding_team") or []
    if isinstance(founding_team, list):
        valid_members = [member for member in founding_team if isinstance(member, dict) and is_valid_team_member(member)]
        payload["founder_count"] = len(valid_members)
        primary_founder = extract_primary_founder(valid_members)
        if primary_founder and not payload.get("founder_name"):
            payload["founder_name"] = clean_text(primary_founder.get("name"))
        if primary_founder and not payload.get("founder_background"):
            payload["founder_background"] = clean_text(primary_founder.get("bio"))
    return {k: v for k, v in payload.items() if v is not None}


def normalize_candidate_payload(data: dict[str, Any], source_platform: str) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field, value in data.items():
        if field not in CANDIDATE_FIELDS:
            continue
        payload[field] = clean_text(value)

    payload["name"] = clean_text(payload.get("name"))
    payload["normalized_name"] = normalize_name(payload.get("normalized_name") or payload.get("name"))
    payload["birth_year"] = parse_year(payload.get("birth_year"))
    payload["age"] = parse_year(payload.get("age"))
    payload["itjuzi_crawled_at"] = parse_date(payload.get("itjuzi_crawled_at")) or date.today()
    payload["last_enriched_at"] = parse_datetime(payload.get("last_enriched_at"))
    payload["source_platform"] = clean_text(payload.get("source_platform")) or source_platform
    payload["raw_source_platform"] = clean_text(payload.get("raw_source_platform")) or payload.get("source_platform")
    payload["itjuzi_id"] = clean_text(payload.get("itjuzi_id"))
    payload["itjuzi_url"] = clean_text(payload.get("itjuzi_url")) or default_itjuzi_person_url(payload.get("itjuzi_id"))
    payload["identity_hash"] = clean_text(payload.get("identity_hash")) or build_identity_hash(payload)
    return {k: v for k, v in payload.items() if v is not None}


class ImportService:
    def __init__(self, db: Session):
        self.db = db

    def _start_run(self, source_platform: str, run_type: str) -> IngestRun:
        run = IngestRun(
            source_platform=source_platform,
            run_type=run_type,
            status="running",
            started_at=datetime.utcnow(),
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run

    def _finish_run(
        self,
        run: IngestRun,
        *,
        status: str,
        company_count: int | None = None,
        candidate_count: int | None = None,
        error_message: str | None = None,
    ) -> None:
        run.status = status
        run.finished_at = datetime.utcnow()
        if company_count is not None:
            run.company_count = company_count
        if candidate_count is not None:
            run.candidate_count = candidate_count
        if error_message:
            run.error_message = error_message
        self.db.add(run)
        self.db.commit()

    def _record_company_snapshot(self, run: IngestRun, data: dict[str, Any]) -> None:
        snapshot = CompanyRawSnapshot(
            run_id=run.id,
            company_itjuzi_id=clean_text(data.get("itjuzi_id")),
            company_name=clean_text(data.get("name")) or clean_text(data.get("legal_name")),
            source_url=clean_text(data.get("source_url")) or clean_text(data.get("itjuzi_url")),
            raw_payload=to_jsonable(data),
            snapshot_hash=make_hash(data),
        )
        self.db.add(snapshot)
        self.db.flush()

    def _record_candidate_raw_profile(
        self,
        run: IngestRun,
        data: dict[str, Any],
        *,
        source_type: str,
        company_itjuzi_id: str | None = None,
    ) -> None:
        profile = CandidateRawProfile(
            run_id=run.id,
            candidate_itjuzi_id=clean_text(data.get("itjuzi_id")),
            candidate_name=clean_text(data.get("name")),
            company_itjuzi_id=clean_text(company_itjuzi_id),
            source_type=source_type,
            source_url=clean_text(data.get("source_url")) or clean_text(data.get("itjuzi_url")),
            raw_payload=to_jsonable(data),
        )
        self.db.add(profile)
        self.db.flush()

    def _find_company(self, payload: dict[str, Any]) -> tuple[Company | None, str | None]:
        itjuzi_id = payload.get("itjuzi_id")
        if itjuzi_id:
            existing = self.db.query(Company).filter(Company.itjuzi_id == itjuzi_id).first()
            if existing:
                return existing, "itjuzi_id"

        credit_code = payload.get("credit_code")
        if credit_code:
            existing = self.db.query(Company).filter(Company.credit_code == credit_code).first()
            if existing:
                return existing, "credit_code"

        names = [payload.get("name"), payload.get("short_name"), payload.get("legal_name")]
        names = [name for name in names if name]
        if names:
            existing = (
                self.db.query(Company)
                .filter(
                    or_(
                        Company.name.in_(names),
                        Company.short_name.in_(names),
                        Company.legal_name.in_(names),
                    )
                )
                .first()
            )
            if existing:
                return existing, "name"
        return None, None

    def _find_candidate(self, payload: dict[str, Any]) -> tuple[Candidate | None, str | None]:
        itjuzi_id = payload.get("itjuzi_id")
        if itjuzi_id:
            existing = self.db.query(Candidate).filter(Candidate.itjuzi_id == itjuzi_id).first()
            if existing:
                return existing, "itjuzi_id"

        identity_hash = payload.get("identity_hash")
        if identity_hash:
            existing = self.db.query(Candidate).filter(Candidate.identity_hash == identity_hash).first()
            if existing:
                return existing, "identity_hash"

        normalized_name = payload.get("normalized_name")
        company_id = payload.get("company_id")
        if normalized_name and company_id:
            existing = (
                self.db.query(Candidate)
                .filter(
                    Candidate.normalized_name == normalized_name,
                    Candidate.company_id == company_id,
                )
                .first()
            )
            if existing:
                return existing, "normalized_name_company_id"

        company_name = payload.get("current_company_name")
        if normalized_name and company_name:
            existing = (
                self.db.query(Candidate)
                .filter(
                    Candidate.normalized_name == normalized_name,
                    Candidate.current_company_name == company_name,
                )
                .first()
            )
            if existing:
                return existing, "normalized_name_company_name"

        return None, None

    def _resolve_company_id(self, payload: dict[str, Any]) -> int | None:
        if payload.get("company_id"):
            return payload["company_id"]

        current_company_name = clean_text(payload.get("current_company_name"))
        if not current_company_name:
            return None

        company = (
            self.db.query(Company)
            .filter(
                or_(
                    Company.name == current_company_name,
                    Company.short_name == current_company_name,
                    Company.legal_name == current_company_name,
                )
            )
            .first()
        )
        return company.id if company else None

    def _apply_payload(self, instance: Any, payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        old_values: dict[str, Any] = {}
        merged_fields: list[str] = []

        for field, incoming in payload.items():
            current = getattr(instance, field, None)
            merged = merge_field_value(field, current, incoming)
            if current != merged:
                old_values[field] = to_jsonable(current)
                setattr(instance, field, merged)
                merged_fields.append(field)

        return old_values, merged_fields

    def _sync_candidate_source_records(
        self,
        candidate: Candidate,
        source_records: list[dict[str, Any]],
        fallback_platform: str,
    ) -> int:
        created = 0
        for item in source_records:
            source_url = clean_text(item.get("source_url"))
            if not source_url:
                continue
            exists = (
                self.db.query(CandidateSourceRecord)
                .filter(
                    CandidateSourceRecord.candidate_id == candidate.id,
                    CandidateSourceRecord.source_url == source_url,
                )
                .first()
            )
            if exists:
                continue

            record = CandidateSourceRecord(
                candidate_id=candidate.id,
                source_platform=clean_text(item.get("source_platform")) or fallback_platform,
                source_url=source_url,
                source_title=clean_text(item.get("source_title")),
                source_snippet=summarize_text(item.get("source_snippet")),
                is_primary=bool(item.get("is_primary", False)),
                fetched_at=parse_datetime(item.get("fetched_at")) or datetime.utcnow(),
            )
            self.db.add(record)
            created += 1
        return created

    def _build_default_source_records(
        self,
        payload: dict[str, Any],
        source_platform: str,
    ) -> list[dict[str, Any]]:
        source_url = payload.get("itjuzi_url") or payload.get("source_url")
        if not source_url:
            return []
        return [
            {
                "source_platform": payload.get("raw_source_platform") or source_platform,
                "source_url": source_url,
                "source_title": payload.get("current_position") or payload.get("name"),
                "source_snippet": payload.get("resume_summary") or payload.get("resume_raw"),
                "is_primary": True,
                "fetched_at": datetime.utcnow(),
            }
        ]

    def _log_candidate_merge(
        self,
        candidate: Candidate,
        *,
        matched_by: str | None,
        old_values: dict[str, Any],
        new_values: dict[str, Any],
        merged_fields: list[str],
        decision: str,
    ) -> None:
        log = CandidateMergeLog(
            candidate_id=candidate.id,
            matched_by=matched_by,
            old_values=to_jsonable(old_values),
            new_values=to_jsonable(new_values),
            merged_fields=to_jsonable(merged_fields),
            decision=decision,
        )
        self.db.add(log)
        self.db.flush()

    def _sync_educations(
        self,
        candidate: Candidate,
        educations: list[dict[str, Any]],
        source_platform: str,
    ) -> int:
        created = 0
        for item in educations:
            school_name = clean_text(item.get("school_name"))
            if not school_name:
                continue

            existing = (
                self.db.query(Education)
                .filter(
                    Education.candidate_id == candidate.id,
                    Education.school_name == school_name,
                    Education.degree == clean_text(item.get("degree")),
                    Education.major == clean_text(item.get("major")),
                )
                .first()
            )
            if existing:
                continue

            education = Education(
                candidate_id=candidate.id,
                school_name=school_name,
                degree=clean_text(item.get("degree")),
                major=clean_text(item.get("major")),
                start_date=parse_date(item.get("start_date")),
                end_date=parse_date(item.get("end_date")),
                is_985=bool(item.get("is_985", False)),
                is_211=bool(item.get("is_211", False)),
                is_overseas=bool(item.get("is_overseas", False)),
                source=clean_text(item.get("source")) or source_platform,
                source_url=clean_text(item.get("source_url")),
            )
            self.db.add(education)
            created += 1
        return created

    def _sync_work_experiences(self, candidate: Candidate, experiences: list[dict[str, Any]]) -> int:
        created = 0
        for item in experiences:
            company_name = clean_text(item.get("company_name"))
            if not company_name:
                continue

            existing = (
                self.db.query(WorkExperience)
                .filter(
                    WorkExperience.candidate_id == candidate.id,
                    WorkExperience.company_name == company_name,
                    WorkExperience.position == clean_text(item.get("position")),
                    WorkExperience.start_date == parse_date(item.get("start_date")),
                )
                .first()
            )
            if existing:
                continue

            work = WorkExperience(
                candidate_id=candidate.id,
                company_name=company_name,
                position=clean_text(item.get("position")),
                department=clean_text(item.get("department")),
                start_date=parse_date(item.get("start_date")),
                end_date=parse_date(item.get("end_date")),
                is_current=bool(item.get("is_current", False)),
                description=clean_text(item.get("description")),
            )
            self.db.add(work)
            created += 1
        return created

    def _upsert_candidate_impl(
        self,
        data: dict[str, Any],
        *,
        source_platform: str,
        run: IngestRun,
        source_type: str,
        company_itjuzi_id: str | None = None,
        record_raw_profile: bool = True,
    ) -> dict[str, Any]:
        raw_data = dict(data)
        source_records = raw_data.pop("source_records", None) or []
        educations = raw_data.pop("educations", None) or []
        work_experiences = raw_data.pop("work_experiences", None) or []

        if record_raw_profile:
            self._record_candidate_raw_profile(
                run,
                raw_data,
                source_type=source_type,
                company_itjuzi_id=company_itjuzi_id,
            )

        payload = normalize_candidate_payload(raw_data, source_platform)
        if not payload.get("name"):
            return {
                "action": "error",
                "message": "缺少候选人姓名",
                "run_id": run.id,
                "matched_by": None,
                "created": 0,
                "updated": 0,
                "skipped": 1,
            }

        payload["company_id"] = self._resolve_company_id(payload)
        if payload.get("is_founder") and not payload.get("search_status"):
            payload["search_status"] = "pending"
        if payload.get("is_founder") and not payload.get("profile_stage"):
            payload["profile_stage"] = "raw"

        candidate, matched_by = self._find_candidate(payload)
        action = "updated" if candidate else "created"
        if not candidate:
            candidate = Candidate()
            self.db.add(candidate)

        old_values, merged_fields = self._apply_payload(candidate, payload)
        self.db.flush()

        default_source_records = self._build_default_source_records(payload, source_platform)
        source_record_count = self._sync_candidate_source_records(
            candidate,
            source_records or default_source_records,
            payload.get("raw_source_platform") or source_platform,
        )
        education_count = self._sync_educations(candidate, educations, source_platform)
        work_count = self._sync_work_experiences(candidate, work_experiences)

        if action == "updated" and not merged_fields and not source_record_count and not education_count and not work_count:
            decision = "skipped"
        else:
            decision = action

        self._log_candidate_merge(
            candidate,
            matched_by=matched_by,
            old_values=old_values,
            new_values=payload,
            merged_fields=merged_fields,
            decision=decision,
        )

        return {
            "action": decision,
            "candidate_id": candidate.id,
            "name": candidate.name,
            "run_id": run.id,
            "matched_by": matched_by,
            "created": 1 if decision == "created" else 0,
            "updated": 1 if decision == "updated" else 0,
            "skipped": 1 if decision == "skipped" else 0,
        }

    def _build_founder_candidate_payload(
        self,
        company: Company,
        member: dict[str, Any],
        *,
        source_platform: str,
    ) -> dict[str, Any]:
        title = clean_text(member.get("title"))
        bio = clean_text(member.get("bio"))
        return {
            "name": clean_text(member.get("name")),
            "normalized_name": normalize_name(member.get("name")),
            "company_id": company.id,
            "current_company_name": company.name or company.short_name or company.legal_name,
            "current_position": title,
            "resume_raw": bio,
            "resume_summary": bio,
            "itjuzi_id": clean_text(member.get("itjuzi_id")),
            "itjuzi_url": clean_text(member.get("itjuzi_url")),
            "source_platform": source_platform,
            "raw_source_platform": source_platform,
            "source_url": clean_text(member.get("itjuzi_url")) or company.itjuzi_url,
            "is_founder": True,
            "founder_role": title,
            "profile_stage": "raw",
            "search_status": "pending",
            "identity_hash": build_identity_hash(
                {
                    "name": member.get("name"),
                    "current_company_name": company.name or company.short_name or company.legal_name,
                    "current_position": title,
                }
            ),
        }

    def _sync_company_founders(
        self,
        company: Company,
        founding_team: list[dict[str, Any]],
        *,
        source_platform: str,
        run: IngestRun,
        record_raw_profile: bool = True,
    ) -> dict[str, int]:
        result = {"created": 0, "updated": 0, "skipped": 0, "processed": 0}
        for member in founding_team:
            if not isinstance(member, dict) or not is_valid_team_member(member):
                continue
            founder_payload = self._build_founder_candidate_payload(
                company,
                member,
                source_platform=source_platform,
            )
            response = self._upsert_candidate_impl(
                founder_payload,
                source_platform=source_platform,
                run=run,
                source_type="founding_team",
                company_itjuzi_id=company.itjuzi_id,
                record_raw_profile=record_raw_profile,
            )
            result["processed"] += 1
            result["created"] += response.get("created", 0)
            result["updated"] += response.get("updated", 0)
            result["skipped"] += response.get("skipped", 0)
        return result

    def _upsert_company_impl(
        self,
        data: dict[str, Any],
        *,
        source_platform: str,
        run: IngestRun,
        record_snapshot: bool = True,
        record_founder_raw_profiles: bool = True,
    ) -> dict[str, Any]:
        if record_snapshot:
            self._record_company_snapshot(run, data)
        payload = normalize_company_payload(data, source_platform)
        if not payload.get("name"):
            return {
                "action": "error",
                "message": "缺少公司名称",
                "run_id": run.id,
                "matched_by": None,
                "created": 0,
                "updated": 0,
                "skipped": 1,
                "founder_candidate_count": 0,
            }

        founding_team = payload.get("founding_team") if isinstance(payload.get("founding_team"), list) else []
        company, matched_by = self._find_company(payload)
        action = "updated" if company else "created"
        if not company:
            company = Company()
            self.db.add(company)

        old_values, merged_fields = self._apply_payload(company, payload)
        self.db.flush()

        founder_result = {"created": 0, "updated": 0, "skipped": 0, "processed": 0}
        if founding_team:
            company.founder_sync_status = "running"
            self.db.flush()
            founder_result = self._sync_company_founders(
                company,
                founding_team,
                source_platform=payload.get("source") or source_platform,
                run=run,
                record_raw_profile=record_founder_raw_profiles,
            )
            company.founder_count = founder_result["processed"]
            company.last_founder_sync_at = datetime.utcnow()
            company.founder_sync_status = "done"
        else:
            company.founder_count = 0
            company.last_founder_sync_at = datetime.utcnow()
            company.founder_sync_status = "no_data"

        if action == "updated" and not merged_fields and not founder_result["created"] and not founder_result["updated"]:
            decision = "skipped"
        else:
            decision = action

        return {
            "action": decision,
            "company_id": company.id,
            "name": company.name,
            "run_id": run.id,
            "matched_by": matched_by,
            "created": 1 if decision == "created" else 0,
            "updated": 1 if decision == "updated" else 0,
            "skipped": 1 if decision == "skipped" else 0,
            "founder_candidate_count": founder_result["processed"],
            "founder_created": founder_result["created"],
            "founder_updated": founder_result["updated"],
            "founder_skipped": founder_result["skipped"],
            "old_values": old_values,
        }

    def upsert_company(
        self,
        data: dict[str, Any],
        source_platform: str = "itjuzi",
        *,
        record_snapshot: bool = True,
        record_founder_raw_profiles: bool = True,
    ) -> dict[str, Any]:
        run = self._start_run(source_platform, "company_ingest")
        try:
            response = self._upsert_company_impl(
                data,
                source_platform=source_platform,
                run=run,
                record_snapshot=record_snapshot,
                record_founder_raw_profiles=record_founder_raw_profiles,
            )
            self.db.commit()
            status = "done" if response["action"] != "error" else "failed"
            self._finish_run(
                run,
                status=status,
                company_count=1 if response["action"] in {"created", "updated", "skipped"} else 0,
                candidate_count=response.get("founder_candidate_count", 0),
                error_message=response.get("message"),
            )
            return response
        except Exception as exc:
            self.db.rollback()
            self._finish_run(run, status="failed", error_message=str(exc))
            raise

    def batch_upsert_companies(
        self,
        companies: list[dict[str, Any]],
        source_platform: str = "itjuzi",
        *,
        record_snapshot: bool = True,
        record_founder_raw_profiles: bool = True,
    ) -> dict[str, Any]:
        run = self._start_run(source_platform, "company_batch_ingest")
        result = {
            "run_id": run.id,
            "total": len(companies),
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "candidate_count": 0,
            "errors": [],
        }

        for item in companies:
            try:
                response = self._upsert_company_impl(
                    item,
                    source_platform=source_platform,
                    run=run,
                    record_snapshot=record_snapshot,
                    record_founder_raw_profiles=record_founder_raw_profiles,
                )
                self.db.commit()
                result["created"] += response.get("created", 0)
                result["updated"] += response.get("updated", 0)
                result["skipped"] += response.get("skipped", 0)
                result["candidate_count"] += response.get("founder_candidate_count", 0)
                if response["action"] == "error":
                    result["errors"].append(response.get("message", "unknown error"))
            except Exception as exc:
                self.db.rollback()
                result["errors"].append(f"{item.get('name') or item.get('itjuzi_id')}: {exc}")

        if result["errors"] and result["created"] + result["updated"] + result["skipped"]:
            status = "partial"
        elif result["errors"]:
            status = "failed"
        else:
            status = "done"
        self._finish_run(
            run,
            status=status,
            company_count=result["created"] + result["updated"] + result["skipped"],
            candidate_count=result["candidate_count"],
            error_message="; ".join(result["errors"][:10]) or None,
        )
        return result

    def upsert_candidate(self, data: dict[str, Any], source_platform: str = "itjuzi") -> dict[str, Any]:
        run = self._start_run(source_platform, "candidate_ingest")
        try:
            response = self._upsert_candidate_impl(
                data,
                source_platform=source_platform,
                run=run,
                source_type="candidate_ingest",
                company_itjuzi_id=None,
                record_raw_profile=True,
            )
            self.db.commit()
            status = "done" if response["action"] != "error" else "failed"
            self._finish_run(
                run,
                status=status,
                company_count=0,
                candidate_count=1 if response["action"] in {"created", "updated", "skipped"} else 0,
                error_message=response.get("message"),
            )
            return response
        except Exception as exc:
            self.db.rollback()
            self._finish_run(run, status="failed", error_message=str(exc))
            raise

    def batch_upsert_candidates(
        self,
        candidates: list[dict[str, Any]],
        source_platform: str = "itjuzi",
    ) -> dict[str, Any]:
        run = self._start_run(source_platform, "candidate_batch_ingest")
        result = {
            "run_id": run.id,
            "total": len(candidates),
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "errors": [],
        }

        for item in candidates:
            try:
                response = self._upsert_candidate_impl(
                    item,
                    source_platform=source_platform,
                    run=run,
                    source_type="candidate_ingest",
                    record_raw_profile=True,
                )
                self.db.commit()
                result["created"] += response.get("created", 0)
                result["updated"] += response.get("updated", 0)
                result["skipped"] += response.get("skipped", 0)
                if response["action"] == "error":
                    result["errors"].append(response.get("message", "unknown error"))
            except Exception as exc:
                self.db.rollback()
                result["errors"].append(f"{item.get('name') or item.get('itjuzi_id')}: {exc}")

        if result["errors"] and result["created"] + result["updated"] + result["skipped"]:
            status = "partial"
        elif result["errors"]:
            status = "failed"
        else:
            status = "done"
        self._finish_run(
            run,
            status=status,
            company_count=0,
            candidate_count=result["created"] + result["updated"] + result["skipped"],
            error_message="; ".join(result["errors"][:10]) or None,
        )
        return result

    def sync_founders_for_company(self, company: Company, source_platform: str = "itjuzi") -> dict[str, Any]:
        run = self._start_run(source_platform, "founder_sync")
        try:
            founding_team = company.founding_team or []
            if not isinstance(founding_team, list):
                founding_team = []
            result = self._sync_company_founders(
                company,
                founding_team,
                source_platform=company.source or source_platform,
                run=run,
            )
            company.founder_count = result["processed"]
            company.last_founder_sync_at = datetime.utcnow()
            company.founder_sync_status = "done" if result["processed"] else "no_data"
            self.db.add(company)
            self.db.commit()
            self._finish_run(
                run,
                status="done",
                company_count=1,
                candidate_count=result["processed"],
            )
            return {"run_id": run.id, **result}
        except Exception as exc:
            self.db.rollback()
            self._finish_run(run, status="failed", error_message=str(exc))
            raise
