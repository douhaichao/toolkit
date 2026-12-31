"""Deterministic Pillow rendering. Preview bytes are the eventual export bytes."""
from copy import deepcopy
import hashlib
import io
import math
import json
from PIL import Image,ImageDraw
from fastapi import HTTPException
from pydantic import ValidationError
from .layout_schema import Layout,DEFAULT_STYLE
from app.tools.creation.references import Reference,identity
from .fonts import resolve_font,load_font
from .recipes import RENDERER_VERSION

def resolve_style(layout,brand):
    result=deepcopy(DEFAULT_STYLE)
    for layer in (layout.get('defaults',{}),brand or {},layout.get('overrides',{})):
        for key,value in layer.items():
            if key in result and (value is not None or key=='logoRef'): result[key]=deepcopy(value)
    return result

def application_status(style,brand,layout=None):
    elements=[e for p in (layout or {}).get('pages',[]) for e in p['elements']]
    result=[]
    for key,value in style.items():
        status='applied' if value is not None else 'missing';reason=None
        if layout and value is not None:
            consumers={'logoRef':lambda e:e['type']=='logo','titleColor':lambda e:e['type']=='text' and e['role']=='title','bodyColor':lambda e:e['type']=='text' and e['role']=='body','titleSize':lambda e:e['type']=='text' and e['role']=='title' and not e.get('fontSize'),'bodySize':lambda e:e['type']=='text' and e['role']!='title' and not e.get('fontSize')}
            if key in consumers and not any(consumers[key](e) for e in elements):
                status='unsupported';reason='当前版式没有使用该字段的元素，或元素已单独设置字号'
        result.append({'field':key,'status':status,'target':'static-layout',**({'reason':reason} if reason else {})})
    for key in ('subtitle','voiceRef'):
        if (brand or {}).get(key) is not None: result.append({'field':key,'status':'unsupported','target':'static-layout','reason':'静态图片不消费字幕时间线或声音；预设已保留，未触发生成'})
    return result


def fit_image(image,size,crop):
    image=image.convert('RGBA');width,height=size
    scale=(max if crop['mode']=='cover' else min)(width/image.width,height/image.height)
    resized=image.resize((max(1,round(image.width*scale)),max(1,round(image.height*scale))),Image.Resampling.LANCZOS)
    if crop['mode']=='cover':
        x=round(max(0,resized.width-width)*crop.get('focusX',.5));y=round(max(0,resized.height-height)*crop.get('focusY',.5))
        return resized.crop((x,y,x+width,y+height))
    canvas=Image.new('RGBA',(width,height),(0,0,0,0));canvas.alpha_composite(resized,((width-resized.width)//2,(height-resized.height)//2));return canvas

def wrap_text(text,font,width):
    lines=[]
    for paragraph in text.replace('\r\n','\n').replace('\r','\n').split('\n'):
        current=''
        for char in paragraph:
            if char=='\t': char='    '
            if current and font.getlength(current+char)>width: lines.append(current);current=char
            else: current+=char
            if font.getlength(current)>width: return None
        lines.append(current)
    return lines

def overlap(a,b):
    return a['x']<b['x']+b['width'] and a['x']+a['width']>b['x'] and a['y']<b['y']+b['height'] and a['y']+a['height']>b['y']

def render_layout(raw_layout,brand,asset_loader):
    try: layout=Layout.model_validate(raw_layout).model_dump(exclude_unset=True)
    except ValidationError as exc: raise HTTPException(422,{'code':'layout_invalid','message':str(exc)})
    if sum(len(e.get('text','')) for p in layout['pages'] for e in p['elements'])>20000: raise HTTPException(422,'整份版式文字超过 20000 字上限')
    style=resolve_style(layout,brand);font_meta=resolve_font(style['fontId']);problems=[];rendered=[];sources={}
    for page in layout['pages']:
        canvas=Image.new('RGBA',(layout['width'],layout['height']),style['background']);draw=ImageDraw.Draw(canvas)
        draw.rectangle((0,0,11,layout['height']),fill=style['accentColor'])
        text_boxes=[]
        for e in page['elements']:
            if e['type']=='text':
                text_boxes.append(e)
                continue
            reference=e.get('reference') if e['type']=='image' else style.get('logoRef')
            if reference is None:
                if e['type']=='image' and e.get('required',True): problems.append({'pageId':page['id'],'elementId':e['id'],'code':'image_missing','message':'必要图片槽未选择素材'})
                continue
            try:
                reference=Reference.model_validate(reference).model_dump()
                data=asset_loader(reference)
                source_hash='sha256:'+hashlib.sha256(data).hexdigest();sources[identity(reference)]={'reference':reference,'fingerprint':source_hash}
                image=Image.open(io.BytesIO(data));image.load()
                crop=e.get('crop',{'mode':'contain','focusX':.5,'focusY':.5})
                rendered_image=fit_image(image,(e['width'],e['height']),crop)
                canvas.alpha_composite(rendered_image,(e['x'],e['y']))
            except HTTPException as exc: problems.append({'pageId':page['id'],'elementId':e['id'],'code':'image_unavailable','message':str(exc.detail)})
            except (OSError,ValueError): problems.append({'pageId':page['id'],'elementId':e['id'],'code':'image_invalid','message':'图片无法读取'})
        for i,e in enumerate(text_boxes):
            if any(overlap(e,other) for other in text_boxes[i+1:]): problems.append({'pageId':page['id'],'elementId':e['id'],'code':'text_overlap','message':'文字区域重叠，请调整位置'})
            text=e['text']
            if not text.strip() and e['role'] in ('title','body'):
                problems.append({'pageId':page['id'],'elementId':e['id'],'code':'text_empty','message':'标题或正文不能为空'});continue
            size=e.get('fontSize') or style['titleSize' if e['role']=='title' else 'bodySize'];font=load_font(style['fontId'],size)
            lines=wrap_text(text,font,e['width']);line_height=math.ceil(size*(1.25 if e['role']=='title' else 1.45))
            if lines is None or len(lines)*line_height>e['height']:
                problems.append({'pageId':page['id'],'elementId':e['id'],'code':'text_overflow','message':'文字超出区域，请缩短、调小字号或增加页面'});continue
            missing=bytes(font.getmask(chr(0x10FFFF)))
            unsupported=[c for c in set(text) if not c.isspace() and bytes(font.getmask(c))==missing]
            if unsupported:
                problems.append({'pageId':page['id'],'elementId':e['id'],'code':'font_glyph_missing','message':'字体不支持字符：'+''.join(sorted(unsupported))[:40]});continue
            color=style['titleColor' if e['role']=='title' else 'accentColor' if e['role']=='label' else 'bodyColor']
            for index,line in enumerate(lines):
                text_width=font.getlength(line);align=e.get('align','left');x=e['x']+(e['width']-text_width)/2 if align=='center' else e['x']+e['width']-text_width if align=='right' else e['x']
                draw.text((x,e['y']+index*line_height),line,font=font,fill=color,anchor='lt')
        stream=io.BytesIO();canvas.convert('RGB').save(stream,format='PNG',compress_level=7)
        data=stream.getvalue();rendered.append({'pageId':page['id'],'bytes':data,'sha256':'sha256:'+hashlib.sha256(data).hexdigest()})
    if problems: raise HTTPException(422,{'code':'render_blocked','problems':problems,'message':'请修复标记页面和字段后重新预览'})
    return {'pages':rendered,'effectiveStyle':style,'font':font_meta,'sourceAssets':list(sources.values()),'rendererVersion':RENDERER_VERSION,'application':application_status(style,brand,layout)}
