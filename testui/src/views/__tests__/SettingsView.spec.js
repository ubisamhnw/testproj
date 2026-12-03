import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import * as llmApi from '@/api/llm'
import SettingsView from '../SettingsView.vue'

vi.mock('@/api/llm', () => ({
  listProviders: vi.fn(),
  getSettings: vi.fn(),
  saveSettings: vi.fn(),
  deleteSettings: vi.fn(),
  listModels: vi.fn(),
}))

const PROVIDERS = [
  { id: 'fake', display_name: 'Fake', api_key: 'none', base_url: 'none', base_url_hint: null },
  { id: 'openai', display_name: 'OpenAI', api_key: 'required', base_url: 'fixed', base_url_hint: null },
  { id: 'openrouter', display_name: 'OpenRouter', api_key: 'required', base_url: 'fixed', base_url_hint: null },
  {
    id: 'custom',
    display_name: '사설 호환 서버',
    api_key: 'optional',
    base_url: 'required',
    base_url_hint: '예: http://10.1.2.3:11434/v1. 서버의 localhost 와 사용자 PC 의 localhost 는 다릅니다.',
  },
]

const NO_SETTINGS = {
  configured: false,
  provider: null,
  model: null,
  base_url: null,
  api_key_set: false,
  api_key_masked: null,
  updated_at: null,
}

const OPENAI_SAVED = {
  configured: true,
  provider: 'openai',
  model: 'gpt-4o-mini',
  base_url: null,
  api_key_set: true,
  api_key_masked: '********1234',
  updated_at: 1,
}

