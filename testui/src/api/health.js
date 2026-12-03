import { request } from './client'

export function getHealth() {
  return request('/v1/health')
}
