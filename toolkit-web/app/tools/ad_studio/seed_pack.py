"""抖音精选样板种子包（依据 docs/抖音广告业态分析与样板库规划.md）。

合规声明：所有口播文案均为**平台原创示例**（按业态共性规律撰写，不指向任何真实品牌、
达人或作品）；style_dna / script_skeleton 是对业态共性的抽象参数。不含任何采集内容。

导入方式：管理后台「广告样板库 → 一键导入抖音精选样板包」（幂等：按 style_name 去重，
已存在的跳过；缺失的行业自动补建并启用）。DNA 已预置，导入零 AI 调用、零成本。
"""
from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from app.tools.ad_studio.models import AdIndustry, AdStyleTemplate, TemplateStatus

PACK_VERSION = "douyin-curated-v1"

# 首发覆盖的业态（code, name）——已有同 code 行业则复用，缺失则补建并启用。
PACK_INDUSTRIES = [
    ("beauty", "美妆护肤"),
    ("fashion", "服饰穿搭"),
    ("food", "餐饮美食"),
    ("home_textile", "家居家纺"),
    ("digital", "数码3C"),
    ("baby", "母婴"),
    ("snacks", "食品零食"),
    ("education", "教育培训"),
    ("local_life", "本地生活"),
    ("fitness", "健身健康"),
]

def _dna(avg, freq, color, rhythm, sub, bgm, narrative, hook, tone):
    return {"avg_shot_time": avg, "shot_frequency": freq, "color_style": color,
            "rhythm": rhythm, "subtitle_layout": sub, "bgm_emotion": bgm,
            "narrative_model": narrative, "hook_pattern": hook, "tone": tone,
            "prompt_version": PACK_VERSION}


