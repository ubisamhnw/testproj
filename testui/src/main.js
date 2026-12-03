import './assets/main.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'

const app = createApp(App)

const pinia = createPinia()
app.use(pinia)

// 보호된 API 가 401 을 돌려주면(세션 만료) 로그인 상태를 지우고 로그인 화면으로 보낸다.
const auth = useAuthStore(pinia)
auth.registerUnauthorizedHandler()
auth.$onAction(({ name, after }) => {
  if (name === 'handleUnauthorized') {
    after(() => {
      if (router.currentRoute.value.name !== 'login') {
        router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
      }
    })
  }
})

app.use(router)

app.mount('#app')
