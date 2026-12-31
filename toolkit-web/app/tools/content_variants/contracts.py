from typing import Literal
from pydantic import Field,field_validator,ConfigDict
from app.tools.creation.outputs import Strict,ScriptSelection
from app.tools.creation.references import Reference
from app.tools.creation.delivery import DeliveryCreate

Platform=Literal['douyin','xiaohongshu','bilibili','kuaishou']
Kind=Literal['video','image','image_set']
class Source(Strict):
    outputRevisionId:int=Field(gt=0)
    scriptVersion:ScriptSelection|None=None
    packageRevisionId:int|None=Field(default=None,gt=0)
class VariantFields(Strict):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=False)
    outputRevisionId:int=Field(gt=0)
    title:str=Field(default='',max_length=2000)
    body:str=Field(default='',max_length=50000)
    tags:list[str]=Field(default_factory=list,max_length=100)
    coverRef:Reference|None=None
    coverOutputRevisionId:int|None=Field(default=None,gt=0)
    imageOrder:list[Reference]=Field(min_length=1,max_length=100)
    @field_validator('tags')
    @classmethod
    def tags_valid(cls,value):return DeliveryCreate.bounded_tags(value)
class Operation(Strict):
    operationId:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
class RevisionOperation(Operation):
    expectedRev:int=Field(gt=0)
class VariantCreate(Operation):
    platform:Platform
    contentKind:Kind
    source:Source
class VariantPatch(RevisionOperation):
    fields:VariantFields
class SyncPreview(Strict):
    source:Source
class SyncApply(RevisionOperation):
    source:Source
    sourceFingerprint:str=Field(pattern=r'^[0-9a-f]{64}$')
    choices:dict[str,Literal['local','source']]=Field(default_factory=dict)
class DeliveryRequest(RevisionOperation):
    validationFingerprint:str=Field(pattern=r'^[0-9a-f]{64}$')
    acknowledgeUnknownRules:bool=False
class ArchiveRequest(RevisionOperation):
    archived:bool
