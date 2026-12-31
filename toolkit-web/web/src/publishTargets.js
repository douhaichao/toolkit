// 一键发布·平台目标配置（半自动：复制文案 + 打开官方发布页，用户在官方页粘贴/上传/发布）。
// 合规要点：不由服务器代发、不托管用户平台登录态——用户在各平台「官方创作者页」用自己的账号发布。
// url 为各平台官方内容发布页；打开后用户自己登录（若未登录）即可。

export const PUBLISH_TARGETS = [
  {
    id: 'xiaohongshu', name: '小红书', accepts: 'image-text', primary: true,
    url: 'https://creator.xiaohongshu.com/publish/publish',
    hint: '图文/视频均可；标题≤20字、正文≤1000字，最多贴 20 个话题',
  },
  {
    id: 'douyin', name: '抖音', accepts: 'video',
    url: 'https://creator.douyin.com/creator-micro/content/upload',
    hint: '以视频为主，图文可发「图文」类目',
  },
  {
    id: 'kuaishou', name: '快手', accepts: 'video',
    url: 'https://cp.kuaishou.com/article/publish/video',
    hint: '以视频为主',
  },
  {
    id: 'bilibili', name: 'B站', accepts: 'video',
    url: 'https://member.bilibili.com/platform/upload/video/frame',
    hint: '以视频为主，图文可发「专栏」',
  },
]

export const TARGET_BY_ID = Object.fromEntries(PUBLISH_TARGETS.map((t) => [t.id, t]))
