"""Additive immutable outputs/packages and descriptive execution attempts."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, JSON, UniqueConstraint
from sqlmodel import SQLModel, Field


class OutputRevision(SQLModel, table=True):
    __tablename__ = 'creation_output_revision'
    __table_args__ = (UniqueConstraint('user_id','operation_key',name='uq_creation_output_operation'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    operation_key: str = Field(max_length=64)
    payload_hash: str = Field(max_length=64)
    snapshot: dict = Field(sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PlatformDeliveryPackage(SQLModel, table=True):
    __tablename__ = 'creation_delivery_package'
    __table_args__ = (UniqueConstraint('user_id','operation_key',name='uq_creation_delivery_operation'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    output_revision_id: int = Field(index=True)
    operation_key: str = Field(max_length=64)
    payload_hash: str = Field(max_length=64)
    snapshot: dict = Field(sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)


class GenerationAttempt(SQLModel, table=True):
    __tablename__ = 'creation_generation_attempt'
    __table_args__ = (UniqueConstraint('user_id','operation_key',name='uq_creation_generation_operation'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    operation_key: str = Field(max_length=64)
    payload_hash: str = Field(max_length=64)
    snapshot: dict = Field(sa_column=Column(JSON,nullable=False))
    state: str = Field(default='prepared',max_length=24)
    rev: int = 1
    task_ref: Optional[dict] = Field(default=None,sa_column=Column(JSON))
    observations: dict = Field(default_factory=dict,sa_column=Column(JSON,nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