PACK_TEMPLATES = [
    {
        "industry": "beauty", "style_name": "痛点直击·成分实测风",
        "dna": _dna(1.8, "high", "bright", "fast", "bottom", "exciting",
                    "pain_point_solve", "痛点提问（你是不是也……）", "成分党闺蜜，急促真诚"),
        "skeleton": {"structure": ["痛点提问钩子", "放大痛点场景", "引出产品+核心成分", "上脸实测", "前后对比", "价格锚点+CTA"],
                     "selling_point_style": "成分+浓度数字说话，一次只主打一个功效",
                     "cta_style": "限时价+点击小黄车"},
        "duration": 30,
        "transcript": "你是不是也一到换季脸就爆皮泛红？粉底卡纹卡到不敢见人？别再乱堆功效了，先把屏障修好。这支精华就干一件事：五重神经酰胺，浓度直接拉到百分之三。我连用七天，你看这个侧脸打光，起皮没了，泛红压下去一半。上妆前薄薄一层，粉底服帖到像自己的皮。今天进直播间只要六十九，两支还减二十，姐妹冲完记得回来谢我。",
    },
    {
        "industry": "beauty", "style_name": "闺蜜种草·口碑安利风",
        "dna": _dna(2.2, "medium", "warm", "fast", "bottom", "warm",
                    "testimonial", "身份共鸣（跟我一样XX的姐妹）", "贴心闺蜜，碎碎念式安利"),
        "skeleton": {"structure": ["身份共鸣钩子", "我踩过的坑", "遇到它的转折", "三个真实使用细节", "口碑背书", "CTA"],
                     "selling_point_style": "讲使用细节与体感，不堆参数",
                     "cta_style": "评论区扣1领券"},
        "duration": 30,
        "transcript": "跟我一样黄皮的姐妹听我说，我为了找到不假白的素颜霜，真金白银踩了七八个坑。直到闺蜜把她用了三年的这罐塞给我。第一，抹开是奶油质地，不搓泥；第二，上脸是那种伪素颜的白，同事只会问你最近是不是睡得好；第三，最关键，成分表干干净净，孕期都能用。我现在空瓶第三罐了，评论区扣个1，我把领券链接发你。",
    },
    {
        "industry": "fashion", "style_name": "变装冲击·多套展示风",
        "dna": _dna(1.5, "high", "bright", "fast", "center", "exciting",
                    "product_showcase", "视觉冲击（变装卡点）", "自信利落，少说多秀"),
        "skeleton": {"structure": ["变装卡点钩子", "连续多套快切展示", "面料细节特写", "版型卖点一句话", "价格冲击+CTA"],
                     "selling_point_style": "每套一句话卖点字幕，画面说话",
                     "cta_style": "爆炸帖价格+点击下方"},
        "duration": 15,
        "transcript": "三、二、一，变！这条阔腿裤我直接入了三个色。垂感你们自己看，走路带风，腰头是双排扣加松紧，久坐不勒。一米五五到一米七五都压得住，梨形身材直接闭眼冲。今天上新价三十九，三色同价，点下方小黄车，手慢无。",
    },
    {
        "industry": "food", "style_name": "馋人探店·套餐促销风",
        "dna": _dna(2.0, "high", "warm", "medium", "bottom", "funny",
                    "product_showcase", "视觉冲击（出锅特写）", "接地气吃货，边吃边说"),
        "skeleton": {"structure": ["出锅镜头钩子", "招牌菜特写×2", "口感描述", "环境一扫", "套餐价格对比", "到店CTA"],
                     "selling_point_style": "拉丝/爆汁/滋滋声等通感描述",
                     "cta_style": "团购套餐价+到店暗号"},
        "duration": 30,
        "transcript": "就是这一勺！牛油辣子浇上去的瞬间，隔壁桌都回头了。他家招牌烤鱼，皮烤得焦脆，筷子一戳直接爆汁，底下的豆腐吸满了汤，比鱼还抢手。老板是自贡人，辣得正宗但不齁。今天团他家双人餐，烤鱼加四个配菜加两杯酸梅汤，原价一百二，团购只要六十九。到店报暗号刷到的，再送一份手工酥肉。",
    },
    {
        "industry": "home_textile", "style_name": "睡眠痛点·质感治愈风",
        "dna": _dna(3.2, "low", "warm", "slow", "bottom", "healing",
                    "pain_point_solve", "痛点提问（睡眠场景）", "温柔治愈，语速放慢"),
        "skeleton": {"structure": ["睡眠痛点钩子", "共情放大", "产品质感慢镜", "材质工艺卖点", "使用场景", "安心承诺+CTA"],
                     "selling_point_style": "材质产地+体感描述，慢节奏留白",
                     "cta_style": "七天试睡+今日下单赠品"},
        "duration": 30,
        "transcript": "总在凌晨三点醒，是不是你的被子出了问题？太重压胸口，太轻又锁不住温度。这床被子我们只做一件事：新疆长绒棉，十二道梳棉，蓬松度刚好落在人体最舒服的那一档。盖上的第一晚你就懂了，像被轻轻抱住，翻身也不带跑温。支持七天试睡，睡不好无理由退。今天下单，再送同款纯棉枕套一对，给自己一个踏实的冬天。",
    },
    {
        "industry": "home_textile", "style_name": "收纳改造·前后对比风",
        "dna": _dna(2.2, "medium", "natural", "medium", "bottom", "warm",
                    "comparison", "反常识陈述（一平米=一个衣柜）", "干练主妇，讲效率"),
        "skeleton": {"structure": ["乱→净对比钩子", "问题空间实拍", "产品安装/使用过程", "容量数字对比", "全屋场景延伸", "CTA"],
                     "selling_point_style": "前后对比+容量数字化（能装XX件）",
                     "cta_style": "今日特价+点击下单"},
        "duration": 30,
        "transcript": "同一个阳台角落，你敢信？改造前堆成山，改造后一平米塞下了我全家的换季衣物。就靠这组免安装收纳柜，一层能挂二十件大衣，抽屉抽拉十万次不变形，全钢骨架，一百六十斤的我上去踩都没事。卧室、阳台、飘窗，哪里乱治哪里。今天工厂直发特价，一组只要九十九，第二组半价，点下方链接，把家里的乱收了。",
    },
    {
        "industry": "digital", "style_name": "参数硬核·性价比测评风",
        "dna": _dna(2.0, "medium", "cold", "medium", "bottom", "epic",
                    "comparison", "反常识陈述（百元干翻千元）", "理工男测评，冷静毒舌"),
        "skeleton": {"structure": ["反常识钩子", "同类高价品对比", "核心参数实测×3", "短板坦白", "适用人群", "价格+CTA"],
                     "selling_point_style": "实测数据说话，敢讲一个缺点换信任",
                     "cta_style": "只推给需要的人+链接"},
        "duration": 30,
        "transcript": "一百二的降噪耳机，干翻我手里一千五的旗舰？我本来是不信的。实测给你们看：降噪深度实测三十八分贝，地铁上人声直接糊掉；延迟六十毫秒，打游戏枪声不拖影；续航我从周一用到周五，还剩百分之二十。缺点也说清楚：解析力确实不如旗舰，木耳听不出，发烧友绕道。学生党、通勤党，这个价位闭眼入，链接在下方，理性消费。",
    },
    {
        "industry": "baby", "style_name": "宝妈信任·安全背书风",
        "dna": _dna(2.6, "medium", "warm", "medium", "bottom", "warm",
                    "testimonial", "身份点名（新手宝妈注意）", "过来人宝妈，稳重可信"),
        "skeleton": {"structure": ["身份点名钩子", "育儿焦虑共情", "挑选标准科普", "产品检测/资质背书", "自家娃实拍", "CTA"],
                     "selling_point_style": "资质+检测报告+过来人经验",
                     "cta_style": "备着不吃亏+链接"},
        "duration": 30,
        "transcript": "新手宝妈先停一下，辅食碗真不是越贵越好。我家二宝这套用了一年，就认准三点：第一，食品级硅胶，检测报告敢挂在详情页；第二，底部强吸盘，娃怎么掀都掀不翻，一天少拖三次地；第三，可以进沸水消毒，不变形不发白。当妈的都懂，入口的东西不敢赌。这套今天旗舰店做活动，四件套只要七十九，给娃备着，真不吃亏。",
    },
    {
        "industry": "snacks", "style_name": "吃播冲动·限时抢购风",
        "dna": _dna(1.6, "high", "bright", "fast", "center", "urgent",
                    "product_showcase", "视觉冲击（咬下爆汁）", "吃货主播，语速快带催单"),
        "skeleton": {"structure": ["第一口特写钩子", "连续吃播镜头", "产地/工艺一句话", "囤货场景", "价格倒计时+CTA"],
                     "selling_point_style": "口感通感+产地一句话，重复价格",
                     "cta_style": "倒计时+库存告急催单"},
        "duration": 15,
        "transcript": "咔嚓——听到这声脆响没有？手打虾饼，一口下去全是整只的虾肉，弹到牙齿会跳舞。北海当天的海虾，含量百分之九十五，配料表干净得只有四行。追剧来一包，空气炸锅五分钟。今天最后三小时，两大袋只要二十九块九，二十九块九！库存就剩八百单，点下方，抢完真没了。",
    },
    {
        "industry": "education", "style_name": "焦虑破局·方法论种草风",
        "dna": _dna(2.4, "medium", "natural", "medium", "bottom", "epic",
                    "pain_point_solve", "焦虑提问（为什么你越努力越穷）", "犀利导师，先破后立"),
        "skeleton": {"structure": ["焦虑提问钩子", "戳破常见误区", "给出方法论框架", "学员结果佐证", "低门槛体验课CTA"],
                     "selling_point_style": "先给干货再卖课，框架讲一半留钩子",
                     "cta_style": "一元/九块九体验课+仅限今天"},
        "duration": 30,
        "transcript": "为什么你剪了三百条视频，还是没人看？因为你一直在练手速，没人教你练脑子。爆款从来不是拍出来的，是设计出来的：选题蹭大流量池，开头三秒埋钩子，结尾留互动缺口，这三步占了播放量的八成。我们学员平均入行四十天出第一条十万播放。完整的爆款设计课，今天体验价只要九块九，名额一百个，点下方报名，明晚开课。",
    },
    {
        "industry": "local_life", "style_name": "探店体验·团购冲刺风",
        "dna": _dna(1.8, "high", "bright", "fast", "bottom", "exciting",
                    "testimonial", "身份点名（本地人听我说）", "本地熟人口吻，热情催促"),
        "skeleton": {"structure": ["城市点名钩子", "体验过程实拍", "服务/环境亮点×2", "原价对比", "团购价冲刺CTA"],
                     "selling_point_style": "本地人背书+价格对比冲击",
                     "cta_style": "团购链接+仅限本周"},
        "duration": 15,
        "transcript": "住在城南的朋友听我说，这家新开的美发店卷疯了。总监亲自剪，剪前真的会跟你聊十分钟脸型，我这个头剪完同事追着要地址。店里全程没人推销办卡，这点必须夸。原价一百二的总监剪发，这周团购只要三十九，还送头皮检测。链接就在下方，本地的姐妹先冲为敬。",
    },
    {
        "industry": "fitness", "style_name": "逆袭故事·前后对比风",
        "dna": _dna(2.4, "medium", "dark", "medium", "bottom", "epic",
                    "story", "反常识陈述（我没节食）", "亲历者自述，真诚有力"),
        "skeleton": {"structure": ["前后对比钩子", "低谷自述", "转折点（遇到产品/方法）", "过程记录", "数据结果", "鼓励式CTA"],
                     "selling_point_style": "时间线+数据变化，讲坚持不讲速成",
                     "cta_style": "和我一起开始+链接"},
        "duration": 30,
        "transcript": "左边是六个月前的我，右边是现在。这中间我没节食，也没办健身卡。改变从每天二十分钟开始：这台划船机就放在客厅，追剧的时间顺便把全身百分之八十四的肌肉都动起来。前两周没感觉，第三周裤腰松了，第六个月，体脂从三十掉到二十二。它不吵，不占地，一推就收。别再收藏教程了，和我一起从今晚的二十分钟开始，链接在下方。",
    },
]


