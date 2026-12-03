import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import { getHealth } from '@/api/health'
import ApiStatus from '../ApiStatus.vue'

vi.mock('@/api/health', () => ({
  getHealth: vi.fn(),
}))

describe('ApiStatus', () => {
  beforeEach(() => {
    vi.mocked(getHealth).mockReset()
  })

  it('shows the loading state while waiting for the response', () => {
    vi.mocked(getHealth).mockReturnValue(new Promise(() => {}))

    const wrapper = mount(ApiStatus)

    expect(wrapper.find('[data-testid="api-status-loading"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="api-status-ok"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-status-error"]').exists()).toBe(false)
  })

  it('shows the ok state when the backend reports ok', async () => {
    vi.mocked(getHealth).mockResolvedValue({ status: 'ok' })

    const wrapper = mount(ApiStatus)
    await flushPromises()

    expect(wrapper.find('[data-testid="api-status-ok"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="api-status-loading"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-status-error"]').exists()).toBe(false)
  })

  it('shows the error state when the request fails', async () => {
    vi.mocked(getHealth).mockRejectedValue(new Error('Request failed: 502'))

    const wrapper = mount(ApiStatus)
    await flushPromises()

    expect(wrapper.find('[data-testid="api-status-error"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="api-status-loading"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="api-status-ok"]').exists()).toBe(false)
  })

  it('shows the error state when the backend reports a non-ok status', async () => {
    vi.mocked(getHealth).mockResolvedValue({ status: 'degraded' })

    const wrapper = mount(ApiStatus)
    await flushPromises()

    expect(wrapper.find('[data-testid="api-status-error"]').exists()).toBe(true)
  })
})
