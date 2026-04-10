from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class FundingRound(BaseModel):
    date: Optional[str] = None
    round_name: Optional[str] = None
    amount: Optional[str] = None
    investors: Optional[list[str]] = None


class CompanyImportData(BaseModel):
    name: str
    short_name: Optional[str] = None
    legal_name: Optional[str] = None
    english_name: Optional[str] = None
    credit_code: Optional[str] = None
    taxpayer_id: Optional[str] = None
    organization_code: Optional[str] = None
    description: Optional[str] = None
    logo_url: Optional[str] = None
    website: Optional[str] = None
    business: Optional[str] = None
    industry: Optional[str] = None
    industry_tags: Optional[list[str]] = None
    itjuzi_tags: Optional[list[str]] = None
    direction: Optional[str] = None
    funding_stage: Optional[str] = None
    funding_amount: Optional[str] = None
    funding_date: Optional[date] = None
    investors: Optional[list[str]] = None
    funding_rounds: Optional[list[FundingRound]] = None
    city: Optional[str] = None
    province: Optional[str] = None
    address: Optional[str] = None
    operating_status: Optional[str] = None
    business_status: Optional[str] = None
    legal_representative: Optional[str] = None
    company_phone: Optional[str] = None
    company_email: Optional[str] = None
    established_at: Optional[date] = None
    registered_capital: Optional[str] = None
    paid_in_capital: Optional[str] = None
    business_term: Optional[str] = None
    company_type: Optional[str] = None
    business_industry: Optional[str] = None
    staff_size: Optional[str] = None
    insured_count: Optional[str] = None
    former_names: Optional[str] = None
    registration_authority: Optional[str] = None
    business_basic_info: Optional[dict] = None
    shareholder_info: Optional[list[dict]] = None
    employee_count: Optional[str] = None
    founded_year: Optional[int] = None
    founder_name: Optional[str] = None
    founder_background: Optional[str] = None
    founding_team: Optional[list[dict]] = None
    founder_sync_status: Optional[str] = None
    founder_count: Optional[int] = None
    source: Optional[str] = None
    source_id: Optional[str] = None
    source_url: Optional[str] = None
    itjuzi_id: Optional[str] = None
    itjuzi_url: Optional[str] = None
    itjuzi_crawled_at: Optional[date] = None


class BatchCompanyImport(BaseModel):
    source_platform: str = Field("itjuzi", description="来源平台")
    companies: list[CompanyImportData]
