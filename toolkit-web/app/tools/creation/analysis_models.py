"""Immutable manual corrections and candidates; never modify provider reports."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from app.core.operation_identity import OperationId

def long_text(): return Text().with_variant(LONGTEXT(), "mysql")
from sqlmodel import SQLModel, Field

class AnalysisCorrection(SQLModel, table=True):
    __tablename__ = 'creation_analysis_correction'
    __table_args__ = (UniqueConstraint('user_id', 'operation_id', name='uq_analysis_correction_op'), UniqueConstraint('project_id', 'source_key', 'correction_revision', name='uq_analysis_correction_revision'))
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    source_key: str = Field(max_length=64, index=True)
    report_ref_json: str = Field(sa_column=Column(long_text()))
    source_fingerprint: str = Field(max_length=80)
    asset_ref_json: str = Field(default='null', sa_column=Column(long_text()))
    original_text: str = Field(sa_column=Column(long_text()))
    original_times_json: str = Field(default='[]', sa_column=Column(long_text()))
    body: str = Field(sa_column=Column(long_text()))
    times_json: str = Field(default='[]', sa_column=Column(long_text()))
    correction_revision: int
    trust: str = Field(max_length=24)
    operation_id: str = Field(max_length=128, sa_column=Column(OperationId(), nullable=False))
    payload_fingerprint: str = Field(max_length=64)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AnalysisCandidate(SQLModel, table=True):
    __tablename__ = 'creation_analysis_candidate'
    __table_args__ = (UniqueConstraint('user_id', 'operation_id', name='uq_analysis_candidate_op'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    correction_id: int = Field(index=True)
    goal: str = Field(sa_column=Column(long_text()))
    selected_ranges_json: str = Field(sa_column=Column(long_text()))
    selected_text: str = Field(sa_column=Column(long_text()))
    paragraphs_json: str = Field(sa_column=Column(long_text()))
    trust: str = Field(max_length=24)
    operation_id: str = Field(max_length=128, sa_column=Column(OperationId(), nullable=False))
    payload_fingerprint: str = Field(max_length=64)
    created_at: datetime = Field(default_factory=datetime.utcnow)
