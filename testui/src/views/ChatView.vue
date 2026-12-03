<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

import ChatInput from '@/components/chat/ChatInput.vue'
import ChatMessage from '@/components/chat/ChatMessage.vue'
import { useChat } from '@/composables/useChat'

const { messages, isStreaming, send, stop, retry, reset } = useChat()

const listEl = ref(null)

watch(
  messages,
  async () => {
    await nextTick()
    if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
  },
  { deep: true },
)

onBeforeUnmount(() => {
  stop()
})
</script>

<template>
  <main class="chat-view">
    <div class="toolbar">
      <h2>챗봇</h2>
      <button type="button" data-testid="chat-new" @click="reset">새 대화</button>
    </div>

    <div ref="listEl" class="messages">
      <p v-if="messages.length === 0" class="empty">질문을 입력해 대화를 시작하세요.</p>
      <ChatMessage
        v-for="message in messages"
        :key="message.id"
        :message="message"
        @retry="retry"
      />
    </div>

    <ChatInput :streaming="isStreaming" @send="send" @stop="stop" />
  </main>
</template>

<style scoped>
.chat-view {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.toolbar h2 {
  margin: 0;
  font-size: 1.25rem;
}

.toolbar button {
  padding: 0.35rem 0.8rem;
  font: inherit;
  cursor: pointer;
}

.messages {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  min-height: 240px;
  max-height: 60vh;
  overflow-y: auto;
  padding: 0.5rem;
}

.empty {
  margin: auto;
  opacity: 0.6;
}
</style>
