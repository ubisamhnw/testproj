<script setup>
import { ref } from 'vue'

const props = defineProps({
  streaming: { type: Boolean, default: false },
})

const emit = defineEmits(['send', 'stop'])

const text = ref('')

function submit() {
  if (props.streaming) return
  const value = text.value.trim()
  if (!value) return

  emit('send', value)
  text.value = ''
}

function onKeydown(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return

  event.preventDefault()
  submit()
}
</script>

<template>
  <form class="chat-input" @submit.prevent="submit">
    <textarea
      v-model="text"
      rows="2"
      placeholder="질문을 입력하세요 (Enter 전송, Shift+Enter 줄바꿈)"
      data-testid="chat-input"
      @keydown="onKeydown"
    />
    <button v-if="streaming" type="button" data-testid="chat-stop" @click="$emit('stop')">
      중단
    </button>
    <button v-else type="button" data-testid="chat-send" @click="submit">전송</button>
  </form>
</template>

<style scoped>
.chat-input {
  display: flex;
  gap: 0.5rem;
  align-items: flex-end;
}

textarea {
  flex: 1;
  resize: vertical;
  padding: 0.5rem 0.75rem;
  font: inherit;
  color: var(--color-text);
  background: var(--color-background);
  border: 1px solid var(--color-border-hover);
  border-radius: 6px;
}

button {
  padding: 0.5rem 1rem;
  font: inherit;
  cursor: pointer;
}
</style>
