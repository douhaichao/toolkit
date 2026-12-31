import { Home, Folders, DownloadCloud, ScanText, UserSound, Image, Send, MessageSquare } from './icons/index.js'
import { navigation, activeModule } from './shared/navigation.mjs'
const icons = {home:Home,projects:Folders,materials:DownloadCloud,insights:ScanText,human:UserSound,ai:Image,publish:Send,engagement:MessageSquare}
// 深色工作台图标栏（参照 vidu.cn）放不下全名：栏内只显示短标签，全名与说明放在悬停提示和 aria-label
const shortLabels = {home:'工作台',projects:'作品',materials:'下载转文本',insights:'视频理解',human:'数字人',ai:'AI 创作',publish:'发布',engagement:'互动'}
// 只列出现有页面；功能授权仍由原页面和服务端判断。受限平台不进入全局导航。
const shortcuts = {
 materials: [
  {path:'/console/download',label:'视频下载',description:'粘贴分享链接，保存视频素材'},
  {path:'/console/transcribe',label:'视频转文本',description:'从链接或本地视频提取口播文案'},
  {path:'/console/dl',label:'按平台采集',description:'查看桌面客户端的平台能力与操作指引'},
  {path:'/console/tasks',label:'采集任务',description:'查看进度、历史记录和采集结果'},
 ],
 insights: [{path:'/console/ai/video-insights',label:'视频理解与提示词',description:'提取对白、生成提示词与镜头参考'}],
 human: [
  {path:'/console/ai/digital-human',label:'数字人合成',description:'先看平台样片，再准备文案、声音和形象'},
  {path:'/console/ai/voice-library',label:'我的音色库',description:'上传、试听并管理专属音色'},
 ],
 ai: [
  {path:'/console/ai/text-to-video',label:'文生视频',description:'用文字描述创作视频'},
  {path:'/console/ai/image-to-video',label:'图生视频',description:'让参考图片动起来'},
  {path:'/console/ai/text-to-image',label:'文生图',description:'描述主体、风格和构图'},
  {path:'/console/ai/image-edit',label:'图像编辑',description:'根据指令调整参考图片'},
  {path:'/console/ai/image-process',label:'产品图处理',description:'处理商品图并辅助准备文案'},
  {path:'/console/ai/video-extend',label:'视频延长',description:'为已有视频续写后续画面'},
  {path:'/console/ai/video-upscale',label:'视频超清',description:'增强视频画质与清晰度'},
  {path:'/console/ai/video-watermark',label:'视频去水印',description:'框选要处理的字幕或图标区域'},
  {path:'/console/ai/media-tools',label:'视频工具箱',description:'转竖屏、字幕提取与音视频处理'},
  {path:'/console/ai/title-topics',label:'标题与选题',description:'从内容生成标题和选题建议'},
 ],
 publish: [{path:'/console/publish',label:'发布操作指引',description:'网页查看步骤，发布在桌面客户端执行'}],
 engagement: [{path:'/console/engagement',label:'账号互动指引',description:'了解账号准备与客户端互动流程'}],
}
export const activeWebModule = path => path.split(/[?#]/)[0].replace(/\/$/, '') === '/console/ai/voice-library' ? 'human' : activeModule('web', path)
export function webMenus() {
 const menus = []; let group = ''
 for (const item of navigation('web')) {
  if (item.group !== group) { group = item.group; menus.push({heading:group}) }
  menus.push({...item,title:item.label,short:shortLabels[item.id] || item.label,icon:icons[item.id],children:shortcuts[item.id] || []})
 }
 return menus
}
