import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { createAppRouter } from '@/router'
import App from '../App.vue'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

const ALICE = { username: 'alice', role: 'user', must_change_password: false }
const ADMIN = { username: 'root', role: 'admin', must_change_password: false }
const NEWBIE = { username: 'newbie', role: 'user', must_change_password: true }

async function mountApp(user, path = '/') {
  const pinia = createPinia()
  setActivePinia(pinia)
  if (user) authApi.getMe.mockResolvedValue(user)
  else authApi.getMe.mockRejectedValue(new ApiError(401, 'unauthorized', 'x'))
  const router = createAppRouter(createMemoryHistory())
  await router.push(path)
  await router.isReady()
  const wrapper = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { wrapper, router }
}

function nav(wrapper) {
  return wrapper.get('nav')
}

function has(wrapper, testid) {
  return wrapper.find(`[data-testid="${testid}"]`).exists()
}

describe('App navigation', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows only home and login when logged out', async () => {
    const { wrapper } = await mountApp(null)

    expect(has(wrapper, 'nav-home')).toBe(true)
    expect(has(wrapper, 'nav-login')).toBe(true)
    for (const id of ['nav-chat', 'nav-settings', 'nav-admin', 'nav-password', 'nav-logout']) {
      expect(has(wrapper, id)).toBe(false)
    }
    expect(has(wrapper, 'nav-user')).toBe(false)
  })

  it('shows chat, settings, user name, password change and logout for a regular user', async () => {
    const { wrapper } = await mountApp(ALICE)

    for (const id of ['nav-home', 'nav-chat', 'nav-settings', 'nav-password', 'nav-logout']) {
      expect(has(wrapper, id)).toBe(true)
    }
    expect(wrapper.get('[data-testid="nav-user"]').text()).toContain('alice')
    expect(has(wrapper, 'nav-admin')).toBe(false)
    expect(has(wrapper, 'nav-login')).toBe(false)
  })

  it('shows the admin link only for an admin', async () => {
    const { wrapper } = await mountApp(ADMIN)

    expect(has(wrapper, 'nav-admin')).toBe(true)
    expect(has(wrapper, 'nav-chat')).toBe(true)
  })

  it('only offers password change and logout while the password must be changed', async () => {
    const { wrapper } = await mountApp(NEWBIE, '/password')

    expect(has(wrapper, 'nav-password')).toBe(true)
    expect(has(wrapper, 'nav-logout')).toBe(true)
    for (const id of ['nav-chat', 'nav-settings', 'nav-admin']) {
      expect(has(wrapper, id)).toBe(false)
    }
  })

  it('logs out through the server and goes to /login', async () => {
    authApi.logout.mockResolvedValue(null)
    const { wrapper, router } = await mountApp(ALICE)

    await wrapper.get('[data-testid="nav-logout"]').trigger('click')
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('login'))

    expect(authApi.logout).toHaveBeenCalledTimes(1)
    await flushPromises()
    expect(has(wrapper, 'nav-logout')).toBe(false)
    expect(has(wrapper, 'nav-login')).toBe(true)
  })

  it('still logs out locally and goes to /login when the server call fails', async () => {
    authApi.logout.mockRejectedValue(new TypeError('Failed to fetch'))
    const { wrapper, router } = await mountApp(ALICE)

    await wrapper.get('[data-testid="nav-logout"]').trigger('click')
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('login'))

    await flushPromises()
    expect(has(wrapper, 'nav-logout')).toBe(false)
  })

  it('can log out while the password must be changed', async () => {
    authApi.logout.mockResolvedValue(null)
    const { wrapper, router } = await mountApp(NEWBIE, '/password')

    await wrapper.get('[data-testid="nav-logout"]').trigger('click')
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('login'))
  })

  it('does not interpret markup in the user name', async () => {
    const { wrapper } = await mountApp({ ...ALICE, username: '<b>x</b>' })

    const user = wrapper.get('[data-testid="nav-user"]')
    expect(user.text()).toContain('<b>x</b>')
    expect(user.find('b').exists()).toBe(false)
  })

  it('asks the server for the login state once on start', async () => {
    await mountApp(ALICE)

    expect(authApi.getMe).toHaveBeenCalledTimes(1)
  })

  it('renders a nav element', async () => {
    const { wrapper } = await mountApp(null)

    expect(nav(wrapper).exists()).toBe(true)
  })
})
