<script setup>
import { RouterLink, RouterView, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

// 앱이 시작할 때 로그인 상태를 한 번 확인한다. 확정되기 전에는 라우터 가드가 이동을 기다린다.
// (가드가 이미 확인을 시작했다면 같은 요청을 공유한다.)
if (auth.status === 'unknown') auth.restore()

async function logout() {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <header>
    <nav>
      <RouterLink to="/" data-testid="nav-home">홈</RouterLink>

      <template v-if="auth.isAuthenticated">
        <!-- 비밀번호를 바꿔야 하는 동안은 다른 화면을 숨긴다(가드가 어차피 막는다). -->
        <template v-if="!auth.mustChangePassword">
          <RouterLink to="/chat" data-testid="nav-chat">챗봇</RouterLink>
          <RouterLink to="/settings" data-testid="nav-settings">LLM 설정</RouterLink>
          <RouterLink v-if="auth.isAdmin" to="/admin" data-testid="nav-admin">계정 관리</RouterLink>
        </template>

        <span class="spacer"></span>
        <span class="user" data-testid="nav-user">{{ auth.user.username }}</span>
        <RouterLink to="/password" data-testid="nav-password">비밀번호 변경</RouterLink>
        <button type="button" class="link-button" data-testid="nav-logout" @click="logout">
          로그아웃
        </button>
      </template>

      <RouterLink v-else to="/login" data-testid="nav-login">로그인</RouterLink>
    </nav>
  </header>

  <RouterView />
</template>

<style scoped>
header {
  line-height: 1.5;
}

nav {
  display: flex;
  align-items: center;
  width: 100%;
  font-size: 1rem;
  text-align: left;
  padding: 0.5rem 0 1rem;
}

nav .spacer {
  flex: 1;
}

nav .user {
  padding: 0 1rem;
  font-weight: 600;
}

nav a.router-link-exact-active {
  color: var(--color-text);
}

nav a.router-link-exact-active:hover {
  background-color: transparent;
}

nav a,
nav .link-button {
  display: inline-block;
  padding: 0 1rem;
  border-left: 1px solid var(--color-border);
}

nav a:first-of-type {
  border: 0;
  padding-left: 0;
}

.link-button {
  background: none;
  border-top: 0;
  border-right: 0;
  border-bottom: 0;
  font: inherit;
  color: var(--color-text);
  cursor: pointer;
}
</style>
