import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as adminApi from '@/api/admin'
import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import AdminView from '../AdminView.vue'

vi.mock('@/api/admin', () => ({
  listUsers: vi.fn(),
  createUser: vi.fn(),
  setUserActive: vi.fn(),
  resetUserPassword: vi.fn(),
}))

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

const ROOT = { id: 1, username: 'root', role: 'admin', is_active: true, must_change_password: false }
const ALICE = { id: 2, username: 'alice', role: 'user', is_active: true, must_change_password: false }
const BOB = { id: 3, username: 'bob', role: 'user', is_active: false, must_change_password: true }

async function mountAdmin(users = [ROOT, ALICE, BOB]) {
  const pinia = createPinia()
  setActivePinia(pinia)
  authApi.login.mockResolvedValue({ username: 'root', role: 'admin', must_change_password: false })
  await useAuthStore().login('root', 'pw')
  adminApi.listUsers.mockResolvedValue(users)
  const wrapper = mount(AdminView, { global: { plugins: [pinia] } })
  await flushPromises()
  return wrapper
}

const $ = (wrapper, id) => wrapper.get(`[data-testid="${id}"]`)
const has = (wrapper, id) => wrapper.find(`[data-testid="${id}"]`).exists()

async function create(wrapper, { username = 'carol', password = 'temp-password', role = 'user' } = {}) {
  await $(wrapper, 'admin-new-username').setValue(username)
  await $(wrapper, 'admin-new-password').setValue(password)
  await $(wrapper, 'admin-new-role').setValue(role)
  await $(wrapper, 'admin-create-form').trigger('submit')
  await flushPromises()
}

