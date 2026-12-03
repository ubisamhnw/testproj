import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { createAppRouter, safeRedirect } from '../index'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

const ALICE = { username: 'alice', role: 'user', must_change_password: false }
const ADMIN = { username: 'root', role: 'admin', must_change_password: false }
const NEWBIE = { username: 'newbie', role: 'user', must_change_password: true }

function makeRouter() {
  return createAppRouter(createMemoryHistory())
}

async function visit(router, path) {
  await router.push(path)
  await router.isReady()
  return router.currentRoute.value
}

describe('router guard', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  function asAnonymous() {
    authApi.getMe.mockRejectedValue(new ApiError(401, 'unauthorized', 'x'))
  }

  function asUser(user) {
    authApi.getMe.mockResolvedValue(user)
  }

  it('waits for the login state to be confirmed before deciding', async () => {
    let resolveMe
    authApi.getMe.mockReturnValue(new Promise((resolve) => (resolveMe = resolve)))
    const router = makeRouter()

    const navigation = router.push('/chat')
    await Promise.resolve()
    expect(router.currentRoute.value.fullPath).not.toBe('/login')
    expect(router.currentRoute.value.fullPath).not.toBe('/chat')

    resolveMe(ALICE)
    await navigation

    expect(router.currentRoute.value.fullPath).toBe('/chat')
  })

  it('restores the state only once for several navigations', async () => {
    asUser(ALICE)
    const router = makeRouter()

    await visit(router, '/chat')
    await visit(router, '/settings')

    expect(authApi.getMe).toHaveBeenCalledTimes(1)
  })

  it.each(['/chat', '/settings', '/admin', '/password'])(
    'sends an anonymous user from %s to /login with a redirect',
    async (path) => {
      asAnonymous()
      const router = makeRouter()

      const route = await visit(router, path)

      expect(route.name).toBe('login')
      expect(route.query.redirect).toBe(path)
    },
  )

  it('lets an anonymous user see the home page', async () => {
    asAnonymous()

    const route = await visit(makeRouter(), '/')

    expect(route.name).toBe('home')
  })

  it('lets an anonymous user see the login page', async () => {
    asAnonymous()

    const route = await visit(makeRouter(), '/login')

    expect(route.name).toBe('login')
  })

  it('sends a regular user from /admin to /chat', async () => {
    asUser(ALICE)

    const route = await visit(makeRouter(), '/admin')

    expect(route.name).toBe('chat')
  })

  it('lets an admin open /admin', async () => {
    asUser(ADMIN)

    const route = await visit(makeRouter(), '/admin')

    expect(route.name).toBe('admin')
  })

  it('sends a logged-in user from /login to /chat', async () => {
    asUser(ALICE)

    const route = await visit(makeRouter(), '/login')

    expect(route.name).toBe('chat')
  })

  it.each(['/chat', '/settings', '/admin'])(
    'sends a must-change-password user from %s to /password',
    async (path) => {
      asUser({ ...NEWBIE, role: path === '/admin' ? 'admin' : 'user' })

      const route = await visit(makeRouter(), path)

      expect(route.name).toBe('password')
    },
  )

  it('lets a must-change-password user open /password and the home page', async () => {
    asUser(NEWBIE)
    const router = makeRouter()

    expect((await visit(router, '/password')).name).toBe('password')
    expect((await visit(router, '/')).name).toBe('home')
  })

  it('lets a user who changed the password go elsewhere', async () => {
    authApi.getMe.mockResolvedValueOnce(NEWBIE).mockResolvedValue(ALICE)
    authApi.changePassword.mockResolvedValue(null)
    const router = makeRouter()
    await visit(router, '/chat')
    expect(router.currentRoute.value.name).toBe('password')

    await useAuthStore().changePassword('old-pw', 'new-password')
    const route = await visit(router, '/settings')

    expect(route.name).toBe('settings')
  })

  it('treats a failing restore as a recoverable error, not as anonymous', async () => {
    authApi.getMe.mockRejectedValue(new TypeError('Failed to fetch'))
    const router = makeRouter()

    const route = await visit(router, '/chat')

    expect(route.name).toBe('login')
    expect(useAuthStore().status).toBe('error')
  })
})

describe('safeRedirect', () => {
  it.each([
    ['/settings', '/settings'],
    ['/chat?x=1', '/chat?x=1'],
    ['/admin', '/admin'],
  ])('allows the internal path %s', (input, expected) => {
    expect(safeRedirect(input)).toBe(expected)
  })

  it.each([
    '//evil.example',
    '/\\evil.example',
    'http://evil.example',
    'https://evil.example/chat',
    'javascript:alert(1)',
    'chat',
    '',
    null,
    undefined,
    ['/chat'],
    '/login',
  ])('falls back to /chat for %j', (input) => {
    expect(safeRedirect(input)).toBe('/chat')
  })
})
