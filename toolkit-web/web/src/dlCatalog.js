// 「全能下载工作台」在网页端的功能目录（**只用于展示**）。
//
// 与桌面端 toolkit-desktop/src/navCatalog.js 的 DL_GROUPS 对应：
//   1. 微信生态卡片只追加给服务端确认的有效 SVIP（仅登录后的工作区）。
//   2. 卡片没有 view 字段：网页端点不进任何功能，只引导下载桌面端。真正的采集/下载
//      全程在用户本机跑（登录 Cookie 也只落本机），浏览器里做不了，所以这里只有 UI。
// 桌面端加/改平台时记得同步这份，两边靠人工对齐（网页端不引桌面端代码）。
import { Wrench, Network, Settings2 } from './icons/index.js'

export const DL_WEB_GROUPS = [
  {
    key: 'video', name: '短视频与内容平台', desc: '主页作品 / 分享链接 / 收藏点赞批量下载',
    tools: [
      { name: '抖音视频', desc: '用户主页 / 链接 / 推荐 / 点赞收藏', platform: 'douyin', color: 'rose' },
      { name: '快手视频', desc: '主页作品与分享链接下载', platform: 'kuaishou', color: 'amber' },
      { name: '小红书', desc: '博主笔记、图文/视频批量下载', platform: 'xhs', color: 'purple' },
      { name: 'B站视频', desc: 'UP主投稿、分P/番剧/收藏夹下载', platform: 'bilibili', color: 'blue' },
    ],
  },
  {
    key: 'account', name: '账号与登录 Cookie', desc: '各平台登录态：扫码或粘贴 Cookie，只存本机',
    tools: [
      { name: '抖音登录', desc: '扫码或粘贴 Cookie', platform: 'douyin', color: 'rose' },
      { name: '快手登录', desc: '扫码或粘贴 Cookie', platform: 'kuaishou', color: 'amber' },
      { name: '小红书登录', desc: '扫码或粘贴 Cookie', platform: 'xhs', color: 'purple' },
      { name: 'B站登录', desc: '官方二维码 / Cookie', platform: 'bilibili', color: 'indigo' },
    ],
  },
  {
    key: 'common', name: '公共服务', desc: '转码压缩、代理池、下载与抓取设置',
    tools: [
      { name: '视频转码', desc: '压缩 / 转格式 / 提取音频（硬件加速）', icon: Wrench, color: 'indigo' },
      { name: '代理设置', desc: '单代理 / 代理池 / 轮换调度', icon: Network, color: 'green' },
      { name: '系统设置', desc: '下载目录、防封、RSS 时间段等', icon: Settings2, color: 'amber' },
    ],
  },
]

export function downloadWorkbenchGroups(svip = false) {
  return DL_WEB_GROUPS.map(group => group.key !== 'video' || !svip ? group : {
    ...group, tools: [...group.tools,
      { name: '微信公众号', desc: '桌面端按公众号采集、离线归档文章；非网页视频解析', platform: 'wechat-mp', color: 'green' },
      { name: '微信视频号', desc: '桌面端账号管理、批量下载与导出', platform: 'wechat-channels', color: 'amber' },
    ],
  })
}
