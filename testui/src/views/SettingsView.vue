<script setup>
import { computed, onMounted, ref } from 'vue'

import { ApiError } from '@/api/client'
import * as llmApi from '@/api/llm'
import { describeProvider } from '@/lib/providers'

const providers = ref([])
const current = ref(null)
const loading = ref(true)
const loadError = ref(false)

const providerId = ref('')
const apiKey = ref('')
const baseUrl = ref('')
const model = ref('')

const models = ref([])
const modelsNotice = ref('')
const loadingModels = ref(false)

const error = ref('')
const saved = ref('')
const saving = ref(false)
const confirmingDelete = ref(false)

const selected = computed(() => providers.value.find((p) => p.id === providerId.value) ?? null)
const requirement = computed(() => describeProvider(selected.value))
const keyOptional = computed(() => requirement.value.showKey && !requirement.value.keyRequired)

function providerName(id) {
  return providers.value.find((p) => p.id === id)?.display_name ?? id
}

// 저장된 키를 그대로 쓸 수 있는가: 같은 provider 이고(주소가 필요한 provider 면 주소도 같고) 키가 저장되어 있다.
// 서버가 최종 판정한다. 이 판정은 불필요한 요청과 혼란스러운 안내를 줄이는 용도다.
const canKeepSavedKey = computed(() => {
  const saved = current.value
  if (!saved?.configured || !saved.api_key_set) return false
  if (saved.provider !== providerId.value) return false
  if (requirement.value.showBaseUrl) return (saved.base_url ?? '') === baseUrl.value.trim()
  return true
})

function applyCurrent(settings) {
  current.value = settings
  if (settings?.configured) {
    providerId.value = settings.provider
    model.value = settings.model ?? ''
    baseUrl.value = settings.base_url ?? ''
  }
}

