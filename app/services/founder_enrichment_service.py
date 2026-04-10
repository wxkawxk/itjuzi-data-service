import hashlib
import json
import logging
import re
import time
from datetime import date, datetime
from typing import Any

import requests
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.candidate import Candidate
from app.models.company import Company
from app.models.ingest import CandidateSourceRecord
from app.services.ai_merge_service import merge_candidate_bio, merge_text_fields
from app.services.import_service import ImportService


logger = logging.getLogger(__name__)


OPENROUTER_API_KEY = settings.OPENROUTER_API_KEY
OPENROUTER_BASE_URL = settings.OPENROUTER_BASE_URL.rstrip("/")
MODEL_FLASH = settings.AI_MODEL_FAST
MODEL_PRO = settings.AI_MODEL_PRO
RETRY_TIMES = 3
CONFIDENCE_THRESHOLD = 6

TECH_POSITIONS = (
    "cto",
    "tech",
    "technology",
    "engineering",
    "developer",
    "architect",
    "vp engineering",
    "technical partner",
    "技术",
    "研发",
    "工程",
    "架构",
)

CORE_POSITIONS = TECH_POSITIONS + (
    "founder",
    "co-founder",
    "cofounder",
    "partner",
    "ceo",
    "coo",
    "cfo",
    "cmo",
    "cpo",
    "创始",
    "联合创始",
    "合伙人",
    "董事长",
    "总裁",
    "总经理",
)

FOUNDER_HINTS = (
    "founder",
    "co-founder",
    "cofounder",
    "创始",
    "联合创始",
    "合伙人",
)


DEGREE_HINTS = (
    "\u535a\u58eb",
    "\u7855\u58eb",
    "\u672c\u79d1",
    "\u5b66\u58eb",
    "phd",
    "doctor",
    "master",
    "bachelor",
    "mba",
)

SCHOOL_HINTS = (
    "\u5927\u5b66",
    "\u5b66\u9662",
    "\u5b66\u6821",
    "\u4e2d\u5b66",
    "university",
    "college",
    "institute",
    "school",
)


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return str(value).strip() or None