def import_pack(session, created_by: int | None = None) -> dict:
    """幂等导入：补建缺失行业（启用）→ 按 style_name 去重插入样板（直接 published）。

    返回 {industries_added, templates_added, templates_skipped}。零 AI 调用。
    """
    # 1) 行业：缺失补建并启用；已存在但停用的顺手启用（首发业态要可见）
    by_code = {i.code: i for i in session.exec(select(AdIndustry)).all()}
    industries_added = 0
    for sort, (code, name) in enumerate(PACK_INDUSTRIES, start=1):
        ind = by_code.get(code)
        if ind is None:
            ind = AdIndustry(code=code, name=name, sort=sort * 10, enabled=True)
            session.add(ind)
            industries_added += 1
        elif not ind.enabled:
            ind.enabled = True
            session.add(ind)
    session.commit()
    by_code = {i.code: i for i in session.exec(select(AdIndustry)).all()}

    # 2) 样板：style_name 已存在则跳过（运营可能改过内容，不覆盖）
    existing_names = {t.style_name for t in session.exec(select(AdStyleTemplate)).all()}
    added = skipped = 0
    for item in PACK_TEMPLATES:
        if item["style_name"] in existing_names:
            skipped += 1
            continue
        ind = by_code.get(item["industry"])
        session.add(AdStyleTemplate(
            industry_id=ind.id if ind else None,
            style_name=item["style_name"],
            style_dna=item["dna"],
            script_skeleton=item["skeleton"],
            transcript=item["transcript"],
            source_title="平台原创示例文案（抖音精选样板包）",
            source_platform="DOUYIN",
            duration_seconds=item.get("duration"),
            prompt_version=PACK_VERSION,
            status=TemplateStatus.PUBLISHED,
            created_by=created_by,
            updated_at=datetime.utcnow(),
        ))
        added += 1
    session.commit()
    return {"industries_added": industries_added,
            "templates_added": added, "templates_skipped": skipped,
            "pack_version": PACK_VERSION}
