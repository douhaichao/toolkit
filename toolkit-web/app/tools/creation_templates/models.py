"""Immutable private assets, templates, brands, layout revisions and render snapshots."""
from datetime import datetime
from typing import Optional
from sqlalchemy import Column,JSON,UniqueConstraint
from sqlmodel import SQLModel,Field

class TemplateAsset(SQLModel,table=True):
    __tablename__='ct_asset'
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    version:str=Field(default='1',max_length=16)
    kind:str=Field(default='image',max_length=16)
    role:str=Field(max_length=16)
    name:str=Field(max_length=200)
    stored_name:str=Field(max_length=120)
    fingerprint:str=Field(max_length=80)
    width:int
    height:int
    size:int
    usage_note:str=Field(max_length=2000)
    status:str=Field(default='ready',max_length=16)
    created_at:datetime=Field(default_factory=datetime.utcnow)

class PrivateRecord(SQLModel,table=True):
    __tablename__='ct_private_record'
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    kind:str=Field(max_length=16,index=True)
    name:str=Field(max_length=200)
    revision:int=1
    archived:bool=False
    created_at:datetime=Field(default_factory=datetime.utcnow)

class PrivateRevision(SQLModel,table=True):
    __tablename__='ct_private_revision'
    __table_args__=(UniqueConstraint('record_id','revision',name='uq_ct_private_revision'),)
    id:Optional[int]=Field(default=None,primary_key=True)
    record_id:int=Field(index=True)
    revision:int
    content:dict=Field(sa_column=Column(JSON,nullable=False))
    created_at:datetime=Field(default_factory=datetime.utcnow)

class LayoutDraft(SQLModel,table=True):
    __tablename__='ct_layout'
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    project_id:int=Field(index=True)
    name:str=Field(max_length=200)
    revision:int=1
    created_at:datetime=Field(default_factory=datetime.utcnow)
    updated_at:datetime=Field(default_factory=datetime.utcnow)

class LayoutRevision(SQLModel,table=True):
    __tablename__='ct_layout_revision'
    __table_args__=(UniqueConstraint('layout_id','revision',name='uq_ct_layout_revision'),)
    id:Optional[int]=Field(default=None,primary_key=True)
    layout_id:int=Field(index=True)
    revision:int
    content:dict=Field(sa_column=Column(JSON,nullable=False))
    created_at:datetime=Field(default_factory=datetime.utcnow)

class RenderSnapshot(SQLModel,table=True):
    __tablename__='ct_render_snapshot'
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    layout_id:int=Field(index=True)
    layout_revision:int
    fingerprint:str=Field(max_length=80)
    content:dict=Field(sa_column=Column(JSON,nullable=False))
    created_at:datetime=Field(default_factory=datetime.utcnow)

class TemplateOperation(SQLModel,table=True):
    __tablename__='ct_operation'
    __table_args__=(UniqueConstraint('user_id','operation_key',name='uq_ct_operation'),)
    id:Optional[int]=Field(default=None,primary_key=True)
    user_id:int=Field(index=True)
    operation_key:str=Field(max_length=64)
    payload_hash:str=Field(max_length=64)
    kind:str=Field(max_length=40)
    result:dict=Field(default_factory=dict,sa_column=Column(JSON,nullable=False))
    created_at:datetime=Field(default_factory=datetime.utcnow)
