import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import HomeView from '../views/HomeView.vue'

const DEFAULT_AFTER_LOGIN = '/chat'

/**
 * 로그인 뒤 돌아갈 곳을 검증한다. 같은 출처의 내부 경로만 허용해 오픈 리다이렉트를 막는다.
 * 허용하지 않으면 기본 화면(`/chat`)을 돌려준다.
 */
export function safeRedirect(value) {
  if (typeof value !== 'string' || value === '') return DEFAULT_AFTER_LOGIN
  if (!value.startsWith('/')) return DEFAULT_AFTER_LOGIN
  // `//host`, `/\host` 는 브라우저가 외부 주소로 해석한다. 스킴이 있는 값도 거부한다.
  if (value.startsWith('//') || value.startsWith('/\\') || value.includes('://')) {
    return DEFAULT_AFTER_LOGIN
  }
  // 제어 문자(줄바꿈, 널 등)가 들어 있으면 거부한다.
  for (const char of value) {
    if (char.charCodeAt(0) < 0x20) return DEFAULT_AFTER_LOGIN
  }
  // 로그인 화면으로 되돌아오는 순환을 막는다.
  if (value === '/login' || value.startsWith('/login?')) return DEFAULT_AFTER_LOGIN
  return value
}

const routes = [
  { path: '/', name: 'home', component: HomeView },
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { guestOnly: true },
  },
  {
    path: '/password',
    name: 'password',
    component: () => import('../views/PasswordView.vue'),
    meta: { requiresAuth: true, allowWhenMustChange: true },
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('../views/ChatView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('../views/SettingsView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/admin',
    name: 'admin',
    component: () => import('../views/AdminView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
  },
]

// 화면의 가드는 편의일 뿐이다. 보안 경계는 서버이며, 모든 API 가 인증과 권한을 다시 검사한다.
export async function authGuard(to) {
  const auth = useAuthStore()

  // 로그인 상태가 확정되기 전에는 어느 쪽으로도 보내지 않는다.
  if (auth.status === 'unknown') await auth.restore()

  const meta = to.meta
  const loggedIn = auth.status === 'authenticated'

  if (meta.requiresAuth && !loggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (loggedIn && auth.mustChangePassword && !meta.allowWhenMustChange && to.name !== 'home') {
    return { name: 'password' }
  }
  if (meta.requiresAdmin && !auth.isAdmin) {
    return { name: 'chat' }
  }
  if (meta.guestOnly && loggedIn) {
    return { name: auth.mustChangePassword ? 'password' : 'chat' }
  }
  return true
}

export function createAppRouter(history) {
  const router = createRouter({ history, routes })
  router.beforeEach(authGuard)
  return router
}

const router = createAppRouter(createWebHistory(import.meta.env.BASE_URL))

export default router
