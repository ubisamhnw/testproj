import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import * as authApi from '@/api/auth'
import { ApiError, setUnauthorizedHandler } from '@/api/client'
import { useAuthStore } from '../auth'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

vi.mock('@/api/client', async (importOriginal) => {
  const original = await importOriginal()
  return { ...original, setUnauthorizedHandler: vi.fn() }
})

const ALICE = { username: 'alice', role: 'user', must_change_password: false }
const ROOT = { username: 'root', role: 'admin', must_change_password: true }

function unauthorized() {
  return new ApiError(401, 'unauthorized', '로그인이 필요합니다.')
}

// jsdom 설정에 따라 브라우저 저장소가 없을 수 있어, 쓰기를 기록하는 가짜 저장소를 심는다.
function fakeStorage() {
  const data = new Map()
  return {
    setItem: vi.fn((key, value) => data.set(key, String(value))),
    getItem: vi.fn((key) => data.get(key) ?? null),
    removeItem: vi.fn((key) => data.delete(key)),
    clear: vi.fn(() => data.clear()),
    get length() {
      return data.size
    },
  }
}

describe('auth store', () => {
  let local
  let session

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    local = fakeStorage()
    session = fakeStorage()
    vi.stubGlobal('localStorage', local)
    vi.stubGlobal('sessionStorage', session)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('starts unknown', () => {
    const auth = useAuthStore()

    expect(auth.status).toBe('unknown')
    expect(auth.user).toBeNull()
  })

  describe('restore', () => {
    it('is authenticated on 200', async () => {
      authApi.getMe.mockResolvedValue(ALICE)
      const auth = useAuthStore()

      await auth.restore()

      expect(auth.status).toBe('authenticated')
      expect(auth.user).toEqual(ALICE)
    })

    it('is anonymous on 401', async () => {
      authApi.getMe.mockRejectedValue(unauthorized())
      const auth = useAuthStore()

      await auth.restore()

      expect(auth.status).toBe('anonymous')
      expect(auth.user).toBeNull()
      expect(auth.expiredNotice).toBe(false)
    })

    it('is an error state (not anonymous) on a network failure and recovers on retry', async () => {
      authApi.getMe.mockRejectedValueOnce(new TypeError('Failed to fetch'))
      const auth = useAuthStore()

      await auth.restore()

      expect(auth.status).toBe('error')

      authApi.getMe.mockResolvedValueOnce(ALICE)
      await auth.restore()

      expect(auth.status).toBe('authenticated')
    })

    it('is an error state on a 5xx as well', async () => {
      authApi.getMe.mockRejectedValue(new ApiError(502, null, 'Request failed: 502'))
      const auth = useAuthStore()

      await auth.restore()

      expect(auth.status).toBe('error')
    })

    it('shares one in-flight request between concurrent callers', async () => {
      authApi.getMe.mockResolvedValue(ALICE)
      const auth = useAuthStore()

      await Promise.all([auth.restore(), auth.restore()])

      expect(authApi.getMe).toHaveBeenCalledTimes(1)
    })
  })

  describe('login', () => {
    it('uses the login response as the user without another request', async () => {
      authApi.login.mockResolvedValue(ALICE)
      const auth = useAuthStore()

      await auth.login('alice', 'pw')

      expect(authApi.login).toHaveBeenCalledWith('alice', 'pw')
      expect(authApi.getMe).not.toHaveBeenCalled()
      expect(auth.status).toBe('authenticated')
      expect(auth.user).toEqual(ALICE)
    })

    it('keeps the user anonymous and does not turn on the expired notice on a failure', async () => {
      authApi.login.mockRejectedValue(new ApiError(401, 'invalid_credentials', '틀림'))
      const auth = useAuthStore()

      await expect(auth.login('alice', 'bad')).rejects.toMatchObject({ status: 401 })

      expect(auth.status).not.toBe('authenticated')
      expect(auth.expiredNotice).toBe(false)
    })

    it('clears the expired notice on a successful login', async () => {
      authApi.login.mockResolvedValue(ALICE)
      const auth = useAuthStore()
      auth.handleUnauthorized()

      await auth.login('alice', 'pw')

      expect(auth.expiredNotice).toBe(false)
    })
  })

  describe('logout', () => {
    it('clears the local state', async () => {
      authApi.login.mockResolvedValue(ALICE)
      authApi.logout.mockResolvedValue(null)
      const auth = useAuthStore()
      await auth.login('alice', 'pw')

      await auth.logout()

      expect(authApi.logout).toHaveBeenCalled()
      expect(auth.user).toBeNull()
      expect(auth.status).toBe('anonymous')
    })

    it('clears the local state even when the server call fails', async () => {
      authApi.login.mockResolvedValue(ALICE)
      authApi.logout.mockRejectedValue(new TypeError('Failed to fetch'))
      const auth = useAuthStore()
      await auth.login('alice', 'pw')

      await auth.logout()

      expect(auth.user).toBeNull()
      expect(auth.status).toBe('anonymous')
    })
  })

  describe('session expiry', () => {
    it('handleUnauthorized clears the user and turns on the expired notice', async () => {
      authApi.login.mockResolvedValue(ALICE)
      const auth = useAuthStore()
      await auth.login('alice', 'pw')

      auth.handleUnauthorized()

      expect(auth.user).toBeNull()
      expect(auth.status).toBe('anonymous')
      expect(auth.expiredNotice).toBe(true)
    })

    it('registers handleUnauthorized as the api 401 handler', () => {
      const auth = useAuthStore()

      auth.registerUnauthorizedHandler()

      const handler = vi.mocked(setUnauthorizedHandler).mock.calls.at(-1)[0]
      handler()
      expect(auth.status).toBe('anonymous')
      expect(auth.expiredNotice).toBe(true)
    })

    it('consumeExpiredNotice returns the flag once and clears it', () => {
      const auth = useAuthStore()
      auth.handleUnauthorized()

      expect(auth.consumeExpiredNotice()).toBe(true)
      expect(auth.consumeExpiredNotice()).toBe(false)
    })
  })

  describe('getters', () => {
    it('isAdmin and mustChangePassword', async () => {
      authApi.login.mockResolvedValue(ROOT)
      const auth = useAuthStore()
      expect(auth.isAdmin).toBe(false)
      expect(auth.mustChangePassword).toBe(false)

      await auth.login('root', 'pw')

      expect(auth.isAdmin).toBe(true)
      expect(auth.mustChangePassword).toBe(true)
    })

    it('a regular user is not an admin', async () => {
      authApi.login.mockResolvedValue(ALICE)
      const auth = useAuthStore()

      await auth.login('alice', 'pw')

      expect(auth.isAdmin).toBe(false)
    })
  })

  describe('password change', () => {
    it('re-reads /auth/me afterwards to follow the server state', async () => {
      authApi.login.mockResolvedValue(ROOT)
      authApi.changePassword.mockResolvedValue(null)
      authApi.getMe.mockResolvedValue({ ...ROOT, must_change_password: false })
      const auth = useAuthStore()
      await auth.login('root', 'pw')

      await auth.changePassword('old-pw', 'new-password')

      expect(authApi.changePassword).toHaveBeenCalledWith('old-pw', 'new-password')
      expect(authApi.getMe).toHaveBeenCalledTimes(1)
      expect(auth.mustChangePassword).toBe(false)
    })

    it('does not re-read /auth/me when the change fails', async () => {
      authApi.login.mockResolvedValue(ROOT)
      authApi.changePassword.mockRejectedValue(new ApiError(401, 'invalid_credentials', 'x'))
      const auth = useAuthStore()
      await auth.login('root', 'pw')

      await expect(auth.changePassword('bad', 'new-password')).rejects.toBeInstanceOf(ApiError)

      expect(authApi.getMe).not.toHaveBeenCalled()
      expect(auth.mustChangePassword).toBe(true)
    })
  })

  it('never writes to localStorage or sessionStorage', async () => {
    authApi.login.mockResolvedValue(ALICE)
    authApi.logout.mockResolvedValue(null)
    authApi.getMe.mockResolvedValue(ALICE)
    const auth = useAuthStore()

    await auth.restore()
    await auth.login('alice', 'pw-secret')
    await auth.logout()

    expect(local.setItem).not.toHaveBeenCalled()
    expect(session.setItem).not.toHaveBeenCalled()
    expect(local.length).toBe(0)
    expect(session.length).toBe(0)
  })
})
