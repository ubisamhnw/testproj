import { request } from './client'

const JSON_HEADERS = { 'Content-Type': 'application/json' }

export function listUsers() {
  return request('/v1/admin/users')
}

export function createUser({ username, password, role }) {
  return request('/v1/admin/users', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ username, password, role }),
  })
}

export function setUserActive(userId, active) {
  return request(`/v1/admin/users/${encodeURIComponent(userId)}/active`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ active }),
  })
}

export function resetUserPassword(userId, password) {
  return request(`/v1/admin/users/${encodeURIComponent(userId)}/password`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ password }),
  })
}
