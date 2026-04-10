from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.models.base import Base, IDMixin, TimestampMixin


class Candidate(Base, IDMixin, TimestampMixin):
    __tablename__ = "candidates"

    name = Column(String(100), nullable=False, index=True)
    normalized_name = Column(String(100), index=True)
    gender = Column(String(20), default="UNKNOWN")
    birth_year = Column(Integer)
    age = Column(Integer)

    phone = Column(String(20))
    email = Column(String(100))
    wechat = Column(String(100))
    city = Column(String(100))

    company_id = Column(Integer, ForeignKey("companies.id"))
    current_company_name = Column(String(200), index=True)
    current_position = Column(String(100))
    current_department = Column(String(100))

    highest_education = Column(String(50))
    graduate_school = Column(String(200))
    major = Column(String(100))
    is_985_211 = Column(Boolean, default=False)
    education_experience = Column(Text)

    education_tags = Column(JSON)
    career_tags = Column(JSON)

    work_years = Column(Integer)
    skills = Column(JSON)
    resume_summary = Column(Text)
    resume_raw = Column(Text)

    maimai_id = Column(String(100))
    maimai_url = Column(String(500))
    linkedin_id = Column(String(100))
    linkedin_url = Column(String(500))
    boss_id = Column(String(100))
    liepin_id = Column(String(100))

    github_url = Column(Text)
    weibo_url = Column(Text)
    zhihu_url = Column(Text)
    bilibili_url = Column(Text)

    ai_score = Column(Float, default=0)
    ai_analysis = Column(Text)
    ai_risk_points = Column(JSON)
    ai_recommend_reason = Column(Text)
    ai_evaluation_reason = Column(Text)

    evaluation = Column(String(20), default="pending")
    contact_status = Column(String(20), default="not_contacted")
    remark = Column(Text)
    priority = Column(String(20))
    priority_source = Column(String(20))

    name_source = Column(String(20))
    gender_source = Column(String(20))
    birth_year_source = Column(String(20))
    phone_source = Column(String(20))
    email_source = Column(String(20))
    wechat_source = Column(String(20))
    highest_education_source = Column(String(20))
    evaluation_source = Column(String(20))
    contact_status_source = Column(String(20))

    source_platform = Column(String(50))
    raw_source_platform = Column(String(50))
    source_url = Column(String(500))
    ai_sources = Column(JSON)

    itjuzi_id = Column(String(50), unique=True, index=True)
    itjuzi_url = Column(String(500))
    itjuzi_crawled_at = Column(Date)

    is_founder = Column(Boolean, default=False, index=True)
    founder_role = Column(String(100))
    profile_stage = Column(String(20), default="raw", index=True)
    search_status = Column(String(20), default="pending", index=True)
    search_error = Column(Text)
    last_enriched_at = Column(DateTime)

    identity_hash = Column(String(64), unique=True, index=True)

    company = relationship("Company", back_populates="candidates")
    work_experiences = relationship(
        "WorkExperience",
        back_populates="candidate",
        order_by="desc(WorkExperience.start_date)",
    )
    educations = relationship(
        "Education",
        back_populates="candidate",
        order_by="desc(Education.start_date)",
    )
    source_records = relationship(
        "CandidateSourceRecord",
        back_populates="candidate",
        order_by="desc(CandidateSourceRecord.created_at)",
    )
    merge_logs = relationship(
        "CandidateMergeLog",
        back_populates="candidate",
        order_by="desc(CandidateMergeLog.created_at)",
    )


class WorkExperience(Base, IDMixin, TimestampMixin):
    __tablename__ = "work_experiences"

    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)
    company_name = Column(String(200), nullable=False)
    position = Column(String(100))
    department = Column(String(100))
    start_date = Column(Date)
    end_date = Column(Date)
    is_current = Column(Boolean, default=False)
    description = Column(Text)

    candidate = relationship("Candidate", back_populates="work_experiences")


class Education(Base, IDMixin, TimestampMixin):
    __tablename__ = "educations"

    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)
    school_name = Column(String(200), nullable=False)
    degree = Column(String(50))
    major = Column(String(100))
    start_date = Column(Date)
    end_date = Column(Date)
    is_985 = Column(Boolean, default=False)
    is_211 = Column(Boolean, default=False)
    is_overseas = Column(Boolean, default=False)
    source = Column(String(50))
    source_url = Column(String(500))

    candidate = relationship("Candidate", back_populates="educations")
