import { request } from './client'

const JSON_HEADERS = { 'Content-Type': 'application/json' }

// 로그인과 로그인 상태 확인의 401 은 "세션 만료"가 아니므로 만료 처리(로그인 화면 이동)를 건너뛴다.
export function login(username, password) {
  return request('/v1/auth/login', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ username, password }),
    skipAuthRedirect: true,
  })
}

export function logout() {
  return request('/v1/auth/logout', { method: 'POST', skipAuthRedirect: true })
}

export function getMe() {
  return request('/v1/auth/me', { skipAuthRedirect: true })
}

export function changePassword(currentPassword, newPassword) {
  return request('/v1/auth/password', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
}