async function load() {
  loading.value = true
  loadError.value = false
  try {
    const [providerList, settings] = await Promise.all([
      llmApi.listProviders(),
      llmApi.getSettings(),
    ])
    providers.value = providerList
    applyCurrent(settings)
    if (!providerId.value && providerList.length) providerId.value = providerList[0].id
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(load)

function onProviderChange() {
  // provider 가 바뀌면 이전 provider 의 입력과 불러온 목록은 의미가 없다.
  apiKey.value = ''
  models.value = []
  modelsNotice.value = ''
  error.value = ''
  saved.value = ''
  if (providerId.value !== current.value?.provider) baseUrl.value = ''
}

function messageFor(failure) {
  if (failure instanceof ApiError) {
    // 서버 문구는 입력한 키와 주소를 되풀이하지 않는 고정 문구다.
    if (failure.status === 422 && failure.message) return failure.message
    if (failure.status === 403) return '권한이 없습니다.'
    return '요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.'
  }
  return '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
}

function validate({ needModel }) {
  if (requirement.value.baseUrlRequired && !baseUrl.value.trim()) {
    return '서버 주소를 입력해 주세요.'
  }
  if (needModel && !model.value.trim()) return '모델 이름을 입력하거나 선택해 주세요.'
  if (requirement.value.keyRequired && !apiKey.value && !canKeepSavedKey.value) {
    return 'API 키를 입력해 주세요. 제공자나 주소를 바꾸면 키를 다시 입력해야 합니다.'
  }
  return ''
}

async function loadModels() {
  error.value = ''
  saved.value = ''
  const problem = validate({ needModel: false })
  if (problem) {
    error.value = problem
    return
  }

  loadingModels.value = true
  modelsNotice.value = ''
  try {
    const result = await llmApi.listModels({
      provider: providerId.value,
      apiKey: apiKey.value,
      baseUrl: baseUrl.value.trim(),
    })
    models.value = result.models ?? []

    if (result.auth_failed) {
      modelsNotice.value = 'API 키가 거부되었습니다. 키를 확인해 주세요.'
    } else if (result.remote_error && models.value.length === 0) {
      modelsNotice.value =
        '모델 목록을 가져오지 못했습니다. 주소와 서버 상태를 확인하고 모델 이름을 직접 입력해 주세요.'
    } else if (result.remote_error || result.source === 'static') {
      modelsNotice.value =
        '서버에서 목록을 가져오지 못해 기본 목록을 보여 줍니다. 목록에 없는 모델은 직접 입력할 수 있습니다.'
    }
  } catch (failure) {
    models.value = []
    error.value = messageFor(failure)
  } finally {
    // 요청이 끝나면(성공이든 실패든) 입력한 키를 화면에서 지운다.
    apiKey.value = ''
    loadingModels.value = false
  }
}

async function submit() {
  if (saving.value) return
  error.value = ''
  saved.value = ''

  const problem = validate({ needModel: true })
  if (problem) {
    error.value = problem
    return
  }

  saving.value = true
  try {
    const result = await llmApi.saveSettings({
      provider: providerId.value,
      model: model.value.trim(),
      apiKey: apiKey.value,
      baseUrl: baseUrl.value.trim(),
    })
    applyCurrent(result)
    saved.value = '설정을 저장했습니다. 다음 질문부터 적용됩니다.'
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    apiKey.value = ''
    saving.value = false
  }
}

async function removeSettings() {
  error.value = ''
  saved.value = ''
  try {
    await llmApi.deleteSettings()
    current.value = { configured: false }
    model.value = ''
    baseUrl.value = ''
    models.value = []
    modelsNotice.value = ''
    saved.value = '설정을 삭제했습니다. 서버 기본 LLM을 사용합니다.'
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    confirmingDelete.value = false
  }
}
</script>

<template>
  <main class="settings-view">
    <h2>LLM 설정</h2>

    <p v-if="loading" role="status">불러오는 중...</p>

    <div v-else-if="loadError" class="load-error" data-testid="settings-load-error">
      <p>설정을 불러오지 못했습니다. 서버에 연결할 수 있는지 확인해 주세요.</p>
      <button type="button" data-testid="settings-retry" @click="load">다시 시도</button>
    </div>

    <template v-else>
      <section class="current" data-testid="settings-current">
        <h3>현재 설정</h3>
        <p v-if="!current?.configured">저장된 설정이 없어 서버 기본 LLM을 사용합니다.</p>
        <dl v-else>
          <dt>제공자</dt>
          <dd>{{ providerName(current.provider) }}</dd>
          <dt>모델</dt>
          <dd>{{ current.model }}</dd>
          <template v-if="current.base_url">
            <dt>주소</dt>
            <dd>{{ current.base_url }}</dd>
          </template>
          <dt>API 키</dt>
          <dd>{{ current.api_key_set ? current.api_key_masked : '설정 안 함' }}</dd>
        </dl>
        <template v-if="current?.configured">
          <button
            v-if="!confirmingDelete"
            type="button"
            data-testid="settings-delete"
            @click="confirmingDelete = true"
          >
            설정 삭제
          </button>
          <span v-else class="confirm" role="alertdialog">
            삭제하면 서버 기본 LLM을 사용합니다. 삭제할까요?
            <button type="button" data-testid="settings-delete-confirm" @click="removeSettings">
              삭제
            </button>
            <button type="button" data-testid="settings-delete-cancel" @click="confirmingDelete = false">
              취소
            </button>
          </span>
        </template>
      </section>

      <form @submit.prevent="submit">
        <h3>1. 제공자</h3>
        <select
          v-model="providerId"
          data-testid="settings-provider"
          aria-label="제공자"
          @change="onProviderChange"
        >
          <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.display_name }}</option>
        </select>

        <template v-if="requirement.showKey || requirement.showBaseUrl">
          <h3>2. 키와 주소</h3>

          <label v-if="requirement.showBaseUrl">
            서버 주소
            <input
              v-model="baseUrl"
              type="text"
              name="base-url"
              autocomplete="off"
              data-testid="settings-base-url"
            />
            <small v-if="requirement.baseUrlHint" data-testid="settings-base-url-hint">
              {{ requirement.baseUrlHint }}
            </small>
          </label>

          <label v-if="requirement.showKey">
            API 키
            <small v-if="keyOptional" data-testid="settings-key-optional">
              (선택: 사설 서버가 키를 요구하지 않으면 비워 두세요)
            </small>
            <small v-else-if="canKeepSavedKey">(비워 두면 저장된 키를 유지합니다)</small>
            <input
              v-model="apiKey"
              type="password"
              name="api-key"
              autocomplete="new-password"
              data-testid="settings-api-key"
            />
          </label>
        </template>

        <h3>3. 모델</h3>
        <button
          type="button"
          :disabled="loadingModels"
          data-testid="settings-load-models"
          @click="loadModels"
        >
          모델 불러오기
        </button>
        <p v-if="modelsNotice" class="notice" role="status" data-testid="settings-models-notice">
          {{ modelsNotice }}
        </p>
        <label>
          모델 이름 (목록에서 고르거나 직접 입력)
          <input
            v-model="model"
            type="text"
            name="model"
            list="settings-model-options"
            autocomplete="off"
            data-testid="settings-model"
          />
        </label>
        <datalist id="settings-model-options" data-testid="settings-model-options">
          <option v-for="name in models" :key="name" :value="name"></option>
        </datalist>

        <p v-if="error" class="error" role="alert" data-testid="settings-error">{{ error }}</p>
        <p v-if="saved" class="success" role="status" data-testid="settings-saved">{{ saved }}</p>

        <button type="submit" :disabled="saving" data-testid="settings-save">저장</button>
      </form>
    </template>
  </main>
</template>

<style scoped>
.settings-view {
  max-width: 560px;
}

form,
.current {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  margin-bottom: 1.5rem;
}

h3 {
  margin: 0.5rem 0 0;
  font-size: 1rem;
}

label {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

input,
select,
button {
  padding: 0.4rem 0.6rem;
  font: inherit;
}

button {
  cursor: pointer;
  align-self: flex-start;
}

dl {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 0.25rem 1rem;
  margin: 0;
}

dd {
  margin: 0;
  word-break: break-all;
}

.notice {
  margin: 0;
  padding: 0.5rem 0.75rem;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--color-background-soft);
}

.error {
  margin: 0;
  color: #c0392b;
}

.success {
  margin: 0;
  color: #1e8449;
}
</style>
