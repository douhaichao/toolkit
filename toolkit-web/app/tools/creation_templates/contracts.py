"""Strict API inputs; unknown fields are never silently dropped."""
from pydantic import Field,model_validator
from .layout_schema import Strict,Layout,BrandValues,ScriptSelection
class Operation(Strict):
    operationId:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
class Upload(Operation):
    name:str=Field(min_length=1,max_length=200)
    dataBase64:str=Field(min_length=1,max_length=8*1024*1024)
    usageNote:str=Field(min_length=1,max_length=2000)
class TemplateSave(Operation):
    expectedRev:int=Field(default=0,ge=0)
    name:str=Field(min_length=1,max_length=200)
    layout:Layout
    archived:bool=False
class BrandSave(Operation):
    expectedRev:int=Field(default=0,ge=0)
    name:str=Field(min_length=1,max_length=200)
    values:BrandValues
    archived:bool=False
class LayoutCreate(Operation):
    expectedProjectRev:int=Field(ge=1)
    name:str=Field(min_length=1,max_length=200)
    recipeId:str|None=None
    templateRevisionId:int|None=Field(default=None,ge=1)
    brandRevisionId:int|None=Field(default=None,ge=1)
    @model_validator(mode='after')
    def selection(self):
        if bool(self.recipeId)==bool(self.templateRevisionId): raise ValueError('必须只选一个内置配方或私有模板版本')
        return self
class LayoutSave(Operation):
    expectedRev:int=Field(ge=1)
    expectedProjectRev:int=Field(ge=1)
    name:str=Field(min_length=1,max_length=200)
    layout:Layout
    brandRevisionId:int|None=Field(default=None,ge=1)
    templateRevisionId:int|None=Field(default=None,ge=1)
    acknowledgeTemplateChange:bool=False
    acknowledgeBrandChange:bool=False
    acknowledgeFontReplacement:bool=False
class Preview(Operation):
    expectedRev:int=Field(ge=1)
class Export(Preview):
    snapshotId:int=Field(ge=1)
class BrandPreview(Strict):
    brandRevisionId:int|None=Field(default=None,ge=1)
    resetOverrides:bool=False
class Fragment(ScriptSelection): pass

class TemplatePreview(Strict):
    templateRevisionId:int=Field(ge=1)
    preserveContent:bool=True
    resetOverrides:bool=False
