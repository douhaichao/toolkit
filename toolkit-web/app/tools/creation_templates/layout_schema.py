"""Bounded schema shared semantically with the finite form editor."""
from typing import Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field,model_validator
from app.tools.creation.references import Reference

class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)

Color=Annotated[str,Field(pattern=r'^#[0-9a-fA-F]{6}$')]
FontId=Annotated[str,Field(min_length=1,max_length=80,pattern=r'^[a-z0-9_-]+$')]

class Subtitle(Strict):
    font: str=Field(default='Noto Sans CJK SC',max_length=100)
    size: int=Field(default=56,ge=12,le=120)
    color: Color='#FFFFFF'
    stroke: Color='#000000'
    strokeWidth: int=Field(default=3,ge=0,le=20)
    align: Literal['top','center','bottom']='bottom'
    marginV: int=Field(default=180,ge=0,le=1920)

class Style(Strict):
    background: Color|None=None
    titleColor: Color|None=None
    bodyColor: Color|None=None
    accentColor: Color|None=None
    fontId: FontId|None=None
    titleSize: int|None=Field(default=None,ge=24,le=120)
    bodySize: int|None=Field(default=None,ge=20,le=64)
    logoRef: Reference|None=None

class BrandValues(Style):
    subtitle: Subtitle|None=None
    voiceRef: Reference|None=None

class Box(Strict):
    id: str=Field(min_length=1,max_length=40,pattern=r'^[a-zA-Z0-9_-]+$')
    x: int=Field(ge=0,le=2400)
    y: int=Field(ge=0,le=2400)
    width: int=Field(ge=16,le=2400)
    height: int=Field(ge=16,le=2400)

class Text(Box):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=False)
    type: Literal['text']='text'
    role: Literal['title','body','label']
    text: str=Field(max_length=4000)
    fontSize: int|None=Field(default=None,ge=16,le=120)
    align: Literal['left','center','right']='left'

class Crop(Strict):
    mode: Literal['cover','contain']='cover'
    focusX: float=Field(default=.5,ge=0,le=1,allow_inf_nan=False)
    focusY: float=Field(default=.5,ge=0,le=1,allow_inf_nan=False)

class ImageSlot(Box):
    type: Literal['image']='image'
    reference: Reference|None=None
    required: bool=True
    crop: Crop=Field(default_factory=Crop)

class Logo(Box):
    type: Literal['logo']='logo'

Element=Annotated[Text|ImageSlot|Logo,Field(discriminator='type')]
class Page(Strict):
    id: str=Field(min_length=1,max_length=40,pattern=r'^[a-zA-Z0-9_-]+$')
    elements: list[Element]=Field(min_length=1,max_length=8)

class ScriptSelection(Strict):
    docId: int=Field(ge=1)
    versionId: int=Field(ge=1)
    start: int=Field(ge=0)
    end: int=Field(ge=1)
    pageId: str=Field(max_length=40)
    elementId: str=Field(max_length=40)

class Layout(Strict):
    schemaVersion: Literal[1]=1
    recipeId: Literal['title-cover','image-title','text-cards']
    width: int=Field(ge=320,le=1920)
    height: int=Field(ge=320,le=1920)
    pages: list[Page]=Field(min_length=1,max_length=8)
    defaults: Style
    overrides: Style=Field(default_factory=Style)
    scriptSelection: ScriptSelection|None=None

    @model_validator(mode='after')
    def bounded(self):
        if self.width*self.height>3000000: raise ValueError('画布超过 300 万像素上限')
        if self.recipeId!='text-cards' and len(self.pages)!=1: raise ValueError('封面只能有一页')
        if len({p.id for p in self.pages})!=len(self.pages): raise ValueError('页面标识不能重复')
        for page in self.pages:
            if len({e.id for e in page.elements})!=len(page.elements): raise ValueError('元素标识不能重复')
            roles=[e.role for e in page.elements if e.type=='text']
            if 'title' not in roles: raise ValueError('每页必须包含标题元素')
            if roles.count('title')!=1 or roles.count('body')>1 or roles.count('label')>2: raise ValueError('超出有限文字元素数量')
            images=[e for e in page.elements if e.type=='image']
            if len(images)>1 or len([e for e in page.elements if e.type=='logo'])>1: raise ValueError('每页最多一个图片槽和一个 Logo 槽')
            if self.recipeId=='image-title' and (len(images)!=1 or not images[0].required): raise ValueError('图片标题封面需要必要图片槽')
            if self.recipeId=='text-cards' and 'body' not in roles: raise ValueError('图文页必须保留正文元素')
            for e in page.elements:
                if e.x+e.width>self.width or e.y+e.height>self.height: raise ValueError(f'页面 {page.id} 元素 {e.id} 超出画布')
        return self

DEFAULT_STYLE={'background':'#F8F9FC','titleColor':'#0E1318','bodyColor':'#4B4D52','accentColor':'#6941C6','fontId':'microsoft-yahei','titleSize':76,'bodySize':38,'logoRef':None}
