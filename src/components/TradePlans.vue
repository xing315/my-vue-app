<script setup>
import { computed, ref, watch } from 'vue'
import { readPersonal, writePersonal } from '../services/personalCache.js'
import { reviewReasons, shanghaiToday as today } from '../services/tradePlans.js'

const props = defineProps({
  user: Object,
  stocks: Array,
  seed: Object,
  snapshotDate: String,
})
const emit = defineEmits(['select', 'changed'])
const empty = () => ({
  code: '',
  thesis: '',
  exit: '',
  entry: '',
  risk: '',
  minScore: '',
  reviewDate: '',
})
const form = ref(empty())
const plans = ref([])
const error = ref('')
const editing = ref(null)
const index = computed(() => new Map(props.stocks.map((stock) => [stock.code, stock])))
const items = computed(() =>
  plans.value
    .map((plan) => {
      const stock = index.value.get(plan.code)
      return { plan, stock, reasons: reviewReasons(plan, stock, props.snapshotDate, today()) }
    })
    .sort((a, b) => Number(b.reasons.length > 0) - Number(a.reasons.length > 0)),
)

watch(
  () => [props.user?.id, props.seed],
  () => {
    error.value = ''
    editing.value = null
    form.value = { ...empty(), code: props.seed?.code || '' }
    plans.value = []
    try {
      plans.value = readPersonal('trade-plans', props.user)
    } catch (e) {
      error.value = e.message
    }
  },
  { immediate: true },
)

function persist(change) {
  try {
    const next = change(readPersonal('trade-plans', props.user))
    writePersonal('trade-plans', props.user, next)
    plans.value = next
    emit('changed')
    error.value = ''
    return true
  } catch (e) {
    error.value = e.message
    return false
  }
}

function save() {
  const fields = { ...form.value, code: form.value.code.trim(), thesis: form.value.thesis.trim() }
  if (!/^\d{6}$/.test(fields.code) || !fields.thesis) {
    error.value = '请输入六位股票代码和研究理由。'
    return
  }
  if (fields.entry && fields.risk && fields.risk >= fields.entry) {
    error.value = '风险价须低于关注买入价。'
    return
  }
  const id = editing.value || crypto.randomUUID()
  if (
    persist((rows) => {
      const old = rows.find((row) => row.id === id)
      return [
        { ...old, ...fields, id, reviewedSnapshot: '' },
        ...rows.filter((row) => row.id !== id),
      ]
    })
  ) {
    form.value = empty()
    editing.value = null
  }
}

function update(id, fields) {
  persist((rows) => rows.map((row) => (row.id === id ? { ...row, ...fields } : row)))
}

function edit(plan) {
  editing.value = plan?.id || null
  form.value = plan ? { ...plan } : empty()
}
</script>

<template>
  <section class="panel-q plans">
    <h2>交易计划与待复查</h2>
    <p>
      计划保存在当前浏览器，并按账号区分。价格、评分和风险条件依据正式快照，日期条件按北京时间检查。
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
    <form class="plan-form" @submit.prevent="save">
      <label
        >股票代码<input v-model="form.code" required inputmode="numeric" pattern="[0-9]{6}"
      /></label>
      <label
        >关注买入价<input v-model.number="form.entry" type="number" min="0.01" step="0.01"
      /></label>
      <label>风险价<input v-model.number="form.risk" type="number" min="0.01" step="0.01" /></label>
      <label
        >评分下限<input v-model.number="form.minScore" type="number" min="0" max="100"
      /></label>
      <label>复查日期<input v-model="form.reviewDate" type="date" /></label>
      <label class="wide"
        >研究理由<textarea v-model="form.thesis" required maxlength="1000" />
      </label>
      <label class="wide">退出条件<textarea v-model="form.exit" maxlength="1000" /></label>
      <button class="hero-action" type="submit">{{ editing ? '保存修改' : '保存计划' }}</button>
      <button v-if="editing" type="button" @click="edit()">取消修改</button>
    </form>
    <p v-if="!items.length">还没有交易计划，可从今日精选选一只股票开始记录。</p>
    <article v-for="{ plan, stock, reasons } in items" :key="plan.id" class="plan-item">
      <h3>
        {{ plan.code }} {{ stock?.name }} ·
        {{ plan.closed ? '已结束' : reasons.length ? '待复查' : '观察中' }}
      </h3>
      <p>{{ plan.thesis }}</p>
      <p v-if="plan.exit">退出条件：{{ plan.exit }}</p>
      <p v-if="plan.reviewDate">复查日期：{{ plan.reviewDate }}</p>
      <p v-if="reasons.length" role="status">
        {{ reasons.join(' · ')
        }}<template v-if="snapshotDate">（快照 {{ snapshotDate }}）</template>
      </p>
      <div class="plan-actions">
        <button v-if="stock" type="button" @click="emit('select', stock)">个股详情</button>
        <button type="button" @click="edit(plan)">编辑计划</button>
        <button
          v-if="reasons.length"
          type="button"
          @click="
            update(plan.id, {
              reviewDate: plan.reviewDate <= today() ? '' : plan.reviewDate,
              reviewedSnapshot: snapshotDate || '',
            })
          "
        >
          标记已复查
        </button>
        <button type="button" @click="update(plan.id, { closed: !plan.closed })">
          {{ plan.closed ? '重新观察' : '结束计划' }}
        </button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.plans {
  margin-top: 20px;
}
.plan-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 145px), 1fr));
  gap: 12px;
}
.plan-form label {
  display: grid;
  gap: 5px;
}
.plan-form input,
.plan-form textarea {
  width: 100%;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 8px;
  font: inherit;
}
.wide {
  grid-column: 1 / -1;
}
.plan-item {
  border-top: 1px solid #d5dbd1;
  margin-top: 18px;
  padding-top: 12px;
  overflow-wrap: anywhere;
}
.plan-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