describe('AdminView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('list', () => {
    it('reads the users when opened and shows the columns', async () => {
      const wrapper = await mountAdmin()

      expect(adminApi.listUsers).toHaveBeenCalledTimes(1)
      const alice = $(wrapper, 'admin-row-alice').text()
      expect(alice).toContain('alice')
      expect(alice).toMatch(/user|일반/)
      expect($(wrapper, 'admin-row-root').text()).toMatch(/admin|관리자/)
    })

    it('marks inactive accounts, password-change-required accounts and the own row', async () => {
      const wrapper = await mountAdmin()

      expect($(wrapper, 'admin-row-bob').classes()).toContain('inactive')
      expect($(wrapper, 'admin-row-bob').text()).toMatch(/비활성/)
      expect($(wrapper, 'admin-row-bob').text()).toMatch(/변경 필요/)
      expect($(wrapper, 'admin-row-alice').classes()).not.toContain('inactive')
      expect($(wrapper, 'admin-row-root').classes()).toContain('self')
    })

    it('shows a load error with a retry action', async () => {
      const pinia = createPinia()
      setActivePinia(pinia)
      adminApi.listUsers.mockRejectedValueOnce(new TypeError('Failed to fetch'))
      const wrapper = mount(AdminView, { global: { plugins: [pinia] } })
      await flushPromises()

      expect($(wrapper, 'admin-load-error').text()).toMatch(/불러오지 못/)

      adminApi.listUsers.mockResolvedValue([ROOT])
      await $(wrapper, 'admin-retry').trigger('click')
      await flushPromises()

      expect(has(wrapper, 'admin-load-error')).toBe(false)
      expect(has(wrapper, 'admin-row-root')).toBe(true)
    })

    it('says the user has no permission on 403', async () => {
      const pinia = createPinia()
      setActivePinia(pinia)
      adminApi.listUsers.mockRejectedValue(new ApiError(403, 'forbidden', '권한이 없습니다.'))
      const wrapper = mount(AdminView, { global: { plugins: [pinia] } })
      await flushPromises()

      expect($(wrapper, 'admin-load-error').text()).toMatch(/권한/)
    })

    it('does not interpret markup in a user name', async () => {
      const wrapper = await mountAdmin([
        ROOT,
        { ...ALICE, id: 9, username: '<script>x</script>' },
      ])

      expect(wrapper.text()).toContain('<script>x</script>')
      expect(wrapper.find('script').exists()).toBe(false)
    })
  })

  describe('create', () => {
    it('masks the temporary password input', async () => {
      const wrapper = await mountAdmin()

      expect($(wrapper, 'admin-new-password').attributes('type')).toBe('password')
    })

    it('creates the account, clears the inputs and re-reads the list', async () => {
      adminApi.createUser.mockResolvedValue({ id: 4, username: 'carol', role: 'user' })
      const wrapper = await mountAdmin()
      adminApi.listUsers.mockResolvedValue([ROOT, ALICE, BOB, { ...ALICE, id: 4, username: 'carol' }])

      await create(wrapper, { username: 'carol', password: 'temp-password-1', role: 'admin' })

      expect(adminApi.createUser).toHaveBeenCalledWith({
        username: 'carol',
        password: 'temp-password-1',
        role: 'admin',
      })
      expect(adminApi.listUsers).toHaveBeenCalledTimes(2)
      expect(has(wrapper, 'admin-row-carol')).toBe(true)
      expect($(wrapper, 'admin-new-username').element.value).toBe('')
      expect($(wrapper, 'admin-new-password').element.value).toBe('')
      expect($(wrapper, 'admin-message').text()).toMatch(/처음 로그인/)
      expect(wrapper.html()).not.toContain('temp-password-1')
    })

    it.each([
      ['an empty name', { username: '  ', password: 'temp-password' }],
      ['a password shorter than 8 characters', { username: 'carol', password: 'short' }],
    ])('sends nothing for %s', async (_name, fields) => {
      const wrapper = await mountAdmin()

      await create(wrapper, fields)

      expect(adminApi.createUser).not.toHaveBeenCalled()
      expect($(wrapper, 'admin-error').text()).toBeTruthy()
    })

    it('says the short password needs 8 or more characters', async () => {
      const wrapper = await mountAdmin()

      await create(wrapper, { username: 'carol', password: 'short' })

      expect($(wrapper, 'admin-error').text()).toMatch(/8자/)
    })

    it('409 says the id already exists and leaves the list alone', async () => {
      adminApi.createUser.mockRejectedValue(new ApiError(409, 'duplicate_username', '이미 있는 아이디입니다.'))
      const wrapper = await mountAdmin()

      await create(wrapper, { username: 'Alice' })

      expect($(wrapper, 'admin-error').text()).toMatch(/이미 있는 아이디/)
      expect(adminApi.listUsers).toHaveBeenCalledTimes(1)
    })

    it('422 shows the reason from the server', async () => {
      adminApi.createUser.mockRejectedValue(new ApiError(422, 'password_policy', '정책 위반(서버 사유)'))
      const wrapper = await mountAdmin()

      await create(wrapper, { username: 'carol', password: 'temp-password' })

      expect($(wrapper, 'admin-error').text()).toContain('정책 위반(서버 사유)')
    })

    it('clears the typed password even when the request fails', async () => {
      adminApi.createUser.mockRejectedValue(new TypeError('Failed to fetch'))
      const wrapper = await mountAdmin()

      await create(wrapper, { username: 'carol', password: 'temp-secret-77' })

      expect($(wrapper, 'admin-new-password').element.value).toBe('')
      expect(wrapper.html()).not.toContain('temp-secret-77')
    })
  })

  describe('deactivate and reactivate', () => {
    it('asks for confirmation first and sends nothing before it', async () => {
      const wrapper = await mountAdmin()

      await $(wrapper, 'admin-deactivate-alice').trigger('click')

      expect(has(wrapper, 'admin-deactivate-confirm-alice')).toBe(true)
      expect(adminApi.setUserActive).not.toHaveBeenCalled()
    })

    it('cancelling sends nothing', async () => {
      const wrapper = await mountAdmin()
      await $(wrapper, 'admin-deactivate-alice').trigger('click')

      await $(wrapper, 'admin-deactivate-cancel-alice').trigger('click')

      expect(has(wrapper, 'admin-deactivate-confirm-alice')).toBe(false)
      expect(adminApi.setUserActive).not.toHaveBeenCalled()
    })

    it('deactivates after confirmation and shows the account as inactive', async () => {
      adminApi.setUserActive.mockResolvedValue({ ...ALICE, is_active: false })
      const wrapper = await mountAdmin()
      await $(wrapper, 'admin-deactivate-alice').trigger('click')
      adminApi.listUsers.mockResolvedValue([ROOT, { ...ALICE, is_active: false }, BOB])

      await $(wrapper, 'admin-deactivate-confirm-alice').trigger('click')
      await flushPromises()

      expect(adminApi.setUserActive).toHaveBeenCalledWith(2, false)
      expect($(wrapper, 'admin-row-alice').classes()).toContain('inactive')
    })

    it('reactivates an inactive account without a confirmation step', async () => {
      adminApi.setUserActive.mockResolvedValue({ ...BOB, is_active: true })
      const wrapper = await mountAdmin()
      adminApi.listUsers.mockResolvedValue([ROOT, ALICE, { ...BOB, is_active: true }])

      await $(wrapper, 'admin-activate-bob').trigger('click')
      await flushPromises()

      expect(adminApi.setUserActive).toHaveBeenCalledWith(3, true)
      expect($(wrapper, 'admin-row-bob').classes()).not.toContain('inactive')
    })

    it('shows the reason on 409 and leaves the state unchanged', async () => {
      adminApi.setUserActive.mockRejectedValue(
        new ApiError(409, 'cannot_deactivate', '마지막 활성 관리자는 비활성화할 수 없습니다.'),
      )
      const wrapper = await mountAdmin()
      await $(wrapper, 'admin-deactivate-alice').trigger('click')

      await $(wrapper, 'admin-deactivate-confirm-alice').trigger('click')
      await flushPromises()

      expect($(wrapper, 'admin-error').text()).toContain('마지막 활성 관리자')
      expect($(wrapper, 'admin-row-alice').classes()).not.toContain('inactive')
    })

    it('offers no deactivation for the own row', async () => {
      const wrapper = await mountAdmin()

      expect(has(wrapper, 'admin-deactivate-root')).toBe(false)
    })

    it('treats the own row case-insensitively', async () => {
      const wrapper = await mountAdmin([{ ...ROOT, username: 'Root' }, ALICE])

      expect(has(wrapper, 'admin-deactivate-Root')).toBe(false)
    })
  })

  describe('reset password', () => {
    async function openReset(wrapper, name = 'alice') {
      await $(wrapper, `admin-reset-${name}`).trigger('click')
    }

    async function submitReset(wrapper, password, name = 'alice') {
      await $(wrapper, `admin-reset-password-${name}`).setValue(password)
      await $(wrapper, `admin-reset-form-${name}`).trigger('submit')
      await flushPromises()
    }

    it('masks the temporary password input', async () => {
      const wrapper = await mountAdmin()
      await openReset(wrapper)

      expect($(wrapper, 'admin-reset-password-alice').attributes('type')).toBe('password')
    })

    it('does not send a request for a password shorter than 8 characters', async () => {
      const wrapper = await mountAdmin()
      await openReset(wrapper)

      await submitReset(wrapper, 'short')

      expect(adminApi.resetUserPassword).not.toHaveBeenCalled()
      expect($(wrapper, 'admin-error').text()).toMatch(/8자/)
    })

    it('resets, clears the input, shows a notice and never shows the temporary password', async () => {
      adminApi.resetUserPassword.mockResolvedValue({ ...ALICE, must_change_password: true })
      const wrapper = await mountAdmin()
      await openReset(wrapper)
      adminApi.listUsers.mockResolvedValue([ROOT, { ...ALICE, must_change_password: true }, BOB])

      await submitReset(wrapper, 'temp-secret-reset')

      expect(adminApi.resetUserPassword).toHaveBeenCalledWith(2, 'temp-secret-reset')
      expect($(wrapper, 'admin-message').text()).toMatch(/초기화/)
      expect($(wrapper, 'admin-row-alice').text()).toMatch(/변경 필요/)
      expect(wrapper.html()).not.toContain('temp-secret-reset')
      expect(has(wrapper, 'admin-reset-form-alice')).toBe(false)
    })

    it('shows the server reason on 422 and clears the input', async () => {
      adminApi.resetUserPassword.mockRejectedValue(
        new ApiError(422, 'password_policy', '정책 위반(서버 사유)'),
      )
      const wrapper = await mountAdmin()
      await openReset(wrapper)

      await submitReset(wrapper, 'temp-secret-bad')

      expect($(wrapper, 'admin-error').text()).toContain('정책 위반(서버 사유)')
      expect(wrapper.html()).not.toContain('temp-secret-bad')
    })

    it('only one reset form is open at a time', async () => {
      const wrapper = await mountAdmin()

      await openReset(wrapper, 'alice')
      await openReset(wrapper, 'bob')

      expect(has(wrapper, 'admin-reset-form-alice')).toBe(false)
      expect(has(wrapper, 'admin-reset-form-bob')).toBe(true)
    })
  })

  it('has no delete action anywhere', async () => {
    const wrapper = await mountAdmin()

    expect(wrapper.text()).not.toMatch(/삭제/)
    expect(wrapper.findAll('[data-testid*="delete"]')).toHaveLength(0)
  })

  it('keeps passwords out of the browser storage', async () => {
    const setItem = vi.fn()
    vi.stubGlobal('localStorage', { setItem, getItem: vi.fn() })
    vi.stubGlobal('sessionStorage', { setItem, getItem: vi.fn() })
    adminApi.createUser.mockResolvedValue({ id: 4, username: 'carol', role: 'user' })
    const wrapper = await mountAdmin()

    await create(wrapper, { username: 'carol', password: 'temp-secret-store' })

    expect(setItem).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })
})
