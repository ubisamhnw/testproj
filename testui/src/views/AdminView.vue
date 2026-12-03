<script setup>
import { computed, onMounted, ref } from 'vue'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const MIN_LENGTH = 8

const auth = useAuthStore()

const users = ref([])
const loading = ref(true)
const loadError = ref('')

const error = ref('')
const message = ref('')

const newUsername = ref('')
const newPassword = ref('')
const newRole = ref('user')
const creating = ref(false)

// 행 단위 동작은 한 번에 하나만 입력 상태가 된다.
const confirmingDeactivate = ref(null)
const resetting = ref(null)
const resetPassword = ref('')

const ownName = computed(() => (auth.user?.username ?? '').toLowerCase())

function isSelf(user) {
  return user.username.toLowerCase() === ownName.value
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    users.value = await adminApi.listUsers()
  } catch (failure) {
    loadError.value =
      failure instanceof ApiError && failure.status === 403
        ? '계정을 관리할 권한이 없습니다.'
        : '계정 목록을 불러오지 못했습니다. 서버에 연결할 수 있는지 확인해 주세요.'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function messageFor(failure) {
  if (failure instanceof ApiError) {
    if (failure.status === 409 || failure.status === 422) {
      // 서버가 정한 사유 문구(비밀번호를 되풀이하지 않는다).
      return failure.message
    }
    if (failure.status === 403) return '권한이 없습니다.'
    return '요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.'
  }
  return '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
}

function resetNotices() {
  error.value = ''
  message.value = ''
}

async function createUser() {
  if (creating.value) return
  resetNotices()

  const username = newUsername.value.trim()
  if (!username) {
    error.value = '아이디를 입력해 주세요.'
    return
  }
  if (newPassword.value.length < MIN_LENGTH) {
    error.value = `임시 비밀번호는 ${MIN_LENGTH}자 이상이어야 합니다.`
    return
  }

  creating.value = true
  try {
    await adminApi.createUser({
      username,
      password: newPassword.value,
      role: newRole.value,
    })
    newUsername.value = ''
    message.value = '계정을 만들었습니다. 이 계정은 처음 로그인할 때 비밀번호를 바꿔야 합니다.'
    await load()
  } catch (failure) {
    error.value = failure instanceof ApiError && failure.status === 409
      ? '이미 있는 아이디입니다.'
      : messageFor(failure)
  } finally {
    // 성공이든 실패든 임시 비밀번호는 화면에 남기지 않는다.
    newPassword.value = ''
    creating.value = false
  }
}

async function setActive(user, active) {
  resetNotices()
  try {
    await adminApi.setUserActive(user.id, active)
    await load()
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    confirmingDeactivate.value = null
  }
}

function openReset(user) {
  resetNotices()
  confirmingDeactivate.value = null
  resetPassword.value = ''
  resetting.value = user.username
}

function closeReset() {
  resetting.value = null
  resetPassword.value = ''
}

async function submitReset(user) {
  resetNotices()
  if (resetPassword.value.length < MIN_LENGTH) {
    error.value = `임시 비밀번호는 ${MIN_LENGTH}자 이상이어야 합니다.`
    return
  }

  try {
    await adminApi.resetUserPassword(user.id, resetPassword.value)
    message.value = '비밀번호를 초기화했습니다. 이 계정은 다음 로그인 때 비밀번호를 바꿔야 합니다.'
    await load()
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    closeReset()
  }
}
</script>

<template>
  <main class="admin-view">
    <h2>계정 관리</h2>

    <p v-if="loading" role="status">불러오는 중...</p>

    <div v-else-if="loadError" class="load-error" data-testid="admin-load-error">
      <p>{{ loadError }}</p>
      <button type="button" data-testid="admin-retry" @click="load">다시 시도</button>
    </div>

    <template v-else>
      <p v-if="error" class="error" role="alert" data-testid="admin-error">{{ error }}</p>
      <p v-if="message" class="success" role="status" data-testid="admin-message">{{ message }}</p>

      <form class="create" data-testid="admin-create-form" @submit.prevent="createUser">
        <h3>계정 만들기</h3>
        <label>
          아이디
          <input v-model="newUsername" type="text" autocomplete="off" data-testid="admin-new-username" />
        </label>
        <label>
          임시 비밀번호 ({{ MIN_LENGTH }}자 이상)
          <input
            v-model="newPassword"
            type="password"
            autocomplete="new-password"
            data-testid="admin-new-password"
          />
        </label>
        <label>
          역할
          <select v-model="newRole" data-testid="admin-new-role">
            <option value="user">일반 사용자</option>
            <option value="admin">관리자</option>
          </select>
        </label>
        <button type="submit" :disabled="creating" data-testid="admin-create">만들기</button>
      </form>

      <table>
        <thead>
          <tr>
            <th>아이디</th>
            <th>역할</th>
            <th>상태</th>
            <th>비밀번호</th>
            <th>동작</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="user in users" :key="user.id">
            <tr
              :class="{ inactive: !user.is_active, self: isSelf(user) }"
              :data-testid="`admin-row-${user.username}`"
            >
              <td>{{ user.username }}<span v-if="isSelf(user)"> (나)</span></td>
              <td>{{ user.role === 'admin' ? '관리자' : '일반 사용자' }}</td>
              <td>{{ user.is_active ? '활성' : '비활성' }}</td>
              <td>{{ user.must_change_password ? '변경 필요' : '-' }}</td>
              <td class="actions">
                <template v-if="!isSelf(user)">
                  <button
                    v-if="user.is_active && confirmingDeactivate !== user.username"
                    type="button"
                    :data-testid="`admin-deactivate-${user.username}`"
                    @click="confirmingDeactivate = user.username"
                  >
                    비활성화
                  </button>
                  <span v-else-if="user.is_active" class="confirm" role="alertdialog">
                    비활성화하면 로그인할 수 없고 진행 중인 세션도 끝납니다.
                    <button
                      type="button"
                      :data-testid="`admin-deactivate-confirm-${user.username}`"
                      @click="setActive(user, false)"
                    >
                      비활성화
                    </button>
                    <button
                      type="button"
                      :data-testid="`admin-deactivate-cancel-${user.username}`"
                      @click="confirmingDeactivate = null"
                    >
                      취소
                    </button>
                  </span>
                  <button
                    v-else
                    type="button"
                    :data-testid="`admin-activate-${user.username}`"
                    @click="setActive(user, true)"
                  >
                    재활성화
                  </button>
                </template>
                <button
                  type="button"
                  :data-testid="`admin-reset-${user.username}`"
                  @click="openReset(user)"
                >
                  비밀번호 초기화
                </button>
              </td>
            </tr>
            <tr v-if="resetting === user.username">
              <td colspan="5">
                <form
                  class="reset"
                  :data-testid="`admin-reset-form-${user.username}`"
                  @submit.prevent="submitReset(user)"
                >
                  <label>
                    새 임시 비밀번호 ({{ MIN_LENGTH }}자 이상)
                    <input
                      v-model="resetPassword"
                      type="password"
                      autocomplete="new-password"
                      :data-testid="`admin-reset-password-${user.username}`"
                    />
                  </label>
                  <button type="submit">초기화</button>
                  <button type="button" @click="closeReset">취소</button>
                </form>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </template>
  </main>
</template>

<style scoped>
.create,
.reset {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 0.6rem;
  margin-bottom: 1rem;
}

.create h3 {
  flex-basis: 100%;
  margin: 0;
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
  padding: 0.35rem 0.6rem;
  font: inherit;
}

button {
  cursor: pointer;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th,
td {
  padding: 0.4rem 0.6rem;
  border-bottom: 1px solid var(--color-border);
  text-align: left;
}

tr.inactive td {
  color: var(--color-text-soft, #888);
  text-decoration: line-through;
}

tr.inactive .actions {
  text-decoration: none;
}

tr.self td:first-child {
  font-weight: 600;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.error {
  color: #c0392b;
}

.success {
  color: #1e8449;
}
</style>
