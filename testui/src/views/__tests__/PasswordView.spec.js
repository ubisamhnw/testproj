import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { createAppRouter } from '@/router'
import { useAuthStore } from '@/stores/auth'
import PasswordView from '../PasswordView.vue'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

const NEWBIE = { username: 'newbie', role: 'user', must_change_password: true }
const ALICE = { username: 'alice', role: 'user', must_change_password: false }

async function mountPassword(user) {
  const pinia = createPinia()
  setActivePinia(pinia)
  authApi.getMe.mockResolvedValue(user)
  const router = createAppRouter(createMemoryHistory())
  await router.push('/password')
  await router.isReady()
  const wrapper = mount(PasswordView, { global: { plugins: [pinia, router] } })
  return { wrapper, router, auth: useAuthStore() }
}

async function fill(wrapper, current, next, confirm) {
  await wrapper.get('[data-testid="password-current"]').setValue(current)
  await wrapper.get('[data-testid="password-new"]').setValue(next)
  await wrapper.get('[data-testid="password-confirm"]').setValue(confirm)
}

// 성공 뒤 이동은 지연 로딩 화면을 불러오는 동안 비동기로 진행되므로 이동 완료를 조건으로 기다린다.
async function submit(wrapper, { router, navigates = false } = {}) {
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

describe('PasswordView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('has current, new and confirm inputs and all of them are masked', async () => {
    const { wrapper } = await mountPassword(ALICE)

    for (const id of ['password-current', 'password-new', 'password-confirm']) {
      expect(wrapper.get(`[data-testid="${id}"]`).attributes('type')).toBe('password')
    }
  })

  it('does not send a request when the confirmation differs', async () => {
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, 'old-password', 'new-password-1', 'new-password-2')

    await submit(wrapper)

    expect(authApi.changePassword).not.toHaveBeenCalled()
    expect(wrapper.get('[data-testid="password-error"]').text()).toMatch(/일치/)
  })

  it('does not send a request when the new password is shorter than 8 characters', async () => {
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, 'old-password', 'short', 'short')

    await submit(wrapper)

    expect(authApi.changePassword).not.toHaveBeenCalled()
    expect(wrapper.get('[data-testid="password-error"]').text()).toMatch(/8자/)
  })

  it('does not send a request when the current password is empty', async () => {
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, '', 'new-password-1', 'new-password-1')

    await submit(wrapper)

    expect(authApi.changePassword).not.toHaveBeenCalled()
    expect(wrapper.get('[data-testid="password-error"]').text()).toMatch(/현재/)
  })

  it('says the current password is wrong on 401 and clears the inputs', async () => {
    authApi.changePassword.mockRejectedValue(new ApiError(401, 'invalid_credentials', '서버'))
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, 'wrong-password', 'new-password-1', 'new-password-1')

    await submit(wrapper)

    expect(wrapper.get('[data-testid="password-error"]').text()).toMatch(/현재 비밀번호/)
    for (const id of ['password-current', 'password-new', 'password-confirm']) {
      expect(wrapper.get(`[data-testid="${id}"]`).element.value).toBe('')
    }
  })

  it('shows the reason from the server on 422 and clears the inputs', async () => {
    authApi.changePassword.mockRejectedValue(
      new ApiError(422, 'password_policy', '새 비밀번호는 8자 이상이어야 합니다(서버).'),
    )
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, 'old-password', 'new-password-1', 'new-password-1')

    await submit(wrapper)

    expect(wrapper.get('[data-testid="password-error"]').text()).toContain('(서버)')
    expect(wrapper.get('[data-testid="password-new"]').element.value).toBe('')
  })

  it('shows a connection message on a network error', async () => {
    authApi.changePassword.mockRejectedValue(new TypeError('Failed to fetch'))
    const { wrapper } = await mountPassword(ALICE)
    await fill(wrapper, 'old-password', 'new-password-1', 'new-password-1')

    await submit(wrapper)

    expect(wrapper.get('[data-testid="password-error"]').text()).toMatch(/연결/)
  })

  it('goes to /chat after a forced change and lifts the restriction', async () => {
    authApi.changePassword.mockResolvedValue(null)
    const { wrapper, router, auth } = await mountPassword(NEWBIE)
    authApi.getMe.mockResolvedValue(ALICE)
    await fill(wrapper, 'temp-password', 'new-password-1', 'new-password-1')

    await submit(wrapper, { router, navigates: true })

    expect(authApi.changePassword).toHaveBeenCalledWith('temp-password', 'new-password-1')
    expect(auth.mustChangePassword).toBe(false)
    expect(router.currentRoute.value.name).toBe('chat')
  })

  it('stays and shows a success notice after a voluntary change', async () => {
    authApi.changePassword.mockResolvedValue(null)
    const { wrapper, router } = await mountPassword(ALICE)
    await fill(wrapper, 'old-password', 'new-password-1', 'new-password-1')

    await submit(wrapper)

    expect(wrapper.get('[data-testid="password-success"]').text()).toMatch(/변경/)
    expect(router.currentRoute.value.name).toBe('password')
  })

  it('does not leave the passwords in the DOM, the URL or the storage', async () => {
    const setItem = vi.fn()
    vi.stubGlobal('localStorage', { setItem, getItem: vi.fn() })
    vi.stubGlobal('sessionStorage', { setItem, getItem: vi.fn() })
    authApi.changePassword.mockResolvedValue(null)
    const { wrapper, router } = await mountPassword(ALICE)
    await fill(wrapper, 'old-secret-A', 'new-secret-B1', 'new-secret-B1')

    await submit(wrapper)

    for (const id of ['password-current', 'password-new', 'password-confirm']) {
      expect(wrapper.get(`[data-testid="${id}"]`).element.value).toBe('')
    }
    const html = wrapper.html()
    expect(html).not.toContain('old-secret-A')
    expect(html).not.toContain('new-secret-B1')
    expect(router.currentRoute.value.fullPath).not.toContain('secret')
    expect(setItem).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('shows a notice that the password must be changed when the account is forced', async () => {
    const { wrapper } = await mountPassword(NEWBIE)

    expect(wrapper.find('[data-testid="password-forced"]').exists()).toBe(true)
  })

  it('has no forced notice for a voluntary change', async () => {
    const { wrapper } = await mountPassword(ALICE)

    expect(wrapper.find('[data-testid="password-forced"]').exists()).toBe(false)
  })
})
