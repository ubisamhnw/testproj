import { request } from './client'

const JSON_HEADERS = { 'Content-Type': 'application/json' }

// 키가 비었거나 없으면 api_key 를 본문에 넣지 않는다.
// 서버는 생략된 키를 "같은 provider 와 주소로 저장된 내 키를 유지/사용"으로 해석한다.
function buildBody({ provider, model, apiKey, baseUrl }) {
  const body = { provider }
  if (model !== undefined) body.model = model
  if (apiKey) body.api_key = apiKey
  if (baseUrl) body.base_url = baseUrl
  return body
}

export function listProviders() {
  return request('/v1/llm/providers')
}

export function getSettings() {
  return request('/v1/llm/settings')
}

export function saveSettings({ provider, model, apiKey, baseUrl }) {
  return request('/v1/llm/settings', {
    method: 'PUT',
    headers: JSON_HEADERS,
    body: JSON.stringify(buildBody({ provider, model, apiKey, baseUrl })),
  })
}

export function deleteSettings() {
  return request('/v1/llm/settings', { method: 'DELETE' })
}

export function listModels({ provider, apiKey, baseUrl }) {
  return request('/v1/llm/models', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(buildBody({ provider, apiKey, baseUrl })),
  })
}
