import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import App from './App.vue'
import { installI18n } from './i18n/index.js'
import router from './router'
// 设计规范 token 与主题（放在 element-plus 之后以覆盖）
import './styles/tokens.css'
import './styles/theme.css'
import './styles/vivid.css'
import './styles/shell.css'
import './styles/site.css'
import './styles/workspace.css'
import './styles/cloud.css'

const app = createApp(App)
installI18n(app)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
// Keep prerendered public HTML visible until the URL locale and initial route are resolved.
router.isReady().then(() => app.mount('#app'))
