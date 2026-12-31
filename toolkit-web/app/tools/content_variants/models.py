from datetime import datetime
from typing import Optional
from sqlalchemy import Column,JSON,UniqueConstraint
from sqlmodel import SQLModel,Field

class ContentVariant(SQLModel,table=True):
    __tablename__='content_variant'
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    project_id:int=Field(index=True)
    platform:str=Field(max_length=32)
    content_kind:str=Field(max_length=24)
    draft_rev:int=1
    source:dict=Field(sa_column=Column(JSON,nullable=False))
    baseline:dict=Field(sa_column=Column(JSON,nullable=False))
    fields:dict=Field(sa_column=Column(JSON,nullable=False))
    source_history:list=Field(default_factory=list,sa_column=Column(JSON,nullable=False))
    validation:Optional[dict]=Field(default=None,sa_column=Column(JSON))
    validation_history:list=Field(default_factory=list,sa_column=Column(JSON,nullable=False))
    package_revision_id:Optional[int]=None
    archived_at:Optional[datetime]=None
    created_at:datetime=Field(default_factory=datetime.utcnow)
    updated_at:datetime=Field(default_factory=datetime.utcnow)

class VariantOperation(SQLModel,table=True):
    __tablename__='content_variant_operation'
    __table_args__=(UniqueConstraint('user_id','operation_key',name='uq_variant_operation_owner'),)
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    project_id:int=Field(index=True)
    operation_key:str=Field(max_length=64)
    payload_hash:str=Field(max_length=64)
    snapshot:dict=Field(sa_column=Column(JSON,nullable=False))
    created_at:datetime=Field(default_factory=datetime.utcnow)
