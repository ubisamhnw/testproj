<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const MIN_LENGTH = 8

const auth = useAuthStore()
const router = useRouter()

const current = ref('')
const next = ref('')
const confirm = ref('')
const error = ref('')
const success = ref('')
const submitting = ref(false)

function clearInputs() {
  current.value = ''
  next.value = ''
  confirm.value = ''
}

function messageFor(failure) {
  if (failure instanceof ApiError) {
    if (failure.status === 401) return '현재 비밀번호가 올바르지 않습니다.'
    // 정책 위반은 서버가 사유를 준다(입력한 비밀번호를 되풀이하지 않는 문구).
    if (failure.status === 422 && failure.code === 'password_policy') return failure.message
    return '비밀번호를 변경하는 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.'
  }
  return '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
}

function validate() {
  if (!current.value) return '현재 비밀번호를 입력해 주세요.'
  if (next.value.length < MIN_LENGTH) return `새 비밀번호는 ${MIN_LENGTH}자 이상이어야 합니다.`
  if (next.value !== confirm.value) return '새 비밀번호와 확인이 일치하지 않습니다.'
  return ''
}

async function submit() {
  if (submitting.value) return
  error.value = ''
  success.value = ''

  const problem = validate()
  if (problem) {
    error.value = problem
    return
  }

  const wasForced = auth.mustChangePassword
  submitting.value = true
  try {
    await auth.changePassword(current.value, next.value)
    if (wasForced) {
      await router.push({ name: 'chat' })
    } else {
      success.value = '비밀번호를 변경했습니다.'
    }
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    // 성공이든 실패든 입력한 비밀번호는 화면에 남기지 않는다.
    clearInputs()
    submitting.value = false
  }
}
</script>

<template>
  <main class="password-view">
    <h2>비밀번호 변경</h2>

    <p v-if="auth.mustChangePassword" class="notice" role="status" data-testid="password-forced">
      임시 비밀번호로 로그인했습니다. 계속하려면 비밀번호를 먼저 변경해 주세요.
    </p>

    <form @submit.prevent="submit">
      <label>
        현재 비밀번호
        <input
          v-model="current"
          type="password"
          name="current-password"
          autocomplete="current-password"
          data-testid="password-current"
        />
      </label>
      <label>
        새 비밀번호 ({{ MIN_LENGTH }}자 이상)
        <input
          v-model="next"
          type="password"
          name="new-password"
          autocomplete="new-password"
          data-testid="password-new"
        />
      </label>
      <label>
        새 비밀번호 확인
        <input
          v-model="confirm"
          type="password"
          name="confirm-password"
          autocomplete="new-password"
          data-testid="password-confirm"
        />
      </label>

      <p v-if="error" class="error" role="alert" data-testid="password-error">{{ error }}</p>
      <p v-if="success" class="success" role="status" data-testid="password-success">
        {{ success }}
      </p>

      <button type="submit" :disabled="submitting" data-testid="password-submit">변경</button>
    </form>
  </main>
</template>

<style scoped>
.password-view {
  max-width: 360px;
}

form {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

label {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

input,
button {
  padding: 0.4rem 0.6rem;
  font: inherit;
}

button {
  cursor: pointer;
}

.notice {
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
