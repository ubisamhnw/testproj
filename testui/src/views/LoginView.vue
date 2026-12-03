<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { safeRedirect } from '@/router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const username = ref('')
const password = ref('')
const error = ref('')
const submitting = ref(false)

// 세션 만료 안내는 한 번만 보여 준다.
const expired = ref(auth.consumeExpiredNotice())

const MESSAGE_EMPTY = '아이디와 비밀번호를 입력해 주세요.'
// 아이디가 없는 경우와 비밀번호가 틀린 경우를 구분하지 않는 하나의 안내.
const MESSAGE_INVALID = '아이디 또는 비밀번호가 올바르지 않습니다.'
const MESSAGE_LOCKED = '로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.'
const MESSAGE_NETWORK = '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
const MESSAGE_OTHER = '로그인하는 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.'

function messageFor(failure) {
  if (failure instanceof ApiError) {
    if (failure.status === 401) return MESSAGE_INVALID
    if (failure.status === 429) return MESSAGE_LOCKED
    return MESSAGE_OTHER
  }
  return MESSAGE_NETWORK
}

async function submit() {
  if (submitting.value) return
  error.value = ''

  if (!username.value.trim() || !password.value) {
    error.value = MESSAGE_EMPTY
    return
  }

  submitting.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    password.value = ''
    if (auth.mustChangePassword) {
      await router.push({ name: 'password' })
    } else {
      await router.push(safeRedirect(route.query.redirect))
    }
  } catch (failure) {
    error.value = messageFor(failure)
  } finally {
    // 성공이든 실패든 비밀번호는 화면에 남기지 않는다.
    password.value = ''
    submitting.value = false
  }
}
</script>

<template>
  <main class="login-view">
    <h2>로그인</h2>

    <p v-if="expired" class="notice" role="status" data-testid="login-expired">
      세션이 만료되었습니다. 다시 로그인해 주세요.
    </p>
    <p v-if="auth.status === 'error'" class="notice" role="status" data-testid="login-connection">
      서버에 연결할 수 없어 로그인 상태를 확인하지 못했습니다. 연결을 확인한 뒤 로그인해 주세요.
    </p>

    <form @submit.prevent="submit">
      <label>
        아이디
        <input
          v-model="username"
          type="text"
          name="username"
          autocomplete="username"
          data-testid="login-username"
        />
      </label>
      <label>
        비밀번호
        <input
          v-model="password"
          type="password"
          name="password"
          autocomplete="current-password"
          data-testid="login-password"
        />
      </label>

      <p v-if="error" class="error" role="alert" data-testid="login-error">{{ error }}</p>

      <button type="submit" :disabled="submitting" data-testid="login-submit">로그인</button>
    </form>
  </main>
</template>

<style scoped>
.login-view {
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
</style>
