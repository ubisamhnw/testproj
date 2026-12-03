<script setup>
import { onMounted, ref } from 'vue'

import { getHealth } from '@/api/health'

const state = ref('loading')

onMounted(async () => {
  try {
    const health = await getHealth()
    state.value = health?.status === 'ok' ? 'ok' : 'error'
  } catch {
    state.value = 'error'
  }
})
</script>

<template>
  <div class="api-status">
    <span v-if="state === 'loading'" data-testid="api-status-loading">
      백엔드 상태 확인 중...
    </span>
    <span v-else-if="state === 'ok'" data-testid="api-status-ok">백엔드 정상</span>
    <span v-else data-testid="api-status-error">백엔드에 연결할 수 없습니다</span>
  </div>
</template>

<style scoped>
.api-status {
  padding: 0.5rem 1rem;
  margin-bottom: 1rem;
  border-radius: 6px;
  background: var(--color-background-soft);
}
</style>
