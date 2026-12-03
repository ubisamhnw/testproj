<script setup>
import { RouterLink } from 'vue-router'

import ChatSources from './ChatSources.vue'

defineProps({
  message: { type: Object, required: true },
})

defineEmits(['retry'])
</script>

<template>
  <div
    class="chat-message"
    :class="message.role"
    :data-testid="message.role === 'user' ? 'chat-message-user' : 'chat-message-assistant'"
  >
    <p class="text">{{ message.text }}</p>

    <span v-if="message.status === 'streaming'" class="streaming" data-testid="chat-streaming">
      생성 중...
    </span>

    <ChatSources v-if="message.role === 'assistant'" :sources="message.sources ?? []" />

    <div v-if="message.status === 'error'" class="error" data-testid="chat-error">
      <span>{{ message.errorMessage }}</span>
      <!-- 문구를 HTML 로 만들지 않고, 구조화된 동작 값일 때만 링크를 그린다. -->
      <RouterLink
        v-if="message.errorAction === 'settings'"
        to="/settings"
        data-testid="chat-error-settings"
      >
        LLM 설정으로 이동
      </RouterLink>
      <button type="button" data-testid="chat-retry" @click="$emit('retry', message.id)">
        다시 시도
      </button>
    </div>
  </div>
</template>

<style scoped>
.chat-message {
  max-width: 80%;
  padding: 0.6rem 0.9rem;
  border-radius: 10px;
  background: var(--color-background-soft);
  border: 1px solid var(--color-border);
}

.chat-message.user {
  align-self: flex-end;
  background: var(--color-background-mute);
}

.chat-message.assistant {
  align-self: flex-start;
}

.text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.text:empty {
  display: none;
}

.streaming {
  display: inline-block;
  font-size: 0.8rem;
  opacity: 0.7;
}

.error {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.5rem;
  color: #c0392b;
  font-size: 0.9rem;
}
</style>
