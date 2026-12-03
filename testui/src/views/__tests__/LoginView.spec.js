import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { createAppRouter } from '@/router'
import { useAuthStore } from '@/stores/auth'
import LoginView from '../LoginView.vue'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

const ALICE = { username: 'alice', role: 'user', must_change_password: false }
const NEWBIE = { username: 'newbie', role: 'user', must_change_password: true }

async function mountLogin(path = '/login') {
  const pinia = createPinia()
  setActivePinia(pinia)
  authApi.getMe.mockRejectedValue(new ApiError(401, 'unauthorized', 'x'))
  const router = createAppRouter(createMemoryHistory())
  await router.push(path)
  await router.isReady()
  const wrapper = mount(LoginView, { global: { plugins: [pinia, router] } })
  return { wrapper, router, auth: useAuthStore() }
}

// 로그인 후 이동은 지연 로딩되는 화면을 불러오는 동안 비동기로 진행된다. 고정 시간을 기다리지 않고,
// 이동이 시작되면 그 이동이 끝날 때까지 기다린다(마지막 이동의 afterEach).
async function submit(wrapper, username, password, { router, navigates = true } = {}) {
  await wrapper.get('[data-testid="login-username"]').setValue(username)
  await wrapper.get('[data-testid="login-password"]').setValue(password)

  const navigated = navigates
    ? new Promise((resolve) => {
        const stop = router.afterEach(() => {
          stop()
          resolve()
        })
      })
    : null

  await wrapper.get('form').trigger('submit')
  await flushPromises()
  if (navigated) await navigated
  await flushPromises()
}

describe('LoginView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('has username and password inputs and a submit button; the password is masked', async () => {
    const { wrapper } = await mountLogin()

    expect(wrapper.find('[data-testid="login-username"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="login-password"]').attributes('type')).toBe('password')
    expect(wrapper.get('[data-testid="login-submit"]').exists()).toBe(true)
  })

  it('does not send a request when a field is empty and asks for input', async () => {
    const { wrapper } = await mountLogin()

    await submit(wrapper, '', 'pw', { navigates: false })
    await submit(wrapper, 'alice', '', { navigates: false })

    expect(authApi.login).not.toHaveBeenCalled()
    expect(wrapper.get('[data-testid="login-error"]').text()).toMatch(/입력/)
  })

  it('goes to /chat after a successful login', async () => {
    authApi.login.mockResolvedValue(ALICE)
    const { wrapper, router } = await mountLogin()

    await submit(wrapper, 'alice', 'pw', { router })

    expect(authApi.login).toHaveBeenCalledWith('alice', 'pw')
    expect(router.currentRoute.value.name).toBe('chat')
  })

  it('goes back to the page the user wanted (redirect query)', async () => {
    authApi.login.mockResolvedValue(ALICE)
    const { wrapper, router } = await mountLogin('/login?redirect=/settings')

    await submit(wrapper, 'alice', 'pw', { router })

    expect(router.currentRoute.value.name).toBe('settings')
  })

  it('ignores an unsafe redirect', async () => {
    authApi.login.mockResolvedValue(ALICE)
    const { wrapper, router } = await mountLogin('/login?redirect=//evil.example')

    await submit(wrapper, 'alice', 'pw', { router })

    expect(router.currentRoute.value.fullPath).toBe('/chat')
  })

  it('goes to /password when the account must change the password', async () => {
    authApi.login.mockResolvedValue(NEWBIE)
    const { wrapper, router } = await mountLogin('/login?redirect=/settings')

    await submit(wrapper, 'newbie', 'temp-password', { router })

    expect(router.currentRoute.value.name).toBe('password')
  })

  it('shows one message for a wrong id and a wrong password, and clears the password', async () => {
    authApi.login.mockRejectedValue(new ApiError(401, 'invalid_credentials', '서버 문구'))
    const { wrapper } = await mountLogin()

    await submit(wrapper, 'no-such-user', 'pw-1', { navigates: false })
    const unknownUser = wrapper.get('[data-testid="login-error"]').text()
    await submit(wrapper, 'alice', 'pw-2', { navigates: false })
    const wrongPassword = wrapper.get('[data-testid="login-error"]').text()

    expect(unknownUser).toBe(wrongPassword)
    expect(unknownUser).toMatch(/아이디 또는 비밀번호/)
    expect(wrapper.get('[data-testid="login-password"]').element.value).toBe('')
  })

  it('shows a lock message on 429', async () => {
    authApi.login.mockRejectedValue(new ApiError(429, 'account_locked', 'x'))
    const { wrapper } = await mountLogin()

    await submit(wrapper, 'alice', 'pw', { navigates: false })

    expect(wrapper.get('[data-testid="login-error"]').text()).toMatch(/잠시 후/)
    expect(wrapper.get('[data-testid="login-password"]').element.value).toBe('')
  })

  it('shows a connection message on a network error and stays usable', async () => {
    authApi.login.mockRejectedValue(new TypeError('Failed to fetch'))
    const { wrapper } = await mountLogin()

    await submit(wrapper, 'alice', 'pw', { navigates: false })

    expect(wrapper.get('[data-testid="login-error"]').text()).toMatch(/연결/)
    expect(wrapper.get('[data-testid="login-submit"]').attributes('disabled')).toBeUndefined()
  })

  it('shows the expired-session notice once and then clears it', async () => {
    const { wrapper, auth } = await mountLogin()
    auth.handleUnauthorized()
    await flushPromises()
    wrapper.unmount()

    const { wrapper: again } = await mountLogin()
    expect(again.find('[data-testid="login-expired"]').exists()).toBe(false)
  })

  it('shows the expired notice on first render when it is on', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    authApi.getMe.mockRejectedValue(new ApiError(401, 'unauthorized', 'x'))
    const router = createAppRouter(createMemoryHistory())
    await router.push('/login')
    await router.isReady()
    useAuthStore().handleUnauthorized()

    const wrapper = mount(LoginView, { global: { plugins: [pinia, router] } })

    expect(wrapper.get('[data-testid="login-expired"]').text()).toMatch(/만료/)
    expect(useAuthStore().expiredNotice).toBe(false)
  })

  it('does not treat the 401 of a login attempt as an expired session', async () => {
    authApi.login.mockRejectedValue(new ApiError(401, 'invalid_credentials', 'x'))
    const { wrapper } = await mountLogin()

    await submit(wrapper, 'alice', 'bad', { navigates: false })

    expect(wrapper.find('[data-testid="login-expired"]').exists()).toBe(false)
  })

  it('shows a retry hint when the server could not be reached while restoring', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    authApi.getMe.mockRejectedValue(new TypeError('Failed to fetch'))
    const router = createAppRouter(createMemoryHistory())
    await router.push('/chat')
    await router.isReady()

    const wrapper = mount(LoginView, { global: { plugins: [pinia, router] } })

    expect(wrapper.get('[data-testid="login-connection"]').text()).toMatch(/연결/)
  })

  it('keeps the password out of the URL and the browser storage', async () => {
    authApi.login.mockResolvedValue(ALICE)
    const setItem = vi.fn()
    vi.stubGlobal('localStorage', { setItem, getItem: vi.fn() })
    vi.stubGlobal('sessionStorage', { setItem, getItem: vi.fn() })
    const { wrapper, router } = await mountLogin()

    await submit(wrapper, 'alice', 'pw-very-secret', { router })

    expect(router.currentRoute.value.fullPath).not.toContain('pw-very-secret')
    expect(setItem).not.toHaveBeenCalled()
    expect(wrapper.html()).not.toContain('pw-very-secret')
    vi.unstubAllGlobals()
  })
})
