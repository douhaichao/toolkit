"""Consume S05 evidence, never maintain a competing production rule list."""
from app.tools.creation import platform_rules as source

def rules_for(platform):return source.platform_rules(platform)
def check(fields,platform,output=None):return source.check_rules({**fields,'platform':platform,'ruleVersion':rules_for(platform)['version']},output or fields)
def production_capabilities(kind):
    return {'creation':{'available':kind in ('video','image','image_set'),'transformations':[]},
            'export':{'requiresOriginalToolAuthorization':True,'requiresActualBytes':True},
            'autoPublish':{'status':'requires_desktop_capability','ready':False,'reason':'由 Desktop 当前平台、内容类型、账号身份及权限预检决定；可导出后人工上传'}}
