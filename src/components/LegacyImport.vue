<script>
import { importCandidates, importPersonal } from '../services/personalCache.js'

export default {
  props: { kind: String, user: Object },
  emits: ['imported'],
  data: () => ({ candidates: [], selected: [], error: '' }),
  mounted() {
    this.load()
  },
  watch: {
    user() {
      this.selected = []
      this.load()
    },
  },
  methods: {
    load() {
      try {
        this.candidates = importCandidates(this.kind, this.user)
      } catch (error) {
        this.error = error.message
      }
    },
    importSelected() {
      try {
        importPersonal(
          this.kind,
          this.user,
          this.candidates.filter((row) => this.selected.includes(row.importKey)),
        )
        this.selected = []
        this.load()
        this.$emit('imported')
      } catch (error) {
        this.error = error.message
      }
    },
  },
}
</script>

<template>
  <p v-if="error" role="alert">{{ error }}</p>
  <details v-if="candidates.length" class="legacy-import">
    <summary>
      发现 {{ candidates.length }} 条旧版或游客记录，选择后导入当前{{ user ? '账号' : '游客分区' }}
    </summary>
    <p>这些记录无法自动确认归属。请只选择属于你的记录；原始数据会保留。</p>
    <label v-for="row in candidates" :key="row.importKey">
      <input v-model="selected" type="checkbox" :value="row.importKey" />
      {{ row.name || row.symbol || row.code }} · {{ row.trade_date || '持仓' }} ·
      {{ row.shares }} 股 · ¥{{ row.price ?? row.cost }}
    </label>
    <button :disabled="!selected.length" @click="importSelected">
      导入选中的 {{ selected.length }} 条记录
    </button>
  </details>
</template>

<style scoped>
.legacy-import {
  margin: 14px 0;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--paper);
  font-size: 13px;
}
label {
  display: block;
  padding: 7px 0;
}
button {
  margin-top: 10px;
  padding: 8px 14px;
  cursor: pointer;
}
</style>