async function mountSettings({ settings = NO_SETTINGS, providers = PROVIDERS } = {}) {
  setActivePinia(createPinia())
  llmApi.listProviders.mockResolvedValue(providers)
  llmApi.getSettings.mockResolvedValue(settings)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div />' } }],
  })
  const wrapper = mount(SettingsView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

const $ = (wrapper, id) => wrapper.get(`[data-testid="${id}"]`)
const has = (wrapper, id) => wrapper.find(`[data-testid="${id}"]`).exists()

async function choose(wrapper, providerId) {
  await $(wrapper, 'settings-provider').setValue(providerId)
  await flushPromises()
}

async function save(wrapper) {
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

describe('SettingsView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('loading', () => {
    it('reads the providers and the current settings when opened', async () => {
      await mountSettings()

      expect(llmApi.listProviders).toHaveBeenCalledTimes(1)
      expect(llmApi.getSettings).toHaveBeenCalledTimes(1)
    })

    it('shows the saved provider, model and the masked key, never the key', async () => {
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })

      const current = $(wrapper, 'settings-current').text()
      expect(current).toContain('OpenAI')
      expect(current).toContain('gpt-4o-mini')
      expect(current).toContain('********1234')
      expect($(wrapper, 'settings-provider').element.value).toBe('openai')
      expect($(wrapper, 'settings-api-key').element.value).toBe('')
    })

    it('says the server default LLM is used when nothing is saved', async () => {
      const wrapper = await mountSettings()

      expect($(wrapper, 'settings-current').text()).toMatch(/서버 기본/)
    })

    it('shows a load error with a retry action and does not crash', async () => {
      setActivePinia(createPinia())
      llmApi.listProviders.mockRejectedValue(new TypeError('Failed to fetch'))
      llmApi.getSettings.mockRejectedValue(new TypeError('Failed to fetch'))
      const wrapper = mount(SettingsView)
      await flushPromises()

      expect($(wrapper, 'settings-load-error').text()).toMatch(/불러오지 못/)

      llmApi.listProviders.mockResolvedValue(PROVIDERS)
      llmApi.getSettings.mockResolvedValue(NO_SETTINGS)
      await $(wrapper, 'settings-retry').trigger('click')
      await flushPromises()

      expect(has(wrapper, 'settings-load-error')).toBe(false)
      expect(has(wrapper, 'settings-provider')).toBe(true)
    })
  })

  describe('inputs follow the server-declared requirements', () => {
    it('offers every provider the server returned, including an unknown new one', async () => {
      const wrapper = await mountSettings({
        providers: [
          ...PROVIDERS,
          { id: 'brand-new', display_name: '새 서비스', api_key: 'required', base_url: 'none', base_url_hint: null },
        ],
      })

      const options = $(wrapper, 'settings-provider')
        .findAll('option')
        .map((o) => o.attributes('value'))
      expect(options).toContain('brand-new')

      await choose(wrapper, 'brand-new')
      expect(has(wrapper, 'settings-api-key')).toBe(true)
      expect(has(wrapper, 'settings-base-url')).toBe(false)
    })

    it('required key and no address input for a fixed-address provider', async () => {
      const wrapper = await mountSettings()

      await choose(wrapper, 'openai')

      expect(has(wrapper, 'settings-api-key')).toBe(true)
      expect(has(wrapper, 'settings-key-optional')).toBe(false)
      expect(has(wrapper, 'settings-base-url')).toBe(false)
    })

    it('address input, hint and optional key for a provider that needs an address', async () => {
      const wrapper = await mountSettings()

      await choose(wrapper, 'custom')

      expect(has(wrapper, 'settings-base-url')).toBe(true)
      expect($(wrapper, 'settings-base-url-hint').text()).toContain('localhost')
      expect(has(wrapper, 'settings-api-key')).toBe(true)
      expect(has(wrapper, 'settings-key-optional')).toBe(true)
    })

    it('hides both the key and the address for a provider that needs neither', async () => {
      const wrapper = await mountSettings()

      await choose(wrapper, 'fake')

      expect(has(wrapper, 'settings-api-key')).toBe(false)
      expect(has(wrapper, 'settings-base-url')).toBe(false)
    })

    it('masks the key input and disables autofill saving', async () => {
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')

      const input = $(wrapper, 'settings-api-key')
      expect(input.attributes('type')).toBe('password')
      expect(input.attributes('autocomplete')).toBe('new-password')
    })
  })

  describe('model list', () => {
    it('loads the remote models and offers them, without sending an empty key', async () => {
      llmApi.listModels.mockResolvedValue({
        models: ['llama3:8b', 'qwen2.5'],
        source: 'remote',
        remote_error: false,
        auth_failed: false,
      })
      const wrapper = await mountSettings()
      await choose(wrapper, 'custom')
      await $(wrapper, 'settings-base-url').setValue('http://10.1.2.3:11434/v1')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect(llmApi.listModels).toHaveBeenCalledWith({
        provider: 'custom',
        apiKey: '',
        baseUrl: 'http://10.1.2.3:11434/v1',
      })
      const options = wrapper.findAll('[data-testid="settings-model-options"] option')
      expect(options.map((o) => o.attributes('value'))).toEqual(['llama3:8b', 'qwen2.5'])
    })

    it('says the list is not from the live server when it is static', async () => {
      llmApi.listModels.mockResolvedValue({
        models: ['gpt-4o-mini'],
        source: 'static',
        remote_error: true,
        auth_failed: false,
      })
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-1')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect($(wrapper, 'settings-models-notice').text()).toMatch(/가져오지 못|기본 목록/)
    })

    it('asks for a manual model name when the remote list is empty', async () => {
      llmApi.listModels.mockResolvedValue({
        models: [],
        source: 'remote',
        remote_error: true,
        auth_failed: false,
      })
      const wrapper = await mountSettings()
      await choose(wrapper, 'custom')
      await $(wrapper, 'settings-base-url').setValue('http://10.1.2.3:11434/v1')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect($(wrapper, 'settings-models-notice').text()).toMatch(/직접 입력/)
      expect(has(wrapper, 'settings-model')).toBe(true)
    })

    it('asks to check the key when the server reports it was rejected', async () => {
      llmApi.listModels.mockResolvedValue({
        models: ['gpt-4o-mini'],
        source: 'static',
        remote_error: false,
        auth_failed: true,
      })
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-wrong')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect($(wrapper, 'settings-models-notice').text()).toMatch(/키/)
    })

    it('omits the key when the input is empty so the saved key is used', async () => {
      llmApi.listModels.mockResolvedValue({
        models: ['gpt-4o-mini'],
        source: 'remote',
        remote_error: false,
        auth_failed: false,
      })
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect(llmApi.listModels.mock.calls[0][0].apiKey).toBe('')
    })

    it('clears the key input after the request, success or failure', async () => {
      llmApi.listModels.mockRejectedValue(new TypeError('Failed to fetch'))
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-secret-models')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect($(wrapper, 'settings-api-key').element.value).toBe('')
      expect(wrapper.html()).not.toContain('sk-secret-models')
    })

    it('does not request models when a required address is missing', async () => {
      const wrapper = await mountSettings()
      await choose(wrapper, 'custom')

      await $(wrapper, 'settings-load-models').trigger('click')
      await flushPromises()

      expect(llmApi.listModels).not.toHaveBeenCalled()
      expect($(wrapper, 'settings-error').text()).toMatch(/주소/)
    })
  })

  describe('saving', () => {
    it('saves a model name that is not in the list', async () => {
      llmApi.saveSettings.mockResolvedValue(OPENAI_SAVED)
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-new-key-1234')
      await $(wrapper, 'settings-model').setValue('my-own-model')

      await save(wrapper)

      expect(llmApi.saveSettings).toHaveBeenCalledWith({
        provider: 'openai',
        model: 'my-own-model',
        apiKey: 'sk-new-key-1234',
        baseUrl: '',
      })
    })

    it.each([
      ['a required key', 'openai', { model: 'm' }],
      ['a model name', 'fake', {}],
      ['a required address', 'custom', { model: 'm' }],
    ])('does not send the request without %s', async (_name, providerId, fields) => {
      const wrapper = await mountSettings()
      await choose(wrapper, providerId)
      if (fields.model) await $(wrapper, 'settings-model').setValue(fields.model)

      await save(wrapper)

      expect(llmApi.saveSettings).not.toHaveBeenCalled()
      expect(has(wrapper, 'settings-error')).toBe(true)
    })

    it('keeps the saved key when only the model changes (no api_key in the request)', async () => {
      llmApi.saveSettings.mockResolvedValue({ ...OPENAI_SAVED, model: 'gpt-4.1' })
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })
      await $(wrapper, 'settings-model').setValue('gpt-4.1')

      await save(wrapper)

      expect(llmApi.saveSettings).toHaveBeenCalledTimes(1)
      expect(llmApi.saveSettings.mock.calls[0][0].apiKey).toBe('')
    })

    it('asks for the key again when the provider changes and the key is empty (server 422)', async () => {
      llmApi.saveSettings.mockRejectedValue(
        new ApiError(422, 'invalid_llm_settings', 'openrouter 에는 api_key 가 필요합니다.'),
      )
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })
      await choose(wrapper, 'openrouter')
      await $(wrapper, 'settings-model').setValue('openai/gpt-4o-mini')

      await save(wrapper)

      expect(llmApi.saveSettings).not.toHaveBeenCalled()
      expect($(wrapper, 'settings-error').text()).toMatch(/키/)
      // 기존 설정 표시는 그대로다.
      expect($(wrapper, 'settings-current').text()).toContain('********1234')
    })

    it('shows the reason from the server on 422 without repeating the address', async () => {
      llmApi.saveSettings.mockRejectedValue(
        new ApiError(422, 'invalid_llm_settings', 'base_url 을 사용할 수 없습니다: 사용할 수 없는 종류의 주소입니다.'),
      )
      const wrapper = await mountSettings()
      await choose(wrapper, 'custom')
      await $(wrapper, 'settings-base-url').setValue('http://169.254.169.254/')
      await $(wrapper, 'settings-model').setValue('m')

      await save(wrapper)

      const error = $(wrapper, 'settings-error').text()
      expect(error).toContain('사용할 수 없는 종류의 주소')
      expect(error).not.toContain('169.254.169.254')
    })

    it('on success: confirms, clears the key input and refreshes the masked setting', async () => {
      llmApi.saveSettings.mockResolvedValue(OPENAI_SAVED)
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-secret-9999')
      await $(wrapper, 'settings-model').setValue('gpt-4o-mini')

      await save(wrapper)

      expect($(wrapper, 'settings-saved').text()).toMatch(/저장/)
      expect($(wrapper, 'settings-api-key').element.value).toBe('')
      expect($(wrapper, 'settings-current').text()).toContain('********1234')
      expect(wrapper.html()).not.toContain('sk-secret-9999')
    })

    it('never shows the typed key in an error message', async () => {
      llmApi.saveSettings.mockRejectedValue(new TypeError('Failed to fetch'))
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-secret-err-1')
      await $(wrapper, 'settings-model').setValue('m')

      await save(wrapper)

      expect($(wrapper, 'settings-error').text()).not.toContain('sk-secret-err-1')
      expect(wrapper.html()).not.toContain('sk-secret-err-1')
      expect($(wrapper, 'settings-api-key').element.value).toBe('')
    })

    it('keeps the key out of the browser storage', async () => {
      const setItem = vi.fn()
      vi.stubGlobal('localStorage', { setItem, getItem: vi.fn() })
      vi.stubGlobal('sessionStorage', { setItem, getItem: vi.fn() })
      llmApi.saveSettings.mockResolvedValue(OPENAI_SAVED)
      const wrapper = await mountSettings()
      await choose(wrapper, 'openai')
      await $(wrapper, 'settings-api-key').setValue('sk-secret-store')
      await $(wrapper, 'settings-model').setValue('m')

      await save(wrapper)

      expect(setItem).not.toHaveBeenCalled()
      vi.unstubAllGlobals()
    })
  })

  describe('deleting', () => {
    it('asks for confirmation first and sends nothing before it', async () => {
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })

      await $(wrapper, 'settings-delete').trigger('click')

      expect(has(wrapper, 'settings-delete-confirm')).toBe(true)
      expect(llmApi.deleteSettings).not.toHaveBeenCalled()
    })

    it('cancelling sends nothing', async () => {
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })
      await $(wrapper, 'settings-delete').trigger('click')

      await $(wrapper, 'settings-delete-cancel').trigger('click')

      expect(has(wrapper, 'settings-delete-confirm')).toBe(false)
      expect(llmApi.deleteSettings).not.toHaveBeenCalled()
    })

    it('after confirming it deletes and shows that the server default is used again', async () => {
      llmApi.deleteSettings.mockResolvedValue(null)
      const wrapper = await mountSettings({ settings: OPENAI_SAVED })
      await $(wrapper, 'settings-delete').trigger('click')

      await $(wrapper, 'settings-delete-confirm').trigger('click')
      await flushPromises()

      expect(llmApi.deleteSettings).toHaveBeenCalledTimes(1)
      expect($(wrapper, 'settings-current').text()).toMatch(/서버 기본/)
    })

    it('has no delete action when nothing is saved', async () => {
      const wrapper = await mountSettings()

      expect(has(wrapper, 'settings-delete')).toBe(false)
    })
  })

  it('does not interpret markup from the server in model names or addresses', async () => {
    llmApi.listModels.mockResolvedValue({
      models: ['<img src=x onerror=alert(1)>'],
      source: 'remote',
      remote_error: false,
      auth_failed: false,
    })
    const wrapper = await mountSettings({
      settings: { ...OPENAI_SAVED, model: '<b>bold</b>' },
    })

    await $(wrapper, 'settings-load-models').trigger('click')
    await flushPromises()

    expect($(wrapper, 'settings-current').text()).toContain('<b>bold</b>')
    expect(wrapper.find('b').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
  })
})
