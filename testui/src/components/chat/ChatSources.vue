<script setup>
defineProps({
  sources: { type: Array, default: () => [] },
})
</script>

<template>
  <section v-if="sources.length > 0" class="chat-sources" data-testid="chat-sources">
    <h4>참고 문서 {{ sources.length }}건</h4>
    <ul>
      <li v-for="source in sources" :key="source.id">
        <strong>{{ source.title }}</strong>
        <p>{{ source.snippet }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.chat-sources {
  margin-top: 0.5rem;
  padding-top: 0.5rem;
  border-top: 1px solid var(--color-border);
  font-size: 0.85rem;
}

h4 {
  margin-bottom: 0.25rem;
  font-weight: 600;
}

ul {
  list-style: none;
  padding: 0;
  margin: 0;
}

li + li {
  margin-top: 0.5rem;
}

p {
  margin: 0;
  opacity: 0.8;
  white-space: pre-wrap;
}
</style>
