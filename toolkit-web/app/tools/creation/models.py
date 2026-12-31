"""Additive owner-scoped creation metadata tables; domain objects remain independent."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column, JSON, UniqueConstraint, Text
from sqlmodel import SQLModel, Field


class CreationProject(SQLModel, table=True):
    __tablename__ = 'creation_project'
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    title: str = Field(max_length=200)
    goal: str = Field(default='', sa_column=Column(Text, nullable=False))
    rev: int = 1
    references: list[dict] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    selected_ref: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    archived_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class CreationOperation(SQLModel, table=True):
    __tablename__ = 'creation_operation'
    __table_args__ = (UniqueConstraint('user_id', 'operation_key', name='uq_creation_operation_owner_key'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    operation_id: str = Field(max_length=80)
    operation_key: str = Field(max_length=64)
    payload_hash: str = Field(max_length=64)
    project_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class CreationAsset(SQLModel, table=True):
    __tablename__ = 'creation_asset'
    __table_args__ = (UniqueConstraint('user_id', 'reference_key', name='uq_creation_asset_owner_reference'),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    reference_key: str = Field(max_length=64)
    reference: dict = Field(sa_column=Column(JSON, nullable=False))
    name: str = Field(max_length=200)
    kind: str = Field(max_length=16, index=True)
    purpose: str = Field(max_length=16)
    order: int = 0
    fingerprint: str = Field(default='', max_length=160)
    source_url: str = Field(default='', max_length=2048)
    source_author: str = Field(default='', max_length=200)
    usage_note: str = Field(default='', sa_column=Column(Text, nullable=False))
    expires_at: Optional[datetime] = None
    rev: int = 1
    archived_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow, index=True)
