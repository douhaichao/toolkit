"""Append-only revisions plus owner-scoped operation results."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, JSON, UniqueConstraint
from sqlmodel import SQLModel, Field

class Observation(SQLModel, table=True):
    __tablename__ = 'co_observation'
    __table_args__ = (UniqueConstraint('user_id','snapshot_key', name='uq_co_snapshot'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    snapshot_key: str = Field(max_length=64)
    revision: int = 1
    archived: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

class ObservationRevision(SQLModel, table=True):
    __tablename__ = 'co_observation_revision'
    __table_args__ = (UniqueConstraint('observation_id','revision', name='uq_co_observation_revision'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    observation_id: int = Field(index=True)
    revision: int
    snapshot: dict = Field(sa_column=Column(JSON,nullable=False))

class ObservationOperation(SQLModel, table=True):
    __tablename__ = 'co_operation'
    __table_args__ = (UniqueConstraint('user_id','operation_key', name='uq_co_operation_owner_key'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    operation_id: str = Field(max_length=80)
    operation_key: str = Field(max_length=64)
    payload_hash: str = Field(max_length=64)
    kind: str = Field(max_length=24)
    result: dict = Field(default_factory=dict,sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)

class ImportPreview(SQLModel, table=True):
    __tablename__ = 'co_import_preview'
    id: Optional[int] = Field(default=None,primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    file_fingerprint: str = Field(max_length=64)
    rows: list[dict] = Field(sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Review(SQLModel, table=True):
    __tablename__ = 'co_review'
    __table_args__ = (UniqueConstraint('user_id','project_id',name='uq_co_review_project'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    revision: int = 1

class ReviewRevision(SQLModel, table=True):
    __tablename__ = 'co_review_revision'
    __table_args__ = (UniqueConstraint('review_id','revision',name='uq_co_review_revision'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    review_id: int = Field(index=True)
    revision: int
    content: dict = Field(sa_column=Column(JSON,nullable=False))

class Derivation(SQLModel, table=True):
    __tablename__ = 'co_derivation'
    __table_args__ = (UniqueConstraint('user_id','operation_key',name='uq_co_derivation_operation'),)
    id: Optional[int] = Field(default=None,primary_key=True)
    user_id: int = Field(index=True)
    operation_key: str = Field(max_length=64)
    source_project_id: int = Field(index=True)
    review_revision: int
    project_id: int = Field(index=True)
    evidence: list[dict] = Field(sa_column=Column(JSON,nullable=False))
    selected_sources: dict = Field(default_factory=dict,sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)
