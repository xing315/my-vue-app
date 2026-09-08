<script>
export default {
  props: { account: Object, demo: Boolean },
  data: () => ({ legacy: null }),
  mounted() {
    try {
      this.legacy = JSON.parse(localStorage.getItem('quant-paper-value-v1') || 'null')
    } catch {
      /* Original cache is retained. */
    }
  },
  methods: {
    money(value) {
      return value == null
        ? '—'
        : Number(value).toLocaleString('zh-CN', { style: 'currency', currency: 'CNY' })
    },
  },
}
</script>

<template>
  <section class="paper-account">
    <h2>模型模拟账户</h2>
    <p v-if="demo || !account">
      {{ demo ? '演示模式不生成正式模拟交易。' : '正式模拟账户待生成，请运行盘后流水线。' }}
    </p>
    <template v-else>
      <p role="status">
        {{ account.status === 'ready' ? '已更新' : '暂停' }} · 数据截至
        {{ account.asOfDate || '待生成' }} · {{ account.strategyVersion }}
      </p>
      <p v-if="account.message" role="alert">{{ account.message }}</p>
      <div class="paper-metrics">
        <p>
          模拟资产<strong>{{ money(account.value) }}</strong>
        </p>
        <p>
          模拟收益<strong>{{
            account.totalReturn == null ? '—' : (account.totalReturn * 100).toFixed(2) + '%'
          }}</strong>
        </p>
        <p>
          现金<strong>{{ money(account.cash) }}</strong>
        </p>
        <p>
          持仓数量<strong>{{ account.positions?.length || 0 }} / 5</strong>
        </p>
      </div>
      <p>
        初始资金 {{ money(account.initialCash) }}，起点
        {{
          account.startedAt || '待生成'
        }}。新仓使用同一资产基数的20%预算，整手与费用留余款；已有持仓不每日再平衡。
      </p>
      <p>
        T日收盘信号最早下一交易日开盘执行，含佣金、卖出印花税和滑点。缺少必要数据时暂停，不使用当前价格补造历史成交。
      </p>
      <div class="paper-table">
        <table>
          <thead>
            <tr>
              <th>日期／信号日</th>
              <th>操作</th>
              <th>标的</th>
              <th>价格／股数</th>
              <th>费用／滑点</th>
              <th>原因</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(op, index) in [...(account.operations || [])].reverse()" :key="index">
              <td>
                {{ op.date }}<small>{{ op.signalDate }}</small>
              </td>
              <td>{{ op.action }}</td>
              <td>
                {{ op.name }}<small>{{ op.code }}</small>
              </td>
              <td>
                {{ money(op.price) }}<small>{{ op.shares }} 股</small>
              </td>
              <td>
                {{ money(op.fee) }}<small>{{ money(op.slippage) }}</small>
              </td>
              <td>{{ op.reason }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!account.operations?.length">尚无成交，等待后续交易日。</p>
    </template>
    <details v-if="legacy">
      <summary>旧版本机模拟记录（仅供历史查看）</summary>
      <p>旧版由浏览器访问触发，未计入正式账户。原始缓存保留。</p>
      <p v-for="(op, index) in legacy.operations || []" :key="index">
        {{ op.date }} · {{ op.action }} · {{ op.name }} · {{ op.shares }} 股 · {{ money(op.price) }}
      </p>
    </details>
  </section>
</template>

<style scoped>
.paper-account {
  margin: 20px 0;
  padding: 22px;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 16px;
}
p {
  font-size: 13px;
  line-height: 1.7;
  color: var(--muted);
}
.paper-metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
strong {
  display: block;
  color: var(--green);
  font-size: 22px;
}
.paper-table {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  min-width: 720px;
  font-size: 12px;
}
th,
td {
  text-align: left;
  padding: 12px;
  border-bottom: 1px solid var(--line);
}
small {
  display: block;
  color: var(--muted);
  margin-top: 4px;
}
@media (max-width: 700px) {
  .paper-metrics {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
