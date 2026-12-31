// Preserve the existing Chinese homepage entities; public-seo tests guard against drift.
export const HOME_STRUCTURED_DATA = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "https://site.example.invalid/#organization",
      "name": "Toolkit",
      "url": "https://site.example.invalid/",

      "description": "素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页端用于理解与创作，发布在桌面端执行；Windows 评论功能需有效 VIP 及对应客户端版本，网页端不能远程执行本地动作。"
    },
    {
      "@type": "WebSite",
      "@id": "https://site.example.invalid/#website",
      "url": "https://site.example.invalid/",
      "name": "Toolkit · 内容创作与多平台互动工具",
      "inLanguage": "zh-CN",
      "publisher": {
        "@id": "https://site.example.invalid/#organization"
      },
      "description": "素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页端用于理解与创作，发布在桌面端执行；Windows 评论功能需有效 VIP 及对应客户端版本，网页端不能远程执行本地动作。"
    },
    {
      "@type": "SoftwareApplication",
      "@id": "https://site.example.invalid/#app",
      "name": "Toolkit · 内容创作与多平台互动工具",
      "url": "https://site.example.invalid/",
      "applicationCategory": "MultimediaApplication",
      "operatingSystem": "Web、Windows、macOS、Android（各端能力不同；评论工作台仅面向 Windows 对应版本，需有效 VIP）",
      "inLanguage": "zh-CN",
      "publisher": {
        "@id": "https://site.example.invalid/#organization"
      },
      "description": "素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页端用于理解与创作，发布在桌面端执行；Windows 评论功能需有效 VIP 及对应客户端版本，网页端不能远程执行本地动作。",
      "featureList": [
        "素材采集：整理多平台内容与本地素材，按作者归档和批量处理",
        "视频理解：按需提取对白、生成提示词和镜头参考",
        "数字人口播：出镜形象、文案与音色合成配音对口型成片，支持 AI 人物与音色复刻",
        "AI 创作：文生视频、图生视频、文生图、图像编辑、产品图处理、视频延长、标题选题与视频超清",
        "多平台发布：桌面客户端管理发布账号、内容与任务；网页端提供说明与客户端指引",
        "互动工作台：Windows 评论版支持今日头条、小红书、抖音、快手、哔哩哔哩评论；点赞、收藏、关注待开放",
        "互动管理：账号、逐账号 AI 评论候选、任务、日志、设置与旧库导入；评论需有效 VIP，各平台默认 1 个账号，可按组扩容",
        "执行范围：网页端不能远程执行本地发布或互动动作，macOS 与 Android 暂不支持互动工作台",
        "开放平台 API：自助创建 API Key，与网页端共享账号权益",
        "计费：网页端代理按量计费，桌面端支持 BYOK；会员订阅与 AI 用量费用相互独立"
      ],
      "offers": {
        "@type": "Offer",
        "price": "39.9",
        "priceCurrency": "CNY",
        "description": "两套费用相互独立：全平台VIP 按月 ¥39.9 或按年 ¥399，解锁多平台文案提取不限次与桌面客户端；数字人合成、AI 创作、视频超清为代理按量计费，从钱包余额实时扣、每次生成前明示金额、失败自动退回。"
      }
    },
    {
      "@type": "HowTo",
      "@id": "https://site.example.invalid/#howto",
      "name": "在 Toolkit 完成内容创作与多平台互动",
      "description": "素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页端用于理解与创作，发布在桌面端执行；Windows 评论功能需有效 VIP 及对应客户端版本，网页端不能远程执行本地动作。",
      "step": [
        {
          "@type": "HowToStep",
          "position": 1,
          "name": "素材采集与视频理解",
          "text": "整理平台素材与本地视频，按需提取对白、生成提示词与镜头参考。"
        },
        {
          "@type": "HowToStep",
          "position": 2,
          "name": "AI / 数字人口播创作",
          "text": "生成视频、配图与文案，或用出镜形象、文案和音色合成数字人口播成片。"
        },
        {
          "@type": "HowToStep",
          "position": 3,
          "name": "多平台发布",
          "text": "在桌面客户端管理发布账号、组织内容并查看发布任务；具体平台与内容类型以当前版本为准。"
        },
        {
          "@type": "HowToStep",
          "position": 4,
          "name": "互动工作台",
          "text": "评论工作台需要有效 VIP 及对应 Windows 客户端版本。对应版本支持逐账号 AI 评论候选与一键评论；点赞、收藏、关注待开放；网页端不能远程执行，macOS 与 Android 暂不支持。"
        }
      ]
    },
    {
      "@type": "FAQPage",
      "@id": "https://site.example.invalid/#faq",
      "mainEntity": [
        {
          "@type": "Question",
          "name": "Toolkit 能做什么？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Toolkit 是内容创作与多平台互动工具：素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页与桌面采用工作台、素材采集、视频理解、数字人口播、AI 创作、多平台发布、互动工作台七个统一入口；各端实际可用能力不同。"
          }
        },
        {
          "@type": "Question",
          "name": "互动工作台支持哪些平台与动作？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Windows 评论版支持今日头条、小红书、抖音、快手、哔哩哔哩的评论、账号管理、逐账号 AI 评论候选、任务与日志。评论一键提交，无二次确认；点赞、收藏、关注均为待开放。请使用包含评论工作台的 Windows 版本，下载版本以发布说明为准。"
          }
        },
        {
          "@type": "Question",
          "name": "评论需要会员吗？可以绑定几个账号？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "需要有效 VIP。每个平台默认可绑定 1 个账号；每次支付 10 元，可为每个平台各增加 1 个永久名额，可叠加购买。会员到期后名额保留，续费后可继续使用。大量账号可添加客服微信  进行商务沟通。"
          }
        },
        {
          "@type": "Question",
          "name": "Web、APP 和 Desktop 的视频理解有什么区别？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Web 与 APP 可按需选择原文对白、整体视频提示词、主要镜头参考，云端主要镜头参考不提供精确切镜时间。Desktop 提供本地视频处理、更完整的分镜、表情动作分析与可编辑提示词。只运行所选功能需要的阶段，开始前展示报价；官方模式无需自带 Key，Desktop 也支持 BYOK / CYOK。"
          }
        },
        {
          "@type": "Question",
          "name": "网页端或 Mac 可以执行互动任务吗？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "互动任务在 Windows 桌面客户端本机执行，需要登录相应平台账号。网页端提供功能说明与客户端指引，不能远程执行本地发布或互动动作；macOS 与 Android 暂不支持互动工作台。"
          }
        },
        {
          "@type": "Question",
          "name": "数字人合成具体怎么做？需要准备什么？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "三样东西：一个出镜形象（上传自己正对镜头的视频，或直接让 AI 生成一个人物）、一段文案（可粘贴链接自动提取、上传视频转写，或让 AI 写）、一个音色（音色库现成音色或复刻你自己的声音）。三样齐了点合成，系统配音后对口型，直接出成片。"
          }
        },
        {
          "@type": "Question",
          "name": "数字人在网页端还是客户端？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "网页端登录后从「数字人口播」进入，代理计费；桌面客户端也使用「数字人口播」入口，并支持 BYOK（自带 Key）与批量长任务。"
          }
        },
        {
          "@type": "Question",
          "name": "怎么收费？会员和按量计费什么关系？",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "两套独立：「全平台VIP」按月 ¥39.9 或按年 ¥399，解锁多平台文案提取不限次与桌面客户端；数字人合成 / AI 创作 / 视频超清是代理按量计费，从钱包余额实时扣，每次生成前明示金额、失败自动退回。"
          }
        }
      ]
    }
  ]
}

export const HOME_METADATA = {"title":"Toolkit · 内容创作与多平台互动工具","description":"素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页端用于理解与创作，发布在桌面端执行；Windows 评论功能需有效 VIP 及对应客户端版本，网页端不能远程执行本地动作。","keywords":"内容创作,素材采集,视频理解,数字人口播,AI创作,多平台发布,互动工作台,逐账号AI评论候选,账号管理,文案提取,文生视频,图生视频,产品图处理,Toolkit"}
