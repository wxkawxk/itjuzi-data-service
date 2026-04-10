from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.models.base import Base, IDMixin, TimestampMixin


class IngestRun(Base, IDMixin):
    __tablename__ = "ingest_runs"

    source_platform = Column(String(50), nullable=False, index=True)
    run_type = Column(String(50), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="running", index=True)
    company_count = Column(Integer, default=0)
    candidate_count = Column(Integer, default=0)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime)
    error_message = Column(Text)

    company_snapshots = relationship("CompanyRawSnapshot", back_populates="run")
    candidate_profiles = relationship("CandidateRawProfile", back_populates="run")


class CompanyRawSnapshot(Base, IDMixin, TimestampMixin):
    __tablename__ = "company_raw_snapshots"

    run_id = Column(Integer, ForeignKey("ingest_runs.id"), nullable=False, index=True)
    company_itjuzi_id = Column(String(50), index=True)
    company_name = Column(String(200), index=True)
    source_url = Column(String(500))
    raw_payload = Column(JSON, nullable=False)
    snapshot_hash = Column(String(64), index=True)

    run = relationship("IngestRun", back_populates="company_snapshots")


class CandidateRawProfile(Base, IDMixin, TimestampMixin):
    __tablename__ = "candidate_raw_profiles"

    run_id = Column(Integer, ForeignKey("ingest_runs.id"), nullable=False, index=True)
    candidate_itjuzi_id = Column(String(50), index=True)
    candidate_name = Column(String(100), index=True)
    company_itjuzi_id = Column(String(50), index=True)
    source_type = Column(String(50), nullable=False, index=True)
    source_url = Column(String(500))
    raw_payload = Column(JSON, nullable=False)

    run = relationship("IngestRun", back_populates="candidate_profiles")


class CandidateSourceRecord(Base, IDMixin, TimestampMixin):
    __tablename__ = "candidate_source_records"

    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)
    source_platform = Column(String(50), nullable=False, index=True)
    source_url = Column(String(500), nullable=False)
    source_title = Column(String(255))
    source_snippet = Column(Text)
    is_primary = Column(Boolean, default=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    candidate = relationship("Candidate", back_populates="source_records")


class CandidateMergeLog(Base, IDMixin, TimestampMixin):
    __tablename__ = "candidate_merge_logs"

    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)
    matched_by = Column(String(50), index=True)
    old_values = Column(JSON)
    new_values = Column(JSON)
    merged_fields = Column(JSON)
    decision = Column(String(50), nullable=False, index=True)

    candidate = relationship("Candidate", back_populates="merge_logs")
