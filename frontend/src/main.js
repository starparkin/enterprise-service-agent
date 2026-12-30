import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import './styles/base.css'

const app = createApp(App)

for (const [name, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, component)
}

app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })

// 刷新令牌失效时由 HTTP 层广播，这里统一回到登录页，避免在拦截器里循环依赖 router。
window.addEventListener('auth:expired', () => {
  if (router.currentRoute.value.name !== 'login') {
    router.replace({ name: 'login', query: { expired: '1' } })
  }
})

app.mount('#app')
