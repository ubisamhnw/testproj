import { defineStore } from 'pinia'

import * as authApi from '@/api/auth'
import { ApiError, setUnauthorizedHandler } from '@/api/client'

// 사용자 정보는 메모리에만 둔다. 세션 식별자는 서버가 HttpOnly 쿠키로 관리하므로
// JavaScript 가 접근하지 못하고, 새로고침 뒤 복원은 GET /auth/me 가 한다.
// localStorage, sessionStorage 에는 아무것도 쓰지 않는다.

let restoring = null

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    // 'unknown' | 'authenticated' | 'anonymous' | 'error'
    status: 'unknown',
    expiredNotice: false,
  }),

  getters: {
    isAuthenticated: (state) => state.status === 'authenticated',
    isAdmin: (state) => state.user?.role === 'admin',
    mustChangePassword: (state) => Boolean(state.user?.must_change_password),
  },

  actions: {
    // 앱 시작 때 로그인 상태를 확인한다. 동시에 여러 번 불려도 요청은 하나다.
    restore() {
      if (restoring) return restoring

      restoring = (async () => {
        try {
          this.user = await authApi.getMe()
          this.status = 'authenticated'
        } catch (error) {
          if (error instanceof ApiError && error.status === 401) {
            this.user = null
            this.status = 'anonymous'
          } else {
            // 서버가 잠시 안 닿는 것을 "로그인 안 됨"으로 단정하지 않는다.
            this.user = null
            this.status = 'error'
          }
        } finally {
          restoring = null
        }
      })()

      return restoring
    },

    async login(username, password) {
      // 로그인 응답은 GET /auth/me 와 같은 형태라 그대로 쓴다.
      this.user = await authApi.login(username, password)
      this.status = 'authenticated'
      this.expiredNotice = false
    },

    async logout() {
      try {
        await authApi.logout()
      } catch {
        // 서버 호출이 실패해도 화면은 로그아웃 상태로 정리한다.
      } finally {
        this.user = null
        this.status = 'anonymous'
        this.expiredNotice = false
      }
    },

    async changePassword(currentPassword, newPassword) {
      await authApi.changePassword(currentPassword, newPassword)
      // 서버의 must_change_password 상태를 그대로 따른다.
      this.user = await authApi.getMe()
    },

    handleUnauthorized() {
      this.user = null
      this.status = 'anonymous'
      this.expiredNotice = true
    },

    registerUnauthorizedHandler() {
      setUnauthorizedHandler(() => this.handleUnauthorized())
    },

    consumeExpiredNotice() {
      const shown = this.expiredNotice
      this.expiredNotice = false
      return shown
    },
  },
})
