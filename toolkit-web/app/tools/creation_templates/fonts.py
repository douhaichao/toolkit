"""Allowlisted installed fonts only. No client path or silent fallback."""
import hashlib
import os
from pathlib import Path
from PIL import ImageFont
from fastapi import HTTPException

FONT_SOURCES={
 'microsoft-yahei':{'label':'Microsoft YaHei（系统安装）','path':Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'msyh.ttc','source':'https://learn.microsoft.com/en-us/typography/fonts/font-faq','license':'Windows 随附字体；仅使用本机合法安装资源生成位图，不分发或嵌入字体文件。'},
 'noto-cjk':{'label':'Noto Sans CJK（系统安装）','path':Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),'source':'https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE','license':'SIL Open Font License 1.1；部署需自行安装受许可字体，仓库不包含字体二进制。'},
 'windows-simhei':{'label':'SimHei（系统安装）','path':Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'simhei.ttf','source':'https://learn.microsoft.com/en-us/typography/fonts/font-faq','license':'Windows 随附字体；只输出位图，不分发字体文件。'},
}

def resolve_font(font_id):
    entry=FONT_SOURCES.get(font_id)
    if not entry or not entry['path'].is_file(): raise HTTPException(422,{'code':'font_missing','fontId':font_id,'message':'指定字体不可用，请明确选择已安装替代字体并重新预览'})
    try:
        payload=entry['path'].read_bytes()
        ImageFont.truetype(str(entry['path']),24)
    except (OSError,ValueError): raise HTTPException(422,{'code':'font_unreadable','fontId':font_id})
    return {'id':font_id,'label':entry['label'],'checksum':'sha256:'+hashlib.sha256(payload).hexdigest(),'licenseSource':entry['source'],'usageNote':entry['license']}

def font_catalog():
    rows=[]
    for font_id,entry in FONT_SOURCES.items():
        try: rows.append({**resolve_font(font_id),'available':True})
        except HTTPException: rows.append({'id':font_id,'label':entry['label'],'available':False,'checksum':None,'licenseSource':entry['source'],'usageNote':entry['license']})
    return rows

def load_font(font_id,size):
    return ImageFont.truetype(str(FONT_SOURCES[font_id]['path']),size)