def _normalize_name(value: Any) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    text = text.lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[()（）\[\]【】<>\-_,.;，。/\\|`'\":]+", "", text)
    return text or None


def _build_resume_text(
    resume: str | None,
    education: str | None,
    technical_background: str | None,
    marker: str,
) -> str | None:
    parts = []
    if _clean_text(resume):
        parts.append(_clean_text(resume))
    if _clean_text(education):
        parts.append(f"教育背景: {_clean_text(education)}")
    if _clean_text(technical_background):
        parts.append(f"技术背景: {_clean_text(technical_background)}")
    if not parts:
        return None
    parts.append(marker)
    return "\n\n".join(parts)


def _merge_ai_sources(candidate: Candidate, sources: list[str]) -> None:
    merged = list(candidate.ai_sources or [])
    for source in sources:
        if source not in merged:
            merged.append(source)
    candidate.ai_sources = merged or None


def _sync_candidate_source_records(
    db: Session,
    candidate: Candidate,
    sources: list[str],
    *,
    source_platform: str = "ai_search",
) -> None:
    for source_url in sources:
        exists = (
            db.query(CandidateSourceRecord)
            .filter(
                CandidateSourceRecord.candidate_id == candidate.id,
                CandidateSourceRecord.source_url == source_url,
            )
            .first()
        )
        if exists:
            continue

        db.add(
            CandidateSourceRecord(
                candidate_id=candidate.id,
                source_platform=source_platform,
                source_url=source_url,
                source_title=candidate.name,
                source_snippet=(candidate.resume_summary or "")[:400] or None,
                is_primary=False,
                fetched_at=datetime.utcnow(),
            )
        )


def _split_timeline_segments(text: str | None) -> list[str]:
    if not text:
        return []
    normalized = str(text).replace("\r", "\n")
    raw_parts = re.split(r"[|\n]+", normalized)
    segments = []
    for part in raw_parts:
        segment = _clean_text(part)
        if not segment:
            continue
        if segment.startswith("[AI"):
            continue
        if segment.lower().startswith("education background:"):
            continue
        if segment.startswith("鏁欒偛鑳屾櫙"):
            continue
        segments.append(segment)
    return segments


def _parse_date_token(token: str | None, *, is_end: bool = False) -> date | None:
    text = _clean_text(token)
    if not text:
        return None
    lowered = text.lower()
    if lowered in {"present", "current", "now", "\u81f3\u4eca", "\u4eca"}:
        return None

    match = re.match(r"(?P<year>\d{4})(?:[./-](?P<month>\d{1,2}))?", text)
    if not match:
        return None

    year = int(match.group("year"))
    month = int(match.group("month") or (12 if is_end else 1))
    month = max(1, min(month, 12))
    day = 28 if is_end and month == 2 else (30 if is_end and month in {4, 6, 9, 11} else (31 if is_end else 1))
    return date(year, month, day)


def _extract_date_range(segment: str) -> tuple[date | None, date | None, bool, str]:
    pattern = re.compile(
        r"^\s*(?P<start>\d{4}(?:[./-]\d{1,2})?)\s*[-—–~至到]+\s*(?P<end>\d{4}(?:[./-]\d{1,2})?|present|current|now|\u81f3\u4eca|\u4eca)\s+(?P<rest>.+)$",
        re.IGNORECASE,
    )
    match = pattern.match(segment)
    if not match:
        return None, None, False, segment

    end_text = match.group("end")
    is_current = end_text.lower() in {"present", "current", "now"} or end_text in {"\u81f3\u4eca", "\u4eca"}
    return (
        _parse_date_token(match.group("start")),
        _parse_date_token(end_text, is_end=True),
        is_current,
        _clean_text(match.group("rest")) or "",
    )


def _looks_like_education(segment: str) -> bool:
    lowered = segment.lower()
    return any(keyword.lower() in lowered for keyword in DEGREE_HINTS + SCHOOL_HINTS)


def _extract_degree(text: str) -> str | None:
    lowered = text.lower()
    for keyword in DEGREE_HINTS:
        if keyword.lower() in lowered:
            return keyword
    return None


def _parse_education_segments(education_text: str | None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for segment in _split_timeline_segments(education_text):
        start_date, end_date, _, rest = _extract_date_range(segment)
        if not rest or not _looks_like_education(rest):
            continue

        degree = _extract_degree(rest)
        school_name = rest
        major = None
        if degree:
            degree_index = rest.lower().find(degree.lower())
            prefix = _clean_text(rest[:degree_index]) or rest
            tokens = prefix.split()
            if len(tokens) >= 3:
                major = tokens[-1]
                school_name = " ".join(tokens[:-1]) or prefix
            else:
                school_name = prefix

        items.append(
            {
                "school_name": school_name,
                "degree": degree,
                "major": major,
                "start_date": start_date,
                "end_date": end_date,
                "source": "ai_search",
            }
        )
    return items


def _parse_work_segments(work_text: str | None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for segment in _split_timeline_segments(work_text):
        start_date, end_date, is_current, rest = _extract_date_range(segment)
        if not start_date or not rest or _looks_like_education(rest):
            continue

        tokens = rest.split()
        if len(tokens) >= 3:
            company_name = " ".join(tokens[:-1])
            position = tokens[-1]
        elif len(tokens) == 2:
            company_name, position = tokens
        else:
            company_name, position = rest, None

        items.append(
            {
                "company_name": company_name,
                "position": position,
                "start_date": start_date,
                "end_date": end_date,
                "is_current": is_current,
            }
        )
    return items


def _degree_rank(value: str | None) -> int:
    text = (value or "").lower()
    order = {
        "\u5927\u4e13": 1,
        "\u672c\u79d1": 2,
        "\u5b66\u58eb": 2,
        "bachelor": 2,
        "\u7855\u58eb": 3,
        "master": 3,
        "mba": 3,
        "\u535a\u58eb": 4,
        "phd": 4,
        "doctor": 4,
    }
    for key, rank in order.items():
        if key in text:
            return rank
    return 0


def _apply_candidate_structured_summary(
    candidate: Candidate,
    educations: list[dict[str, Any]],
    work_experiences: list[dict[str, Any]],
) -> bool:
    changed = False

    if educations:
        latest_education = max(
            educations,
            key=lambda item: item.get("end_date") or item.get("start_date") or date.min,
        )
        if latest_education.get("degree") and _degree_rank(latest_education["degree"]) >= _degree_rank(candidate.highest_education):
            if latest_education["degree"] != candidate.highest_education:
                candidate.highest_education = latest_education["degree"]
                changed = True
        if latest_education.get("school_name") and not candidate.graduate_school:
            candidate.graduate_school = latest_education["school_name"]
            changed = True
        if latest_education.get("major") and not candidate.major:
            candidate.major = latest_education["major"]
            changed = True

    if work_experiences:
        start_dates = [item.get("start_date") for item in work_experiences if item.get("start_date")]
        if start_dates:
            earliest_year = min(start_dates).year
            work_years = max(0, date.today().year - earliest_year)
            if not candidate.work_years or work_years > candidate.work_years:
                candidate.work_years = work_years
                changed = True

    return changed


def _sync_candidate_structured_resume(
    db: Session,
    candidate: Candidate,
    *,
    work_timeline_text: str | None,
    education_text: str | None,
) -> int:
    service = ImportService(db)
    created = 0
    educations = _parse_education_segments(education_text)
    work_experiences = _parse_work_segments(work_timeline_text)

    if educations:
        created += service._sync_educations(candidate, educations, "ai_search")
    if work_experiences:
        created += service._sync_work_experiences(candidate, work_experiences)

    if _apply_candidate_structured_summary(candidate, educations, work_experiences):
        created += 1

    return created


def _find_company_candidates(db: Session, company_id: int) -> list[Candidate]:
    return db.query(Candidate).filter(Candidate.company_id == company_id).order_by(Candidate.id.asc()).all()


def _find_candidate_by_name(db: Session, company_id: int, name: str) -> Candidate | None:
    normalized_name = _normalize_name(name)
    if not normalized_name:
        return None
    candidates = _find_company_candidates(db, company_id)
    for candidate in candidates:
        if candidate.name == name:
            return candidate
        if candidate.normalized_name and candidate.normalized_name == normalized_name:
            return candidate
        if _normalize_name(candidate.name) == normalized_name:
            return candidate
    return None


def _is_founder_position(position: str | None) -> bool:
    text = (_clean_text(position) or "").lower()
    return any(hint in text for hint in FOUNDER_HINTS)


def verify_url(url: str) -> bool:
    if not isinstance(url, str) or not url.startswith("http"):
        return False
    if "linkedin.com" in url.lower():
        return False
    try:
        response = requests.head(
            url,
            timeout=8,
            allow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        return response.status_code < 400
    except Exception:
        return False


def verify_sources(sources: list[Any]) -> list[str]:
    if not sources:
        return []

    verified: list[str] = []
    for item in sources:
        if isinstance(item, dict):
            source_url = item.get("source_url") or item.get("url")
        else:
            source_url = str(item)

        if not isinstance(source_url, str) or not source_url.startswith("http"):
            continue

        if verify_url(source_url):
            verified.append(source_url)
        else:
            logger.info("source verification failed: %s", source_url[:120])
    return verified


def search_with_gemini(prompt: str, model_name: str, timeout: int = 120) -> str | None:
    if not OPENROUTER_API_KEY:
        logger.error("OPENROUTER_API_KEY is not configured")
        return None

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }

    for attempt in range(RETRY_TIMES):
        try:
            response = requests.post(
                f"{OPENROUTER_BASE_URL}/chat/completions",
                headers=headers,
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            result = response.json()
            return result["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            logger.warning("gemini search failed on attempt %s: %s", attempt + 1, exc)
            if attempt < RETRY_TIMES - 1:
                time.sleep(5)
    return None


def parse_json_from_text(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            if end > start:
                return json.loads(text[start:end].strip())

        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
    except json.JSONDecodeError:
        return None
    return None


def count_resume_segments(resume: str) -> int:
    if not resume:
        return 0
    pattern = r"\d{4}(?:[-./]\d{1,2})?\s*(?:[-—–~至到]\s*(?:今|\d{4}(?:[-./]\d{1,2})?))?"
    return len(re.findall(pattern, str(resume)))


def is_resume_complete(resume_summary: str) -> bool:
    if not resume_summary:
        return False
    segments = count_resume_segments(resume_summary)
    if segments < 2:
        return False

    education_keywords = (
        "大学",
        "学院",
        "本科",
        "硕士",
        "博士",
        "mba",
        "university",
        "college",
    )
    has_education = any(keyword.lower() in str(resume_summary).lower() for keyword in education_keywords)
    return segments >= 3 or has_education


def is_tech_position(position: str) -> bool:
    if not position:
        return False
    lowered = str(position).lower()
    return any(keyword in lowered for keyword in TECH_POSITIONS)


def is_core_position(position: str) -> bool:
    if not position:
        return False
    lowered = str(position).lower()
    return any(keyword in lowered for keyword in CORE_POSITIONS)


def generate_identity_hash(name: str, company_name: str, position: str | None = None) -> str:
    parts = [(_clean_text(name) or "").lower(), (_clean_text(company_name) or "").lower()]
    if _clean_text(position):
        parts.append((_clean_text(position) or "").lower())
    return hashlib.md5("||".join(parts).encode("utf-8")).hexdigest()


def extract_birth_year(education_str: str) -> int | None:
    if not education_str:
        return None

    year_ranges = re.findall(r"(\d{4})\s*[-—–]\s*(\d{4})", education_str)
    if year_ranges:
        for _, end_year in year_ranges:
            end_value = int(end_year)
            if 1990 <= end_value <= 2035:
                if "博士" in education_str:
                    return end_value - 28
                if "硕士" in education_str:
                    return end_value - 25
                return end_value - 22

    single_years = re.findall(r"(\d{4})", education_str)
    for year in single_years:
        year_value = int(year)
        if 1990 <= year_value <= 2035:
            if "博士" in education_str:
                return year_value - 28
            if "硕士" in education_str:
                return year_value - 25
            return year_value - 22
    return None


def build_discover_prompt(
    company_name: str,
    description: str | None = None,
    founder_name: str | None = None,
    founding_team: str | None = None,
) -> str:
    context = [f"公司名称: {company_name}"]
    if description:
        context.append(f"公司简介: {str(description)[:500]}")
    if founder_name:
        context.append(f"已知创始人: {founder_name}")
    if founding_team:
        context.append(f"已知团队信息: {str(founding_team)[:500]}")

    return f"""你是资深的开源信息研究员，请补全公司核心创始团队的真实身份与履历。

已知信息:
{chr(10).join(context)}

搜索优先级:
1. IT 桔子人物页
2. 公司官网 / 关于我们 / 团队页
3. 36Kr / 投资机构新闻稿
4. 公众号文章 / 媒体采访
5. GitHub / LinkedIn / 其他公开资料

请找出这家公司最核心的创始团队成员，至少覆盖创始人、联合创始人、CTO、核心技术合伙人。
要求:
1. 只输出能被公开来源验证的人物
2. sources 必须是真实访问过的 URL，不要编造
3. 简历尽量整理为时间线
4. 如果找不到，不要硬猜

输出 JSON:
```json
{{
  "found": true,
  "tech_leaders": [
    {{
      "name": "姓名",
      "position": "职位",
      "confidence": 1,
      "resume_formatted": "2020-至今 公司 职位 | 2015-2020 公司 职位",
      "education": "2008-2012 学校 专业 本科 | 2012-2015 学校 专业 硕士",
      "technical_background": "技术或业务背景概述",
      "birth_year_estimated": null,
      "sources": ["https://example.com/a", "https://example.com/b"],
      "is_primary": true
    }}
  ],
  "company_update": {{
    "description": null,
    "business": null,
    "funding_stage": null,
    "funding_amount": null,
    "employee_count": null,
    "founder_background": null,
    "founding_team_additions": []
  }}
}}
```"""


def build_resume_prompt(
    person_name: str,
    company_name: str,
    position: str | None,
    current_resume: str | None,
    description: str | None = None,
) -> str:
    context = [
        f"公司: {company_name}",
        f"姓名: {person_name}",
        f"职位: {position or '未知'}",
        f"已有履历: {current_resume or '暂无'}",
    ]
    if description:
        context.append(f"公司简介: {str(description)[:400]}")

    return f"""你是资深的开源信息研究员，请补全人物履历，并优先核实教育背景、工作经历和技术背景。

已知信息:
{chr(10).join(context)}

搜索优先级:
1. IT 桔子人物页
2. 公司官网 / 团队页
3. 36Kr / 投资机构新闻稿
4. 公众号文章 / 媒体采访
5. GitHub / LinkedIn / 其他公开资料

要求:
1. 只保留可验证的信息
2. sources 必须是真实 URL
3. 履历尽量输出为时间线
4. 没把握就返回 found=false

输出 JSON:
```json
{{
  "found": true,
  "confidence": 1,
  "person": {{
    "name": "{person_name}",
    "position": "{position or ''}",
    "resume_formatted": "2020-至今 公司 职位 | 2015-2020 公司 职位",
    "education": "2008-2012 学校 专业 本科 | 2012-2015 学校 专业 硕士",
    "technical_background": "技术背景概述",
    "birth_year_estimated": null,
    "sources": ["https://example.com/a", "https://example.com/b"]
  }}
}}
```"""


def apply_company_update(company: Company, update: dict[str, Any]) -> None:
    new_description = _clean_text(update.get("description"))
    if new_description:
        if company.description:
            merged_description = merge_text_fields(
                company.name,
                "description",
                company.description,
                new_description,
                source_date=str(date.today()),
            )
        else:
            merged_description = new_description
        if merged_description != company.description:
            company.description = merged_description
        company.description_source = "ai_search"

    new_business = _clean_text(update.get("business"))
    if new_business:
        if company.business:
            merged_business = merge_text_fields(
                company.name,
                "business",
                company.business,
                new_business,
                source_date=str(date.today()),
            )
        else:
            merged_business = new_business
        if merged_business != company.business:
            company.business = merged_business
        company.business_source = "ai_search"

    new_stage = _clean_text(update.get("funding_stage"))
    if new_stage and new_stage != company.funding_stage:
        stage_order = [
            "种子轮",
            "天使轮",
            "Pre-A轮",
            "A轮",
            "A+轮",
            "B轮",
            "B+轮",
            "C轮",
            "D轮",
            "E轮",
            "F轮",
            "IPO",
        ]
        old_index = stage_order.index(company.funding_stage) if company.funding_stage in stage_order else -1
        new_index = stage_order.index(new_stage) if new_stage in stage_order else -1
        if new_index > old_index:
            company.funding_stage = new_stage
            company.funding_stage_source = "ai_search"

    new_amount = _clean_text(update.get("funding_amount"))
    if new_amount and not company.funding_amount:
        company.funding_amount = new_amount

    new_employee_count = _clean_text(update.get("employee_count"))
    if new_employee_count and not company.employee_count:
        company.employee_count = new_employee_count

    new_founder_background = _clean_text(update.get("founder_background"))
    if new_founder_background:
        if company.founder_background:
            merged_background = merge_text_fields(
                company.name,
                "founder_background",
                company.founder_background,
                new_founder_background,
                source_date=str(date.today()),
            )
        else:
            merged_background = new_founder_background
        if merged_background != company.founder_background:
            company.founder_background = merged_background
        company.founder_background_source = "ai_search"


def _finalize_candidate_from_ai(
    db: Session,
    candidate: Candidate,
    *,
    position: str | None,
    work_timeline_text: str | None,
    resume_text: str | None,
    education_text: str | None,
    verified_sources: list[str],
    birth_year: int | None,
) -> bool:
    changed = False

    if position and (
        not candidate.current_position or len(position) > len(candidate.current_position or "")
    ):
        candidate.current_position = position
        if _is_founder_position(position):
            candidate.founder_role = position
        changed = True

    if resume_text:
        if candidate.resume_summary:
            merged_resume = merge_candidate_bio(
                candidate.name,
                candidate.resume_summary,
                resume_text,
                source_date=str(date.today()),
            )
        else:
            merged_resume = resume_text
        if merged_resume != candidate.resume_summary:
            candidate.resume_summary = merged_resume
            changed = True

    if education_text:
        if candidate.education_experience:
            merged_education = merge_text_fields(
                candidate.name,
                "education_experience",
                candidate.education_experience,
                education_text,
                source_date=str(date.today()),
            )
        else:
            merged_education = education_text
        if merged_education != candidate.education_experience:
            candidate.education_experience = merged_education
            changed = True

    if birth_year and (not candidate.birth_year or candidate.birth_year_source != "manual"):
        candidate.birth_year = birth_year
        candidate.birth_year_source = "ai_search"
        changed = True

    if verified_sources:
        _merge_ai_sources(candidate, verified_sources)
        _sync_candidate_source_records(db, candidate, verified_sources)
        if verified_sources[0] and not candidate.source_url:
            candidate.source_url = verified_sources[0]
        changed = True

    structured_count = _sync_candidate_structured_resume(
        db,
        candidate,
        work_timeline_text=work_timeline_text,
        education_text=education_text,
    )
    if structured_count:
        changed = True

    candidate.search_status = "done"
    candidate.search_error = None
    candidate.last_enriched_at = datetime.utcnow()
    if resume_text:
        candidate.profile_stage = "enriched"
    elif not candidate.profile_stage:
        candidate.profile_stage = "cleaned"

    return changed


def _mark_candidate_failed(candidate: Candidate, error_message: str) -> None:
    candidate.search_status = "failed"
    candidate.search_error = error_message


def process_single_company(db: Session, company: Company, task_state: dict[str, Any]) -> dict[str, int]:
    stats = {"discovered": 0, "updated": 0}
    company_name = company.name

    task_state["current_company"] = company_name
    task_state["logs"].append(f"开始处理: {company_name}")

    founding_team_str = json.dumps(company.founding_team, ensure_ascii=False) if company.founding_team else None
    prompt = build_discover_prompt(company_name, company.description, company.founder_name, founding_team_str)

    result_text = search_with_gemini(prompt, MODEL_FLASH)
    parsed = parse_json_from_text(result_text) if result_text else None
    if not parsed or not parsed.get("found"):
        fallback_text = search_with_gemini(prompt, MODEL_PRO, timeout=180)
        parsed = parse_json_from_text(fallback_text) if fallback_text else parsed

    if parsed and parsed.get("found"):
        for leader in parsed.get("tech_leaders", []):
            if leader.get("confidence", 0) < CONFIDENCE_THRESHOLD:
                continue

            name = _clean_text(leader.get("name"))
            position = _clean_text(leader.get("position"))
            if not name:
                continue

            verified_sources = verify_sources(leader.get("sources") or [])
            birth_year = leader.get("birth_year_estimated")
            if not birth_year and leader.get("education"):
                birth_year = extract_birth_year(leader["education"])

            resume_text = _build_resume_text(
                leader.get("resume_formatted"),
                leader.get("education"),
                leader.get("technical_background"),
                f"[AI搜索发现 {date.today()}]",
            )

            existing = _find_candidate_by_name(db, company.id, name)
            if existing:
                changed = _finalize_candidate_from_ai(
                    db,
                    existing,
                    position=position,
                    work_timeline_text=_clean_text(leader.get("resume_formatted")),
                    resume_text=resume_text,
                    education_text=_clean_text(leader.get("education")),
                    verified_sources=verified_sources,
                    birth_year=birth_year,
                )
                if changed:
                    stats["updated"] += 1
                    task_state["logs"].append(f"  更新候选人: {name}")
                continue

            candidate = Candidate(
                name=name,
                normalized_name=_normalize_name(name),
                company_id=company.id,
                current_company_name=company_name,
                current_position=position,
                resume_summary=resume_text,
                education_experience=_clean_text(leader.get("education")),
                identity_hash=generate_identity_hash(name, company_name, position),
                source_platform="ai_search",
                raw_source_platform="ai_search",
                source_url=verified_sources[0] if verified_sources else None,
                ai_sources=verified_sources or None,
                birth_year=birth_year,
                birth_year_source="ai_search" if birth_year else None,
                is_founder=_is_founder_position(position),
                founder_role=position if _is_founder_position(position) else None,
                profile_stage="enriched" if resume_text else "cleaned",
                search_status="done",
                last_enriched_at=datetime.utcnow(),
            )
            db.add(candidate)
            db.flush()
            if verified_sources:
                _sync_candidate_source_records(db, candidate, verified_sources)
            _sync_candidate_structured_resume(
                db,
                candidate,
                work_timeline_text=_clean_text(leader.get("resume_formatted")),
                education_text=_clean_text(leader.get("education")),
            )
            stats["discovered"] += 1
            task_state["logs"].append(f"  发现新候选人: {name} ({position or 'unknown'})")

        company_update = parsed.get("company_update", {})
        if company_update:
            apply_company_update(company, company_update)

        db.commit()

    all_candidates = _find_company_candidates(db, company.id)
    incomplete_candidates = [
        candidate
        for candidate in all_candidates
        if (candidate.is_founder or is_core_position(candidate.current_position or ""))
        and not is_resume_complete(candidate.resume_summary or "")
    ]

    for candidate in incomplete_candidates:
        if task_state.get("stop_requested"):
            break

        candidate.search_status = "running"
        candidate.search_error = None
        db.commit()

        task_state["logs"].append(f"  补全履历: {candidate.name}")
        prompt = build_resume_prompt(
            candidate.name,
            company_name,
            candidate.current_position,
            candidate.resume_summary,
            company.description,
        )

        result_text = search_with_gemini(prompt, MODEL_FLASH)
        parsed_person = parse_json_from_text(result_text) if result_text else None
        if not parsed_person or not parsed_person.get("found") or parsed_person.get("confidence", 0) < CONFIDENCE_THRESHOLD:
            fallback_text = search_with_gemini(prompt, MODEL_PRO, timeout=180)
            parsed_person = parse_json_from_text(fallback_text) if fallback_text else parsed_person

        if parsed_person and parsed_person.get("found") and parsed_person.get("confidence", 0) >= CONFIDENCE_THRESHOLD:
            person = parsed_person.get("person", {})
            verified_sources = verify_sources(person.get("sources") or [])
            birth_year = person.get("birth_year_estimated")
            if not birth_year and person.get("education"):
                birth_year = extract_birth_year(person["education"])

            resume_text = _build_resume_text(
                person.get("resume_formatted"),
                person.get("education"),
                person.get("technical_background"),
                f"[AI搜索补全 {date.today()}]",
            )
            changed = _finalize_candidate_from_ai(
                db,
                candidate,
                position=_clean_text(person.get("position")) or candidate.current_position,
                work_timeline_text=_clean_text(person.get("resume_formatted")),
                resume_text=resume_text,
                education_text=_clean_text(person.get("education")),
                verified_sources=verified_sources,
                birth_year=birth_year,
            )
            db.commit()
            if changed:
                stats["updated"] += 1
                task_state["logs"].append(f"  履历已更新: {candidate.name}")
        else:
            _mark_candidate_failed(candidate, "no reliable enrichment result")
            db.commit()

        time.sleep(2)

    tech_candidates = _find_company_candidates(db, company.id)
    tech_leaders = [candidate for candidate in tech_candidates if is_tech_position(candidate.current_position or "")]
    if not tech_leaders:
        new_status = "missing"
    elif any(is_resume_complete(candidate.resume_summary or "") for candidate in tech_leaders):
        new_status = "complete"
    else:
        new_status = "incomplete"

    company.tech_info_status = new_status
    company.tech_info_updated_at = date.today()
    db.commit()

    return stats


def select_companies_for_enrichment(
    db: Session,
    *,
    company_ids: list[int] | None = None,
    limit: int | None = None,
    only_incomplete: bool = True,
) -> list[Company]:
    query = db.query(Company).order_by(Company.id.asc())
    if company_ids:
        query = query.filter(Company.id.in_(company_ids))
    else:
        query = query.filter(
            or_(
                Company.founder_count > 0,
                Company.founding_team.isnot(None),
                Company.founder_name.isnot(None),
            )
        )

    selected: list[Company] = []
    for company in query.all():
        founder_candidates = [
            candidate
            for candidate in company.candidates
            if candidate.is_founder or is_core_position(candidate.current_position or "")
        ]

        if only_incomplete and founder_candidates:
            if all(
                candidate.search_status == "done" and is_resume_complete(candidate.resume_summary or "")
                for candidate in founder_candidates
            ):
                continue

        selected.append(company)
        if limit and len(selected) >= limit:
            break

    return selected


def run_enrichment_batch(db: Session, company_ids: list[int], task_state: dict[str, Any]) -> dict[str, int]:
    result = {"companies_processed": 0, "discovered": 0, "updated": 0, "errors": 0}
    companies = db.query(Company).filter(Company.id.in_(company_ids)).order_by(Company.id.asc()).all()

    task_state["total"] = len(companies)
    task_state["status"] = "running"
    task_state["logs"].append(f"共 {len(companies)} 家公司待处理")

    for index, company in enumerate(companies, start=1):
        if task_state.get("stop_requested"):
            task_state["status"] = "stopped"
            task_state["logs"].append("任务已停止")
            break

        try:
            stats = process_single_company(db, company, task_state)
            result["companies_processed"] += 1
            result["discovered"] += stats["discovered"]
            result["updated"] += stats["updated"]
            task_state["processed"] = index
            task_state["discovered"] = result["discovered"]
            task_state["updated"] = result["updated"]
        except Exception as exc:
            logger.exception("founder enrichment failed for company %s", company.name)
            db.rollback()
            result["errors"] += 1
            task_state["processed"] = index
            task_state["logs"].append(f"{company.name} 处理失败: {str(exc)[:160]}")

        time.sleep(1)

    if task_state["status"] != "stopped":
        task_state["status"] = "completed"
        task_state["logs"].append(
            f"完成: 新发现 {result['discovered']} 人, 更新 {result['updated']} 条履历, 错误 {result['errors']} 个"
        )

    return result
