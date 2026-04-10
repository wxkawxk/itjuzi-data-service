from sqlalchemy import Column, Date, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.models.base import Base, IDMixin, TimestampMixin


class Company(Base, IDMixin, TimestampMixin):
    __tablename__ = "companies"

    name = Column(String(200), nullable=False, index=True)
    short_name = Column(String(100), index=True)
    legal_name = Column(String(200), index=True)
    english_name = Column(String(255))
    credit_code = Column(String(64), index=True)
    taxpayer_id = Column(String(64))
    organization_code = Column(String(64))

    description = Column(Text)
    logo_url = Column(String(500))
    website = Column(String(500))

    industry = Column(String(50), default="OTHER")
    industry_tags = Column(JSON)
    itjuzi_tags = Column(JSON)
    direction = Column(String(50))

    funding_stage = Column(String(50))
    funding_amount = Column(String(100))
    funding_date = Column(Date)
    investors = Column(JSON)
    funding_rounds = Column(JSON)

    city = Column(String(50), index=True)
    province = Column(String(50))
    address = Column(String(500))
    operating_status = Column(String(50))
    business_status = Column(String(50))
    legal_representative = Column(String(100))
    company_phone = Column(String(50))
    company_email = Column(String(100))
    established_at = Column(Date)
    registered_capital = Column(String(100))
    paid_in_capital = Column(String(100))
    business_term = Column(String(100))
    company_type = Column(String(100))
    business_industry = Column(Text)
    staff_size = Column(String(50))
    insured_count = Column(String(50))
    former_names = Column(Text)
    registration_authority = Column(String(200))
    business_basic_info = Column(JSON)
    shareholder_info = Column(JSON)

    employee_count = Column(String(50))
    founded_year = Column(Integer)

    founder_name = Column(String(100))
    founder_background = Column(Text)
    founding_team = Column(JSON)
    founder_sync_status = Column(String(20), default="pending")
    founder_count = Column(Integer, default=0)
    last_founder_sync_at = Column(DateTime)

    ai_score = Column(Float, default=0)
    ai_analysis = Column(Text)
    priority = Column(String(20), default="MEDIUM")
    priority_source = Column(String(20))
    ai_priority_reason = Column(Text)
    status = Column(String(20), default="PENDING")

    remark = Column(Text)
    next_contact_date = Column(Date)
    business = Column(Text)

    source = Column(String(50))
    source_id = Column(String(100))
    source_url = Column(String(500))

    itjuzi_id = Column(String(50), unique=True, index=True)
    itjuzi_url = Column(String(500))
    itjuzi_crawled_at = Column(Date)

    description_source = Column(String(20))
    logo_url_source = Column(String(20))
    website_source = Column(String(20))
    business_source = Column(String(20))
    industry_source = Column(String(20))
    direction_source = Column(String(20))
    funding_stage_source = Column(String(20))
    city_source = Column(String(20))
    employee_count_source = Column(String(20))
    founded_year_source = Column(String(20))
    founder_name_source = Column(String(20))
    founder_background_source = Column(String(20))
    status_source = Column(String(20))

    tech_info_status = Column(String(20), default="missing")
    tech_info_updated_at = Column(Date)

    candidates = relationship("Candidate", back_populates="company")
