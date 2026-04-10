from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class EducationData(BaseModel):
    school_name: str
    degree: Optional[str] = None
    major: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_985: Optional[bool] = False
    is_211: Optional[bool] = False
    is_overseas: Optional[bool] = False
    source: Optional[str] = None
    source_url: Optional[str] = None


class WorkExperienceData(BaseModel):
    company_name: str
    position: Optional[str] = None
    department: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_current: Optional[bool] = False
    description: Optional[str] = None


class CandidateSourceRecordData(BaseModel):
    source_platform: str
    source_url: str
    source_title: Optional[str] = None
    source_snippet: Optional[str] = None
    is_primary: Optional[bool] = False


class CandidateImportData(BaseModel):
    name: str
    normalized_name: Optional[str] = None
    gender: Optional[str] = None
    birth_year: Optional[int] = None
    age: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    wechat: Optional[str] = None
    city: Optional[str] = None
    company_id: Optional[int] = None
    current_company_name: Optional[str] = None
    current_position: Optional[str] = None
    current_department: Optional[str] = None
    highest_education: Optional[str] = None
    graduate_school: Optional[str] = None
    major: Optional[str] = None
    is_985_211: Optional[bool] = None
    education_experience: Optional[str] = None
    education_tags: Optional[list[str]] = None
    career_tags: Optional[list[str]] = None
    work_years: Optional[int] = None
    skills: Optional[list[str]] = None
    resume_summary: Optional[str] = None
    resume_raw: Optional[str] = None
    maimai_id: Optional[str] = None
    maimai_url: Optional[str] = None
    linkedin_id: Optional[str] = None
    linkedin_url: Optional[str] = None
    boss_id: Optional[str] = None
    liepin_id: Optional[str] = None
    github_url: Optional[str] = None
    weibo_url: Optional[str] = None
    zhihu_url: Optional[str] = None
    bilibili_url: Optional[str] = None
    ai_score: Optional[float] = None
    ai_analysis: Optional[str] = None
    ai_risk_points: Optional[list[str]] = None
    ai_recommend_reason: Optional[str] = None
    ai_evaluation_reason: Optional[str] = None
    evaluation: Optional[str] = None
    contact_status: Optional[str] = None
    remark: Optional[str] = None
    priority: Optional[str] = None
    priority_source: Optional[str] = None
    source_platform: Optional[str] = None
    raw_source_platform: Optional[str] = None
    source_url: Optional[str] = None
    ai_sources: Optional[list[str]] = None
    itjuzi_id: Optional[str] = None
    itjuzi_url: Optional[str] = None
    itjuzi_crawled_at: Optional[date] = None
    is_founder: Optional[bool] = None
    founder_role: Optional[str] = None
    profile_stage: Optional[str] = None
    search_status: Optional[str] = None
    search_error: Optional[str] = None
    last_enriched_at: Optional[datetime] = None
    identity_hash: Optional[str] = None
    educations: Optional[list[EducationData]] = None
    work_experiences: Optional[list[WorkExperienceData]] = None
    source_records: Optional[list[CandidateSourceRecordData]] = None


class BatchCandidateImport(BaseModel):
    source_platform: str = Field("itjuzi", description="来源平台")
    candidates: list[CandidateImportData]
