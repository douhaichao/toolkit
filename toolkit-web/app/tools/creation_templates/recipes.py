"""Three original finite recipes. Samples are explicitly separate from user records."""
from copy import deepcopy
from .layout_schema import DEFAULT_STYLE
RENDERER_VERSION='pillow-layout-v1'

def text(id,role,value,x,y,w,h,size=None): return {'type':'text','id':id,'role':role,'text':value,'x':x,'y':y,'width':w,'height':h,'fontSize':size,'align':'left'}
def image(x,y,w,h,required=True,reference=None): return {'type':'image','id':'image','x':x,'y':y,'width':w,'height':h,'reference':reference,'required':required,'crop':{'mode':'cover','focusX':.5,'focusY':.5}}
def logo(x,y,w=100,h=100): return {'type':'logo','id':'logo','x':x,'y':y,'width':w,'height':h}

def recipe_layout(recipe):
    common={'schemaVersion':1,'recipeId':recipe,'width':1080,'height':1440,'defaults':deepcopy(DEFAULT_STYLE),'overrides':{},'scriptSelection':None}
    if recipe=='title-cover':
        common['defaults'].update(background='#17233C',titleColor='#FFF8EA',bodyColor='#D5DEEB',accentColor='#C9C0EC')
        common.update(width=1280,height=720,pages=[{'id':'page1','elements':[
            text('label','label','创作者笔记 / 观点',88,64,880,48,28),
            text('title','title','让你的观点\n被更多人看见',88,196,1100,284,112),
            text('body','body','写下一句清楚、有记忆点的主张。',92,544,900,96,32),
            text('edition','label','01',1090,50,110,105,68),logo(1104,560,88,88)]}])
    elif recipe=='image-title':
        common['defaults'].update(background='#FAF7F0',titleColor='#243C33',bodyColor='#52615A',accentColor='#5D7565')
        common['pages']=[{'id':'page1','elements':[
            text('label','label','日常观察 / 视觉笔记',64,56,900,48,28),
            image(64,568,952,740),
            text('title','title','把普通日常\n拍成你的故事',64,150,952,250,100),
            text('body','body','换上你的照片，再写下一段自己的观察。',64,430,952,92,32),
            text('edition','label','生活记录 / 01',64,1352,770,42,24),logo(936,1336,80,80)]}]
    elif recipe=='text-cards':
        common['defaults'].update(background='#EAF0EC',titleColor='#233D32',bodyColor='#405B4D',accentColor='#426B57')
        common['pages']=[{'id':'page1','elements':[
            text('label','label','创作者手册 / 内容方法',72,72,640,48,28),
            text('title','title','做内容前\n先问三个问题',72,284,936,264,104),
            text('body','body','01  这篇写给谁？\n说清具体的人。\n\n02  能带走什么？\n给出一个实用的收获。\n\n03  为什么可信？\n用自己的观察与经历支撑。',72,600,936,610,44),
            text('edition','label','03',820,48,188,180,120),logo(920,1312,88,88)]}]
    else: raise ValueError('未知内置配方')
    for element in common['pages'][0]['elements']:
        if element['type']=='text' and element['role'] in ('title','body'):
            common['defaults']['titleSize' if element['role']=='title' else 'bodySize']=element['fontSize']
            element['fontSize']=None
    return common

RECIPES=[
    {'id':'title-cover','name':'留白标题封面','version':'2','category':'观点封面','description':'深蓝底色与醒目标题，适合观点表达、课程和视频封面。'},
    {'id':'image-title','name':'图片与标题封面','version':'2','category':'杂志图文','description':'奶油色杂志排版，换上自己的照片，记录生活或介绍产品。'},
    {'id':'text-cards','name':'手动分页图文','version':'2','category':'知识卡片','description':'清楚的编号与内容分区，适合步骤、清单和系列知识分享。'},
]

def sample_layout(recipe):
    layout=recipe_layout(recipe)
    sample_ref={'namespace':'creation_template_asset','id':'1','version':'1','storage_scope':'cloud','device_ref':''}
    if recipe=='title-cover':
        layout['pages'][0]['elements'][1]['text']='先说清一件事\n再让别人记住你'
        layout['pages'][0]['elements'][2]['text']='好内容的起点，是一个清楚的判断。'
    elif recipe=='image-title':
        layout['pages'][0]['elements'][1]['reference']=sample_ref
        layout['pages'][0]['elements'][2]['text']='把日常\n过成喜欢的样子'
        layout['pages'][0]['elements'][3]['text']='光线、器物，以及慢一点的生活。'
    else:
        second=deepcopy(layout['pages'][0]);second['id']='page2'
        second['elements'][0]['text']='创作者手册 / 实践'
        second['elements'][1].update(text='从一次观察\n开始你的创作',y=236,height=264)
        second['elements'][2].update(text='选一张照片，记下你看到的细节。\n让文字与图片，一起说清这个故事。',y=550,height=190)
        second['elements'][3]['text']='02'
        second['elements'].append(image(72,798,936,470,reference=sample_ref));layout['pages'].append(second)
    return layout
