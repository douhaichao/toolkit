"""Immutable script bodies and their mutable document selection."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlmodel import Field, SQLModel
from app.core.operation_identity import OperationId


class ScriptDoc(SQLModel, table=True):
    __tablename__ = "script_doc"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_id: int = Field(index=True)
    title: str = Field(default="", max_length=255)
    rev: int = 1
    current_version_id: Optional[int] = Field(default=None, index=True)
    archived_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ScriptVersion(SQLModel, table=True):
    __tablename__ = "script_version"

    id: Optional[int] = Field(default=None, primary_key=True)
    doc_id: int = Field(index=True)
    user_id: int = Field(index=True)
    body: str = Field(sa_column=Column(Text().with_variant(LONGTEXT(), "mysql"), nullable=False))
    parent_version_id: Optional[int] = None
    source_refs_json: str = Field(default="[]", sa_column=Column(Text, nullable=False))
    operation: str = Field(default="manual_save", max_length=32)
    created_by: int
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ScriptOperation(SQLModel, table=True):
    __tablename__ = "script_operation"
    __table_args__ = (UniqueConstraint("user_id", "operation_id", name="uk_script_operation_owner_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    operation_id: str = Field(max_length=128, sa_column=Column(OperationId(), nullable=False))
    action: str = Field(max_length=32)
    fingerprint: str = Field(max_length=64)
    result_json: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(default_factory=datetime.utcnow)
