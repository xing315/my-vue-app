<script>
import { supabase } from '../supabase.js'
import { createRequestScope, readPersonal, writePersonal } from '../services/personalCache.js'
import { journalStats, syncJournal } from '../services/tradeJournal.js'
import LegacyImport from './LegacyImport.vue'

const emptyForm = () => ({
  symbol: '',
  side: 'buy',
  tradeDate: new Date().toLocaleDateString('en-CA'),
  price: '',
  shares: '',
  reason: '',
  review: '',
})

export default {
  components: { LegacyImport },
  props: { user: Object, stocks: { type: Array, default: () => [] }, snapshotDate: String },
  data: () => ({
    rows: [],
    form: emptyForm(),
    query: '',
    sideFilter: 'all',
    saving: false,
    error: '',
    cloudAvailable: false,
    scope: createRequestScope(),
  }),
  computed: {
    suggestions() {
      const q = this.form.symbol.trim().toLowerCase()
      return q
        ? this.stocks
            .filter((s) => s.code.includes(q) || s.name.toLowerCase().includes(q))
            .slice(0, 6)
        : []
    },
    filtered() {
      const q = this.query.trim().toLowerCase()
      return this.rows.filter(
        (r) =>
          !r.deleted &&
          (this.sideFilter === 'all' || r.side === this.sideFilter) &&
          (!q || `${r.symbol}${r.name}${r.reason}${r.review || ''}`.toLowerCase().includes(q)),
      )
    },
    stats() {
      return journalStats(this.rows.filter((row) => !row.deleted))
    },
    pendingCount() {
      return this.rows.filter((row) => row.pending).length
    },
  },
  mounted() {
    this.load()
  },
  beforeUnmount() {
    this.scope.invalidate()
  },
  watch: {
    user() {
      this.rows = []
      this.form = emptyForm()
      this.load()
    },
  },
  methods: {
    async load() {
      const user = this.user
      const active = this.scope.start()
      this.rows = []
      this.error = ''
      this.cloudAvailable = false
      this.saving = true
      try {
        this.rows = readPersonal('journal', user)
        const result = await syncJournal(supabase, user, active)
        if (active() && result) Object.assign(this, result)
      } catch (error) {
        if (active()) this.error = error.message
      } finally {
        if (active()) this.saving = false
      }
    },
    choose(stock) {
      this.form.symbol = stock.code
      if (!this.form.price) this.form.price = stock.price
    },
    async add() {
      if (this.saving) return
      this.error = ''
      const stock = this.stocks.find((s) => s.code === this.form.symbol.trim())
      const shares = Number(this.form.shares),
        price = Number(this.form.price)
      if (!stock) {
        this.error = '请选择股票库中的有效 A 股'
        return
      }
      if (!this.form.tradeDate) {
        this.error = '请选择交易日期'
        return
      }
      if (
        !Number.isFinite(price) ||
        price <= 0 ||
        !Number.isFinite(shares) ||
        shares <= 0 ||
        shares % 100
      ) {
        this.error = '成交价格必须大于 0，股数必须是 100 的正整数倍'
        return
      }
      if (!this.form.reason.trim()) {
        this.error = '请记录本次交易理由，方便后续复盘'
        return
      }
      const id = crypto.randomUUID()
      const row = {
        id,
        client_record_id: id,
        user_id: this.user?.id || null,
        symbol: stock.code,
        name: stock.name,
        side: this.form.side,
        trade_date: this.form.tradeDate,
        price,
        shares,
        reason: this.form.reason.trim(),
        review: this.form.review.trim() || null,
        score_at_trade: stock.score ?? null,
        snapshot_date: this.snapshotDate || null,
        created_at: new Date().toISOString(),
        pending: true,
      }
      try {
        writePersonal('journal', this.user, [row, ...this.rows])
        this.form = emptyForm()
        await this.load()
      } catch (error) {
        this.error = `本机保存失败：${error.message}`
      }
    },
    async remove(row) {
      if (this.saving || !window.confirm(`删除 ${row.name} 的这条交易记录？`)) return
      try {
        // Keep a tombstone until the cloud confirms deletion, including uncertain uploads.
        const rows = this.user
          ? this.rows.map((item) =>
              item.id === row.id ? { ...item, deleted: true, pending: true } : item,
            )
          : this.rows.filter((item) => item.id !== row.id)
        writePersonal('journal', this.user, rows)
        await this.load()
      } catch (error) {
        this.error = `删除失败：${error.message}`
      }
    },
    money(v) {
      return Number(v || 0).toLocaleString('zh-CN', {
        style: 'currency',
        currency: 'CNY',
        maximumFractionDigits: 0,
      })
    },
  },
}
</script>

<template>
  <section class="journal-head">
    <div>
      <span>INVESTMENT DECISION JOURNAL</span>
      <h2>交易复盘</h2>
      <p>
        记录当时为什么交易，再用结果检验判断。{{
          cloudAvailable ? '已连接云端同步' : '当前保存在本机'
        }}。
      </p>
    </div>
    <b>只做记录，不连接券商</b>
  </section>
  <LegacyImport kind="journal" :user="user" @imported="load" />
  <p v-if="user && (pendingCount || error)">
    待同步 {{ pendingCount }} 条 <button :disabled="saving" @click="load">重试同步</button>
  </p>
  <section class="journal-stats">
    <article>
      <span>交易记录</span><b>{{ stats.count }}</b
      ><small>笔</small>
    </article>
    <article>
      <span>已实现盈亏</span
      ><b :class="stats.realized >= 0 ? 'up' : 'down'">{{ money(stats.realized) }}</b
      ><small>按移动平均成本估算</small>
    </article>
    <article>
      <span>卖出胜率</span><b>{{ stats.closed ? (stats.winRate * 100).toFixed(1) + '%' : '—' }}</b
      ><small>{{ stats.closed }} 笔有效平仓</small>
    </article>
    <article>
      <span>仍有持仓标的</span><b>{{ stats.open }}</b
      ><small>按日记流水计算</small>
    </article>
  </section>
  <form class="journal-form" @submit.prevent="add">
    <label class="stock-field"
      ><span>股票</span
      ><input v-model="form.symbol" maxlength="6" placeholder="代码或名称" autocomplete="off" />
      <div v-if="suggestions.length" class="journal-suggestions">
        <button v-for="stock in suggestions" :key="stock.code" type="button" @click="choose(stock)">
          <b>{{ stock.code }}</b
          >{{ stock.name }}<small>¥{{ stock.price }}</small>
        </button>
      </div></label
    >
    <label
      ><span>方向</span
      ><select v-model="form.side">
        <option value="buy">买入</option>
        <option value="sell">卖出</option>
      </select></label
    ><label><span>日期</span><input v-model="form.tradeDate" type="date" /></label
    ><label
      ><span>成交价</span><input v-model="form.price" type="number" min=".01" step=".01" /></label
    ><label
      ><span>股数</span><input v-model="form.shares" type="number" min="100" step="100"
    /></label>
    <label class="reason"
      ><span>交易理由</span
      ><textarea
        v-model="form.reason"
        maxlength="1000"
        placeholder="当时看到了什么证据？什么条件会证明判断错误？"
      ></textarea></label
    ><label class="reason"
      ><span>复盘备注（可选）</span
      ><textarea
        v-model="form.review"
        maxlength="1000"
        placeholder="执行是否符合计划？后续需要观察什么？"
      ></textarea></label
    ><button class="submit" :disabled="saving">{{ saving ? '保存中…' : '保存交易记录' }}</button>
  </form>
  <p v-if="error" class="journal-error">{{ error }}</p>
  <div class="journal-tools">
    <input v-model="query" placeholder="搜索股票、理由或复盘" /><select v-model="sideFilter">
      <option value="all">全部方向</option>
      <option value="buy">只看买入</option>
      <option value="sell">只看卖出</option>
    </select>
  </div>
  <section class="journal-list">
    <article v-for="row in filtered" :key="row.id">
      <time>{{ row.trade_date }}</time
      ><i :class="row.side">{{ row.side === 'buy' ? '买入' : '卖出' }}</i>
      <div>
        <h3>
          {{ row.name }} <small>{{ row.symbol }}</small>
        </h3>
        <p>{{ row.reason }}</p>
        <blockquote v-if="row.review">复盘：{{ row.review }}</blockquote>
      </div>
      <strong
        >¥{{ row.price.toFixed(2)
        }}<small>{{ row.shares }} 股 · 评分 {{ row.score_at_trade ?? '—' }}</small></strong
      ><button @click="remove(row)">删除</button>
    </article>
    <div v-if="!filtered.length" class="journal-empty">
      还没有交易记录。第一条记录应该写清楚“为什么做”和“什么情况下认错”。
    </div>
  </section>
</template>

<style scoped>
.journal-head {
  display: flex;
  justify-content: space-between;
  align-items: end;
  padding: 42px 0 18px;
}
.journal-head span {
  font: 800 10px monospace;
  letter-spacing: 1.6px;
  color: #86dbc5;
}
.journal-head h2 {
  font:
    38px Georgia,
    'Songti SC';
  margin: 7px 0;
}
.journal-head p {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
}
.journal-head > b {
  background: var(--paper);
  color: #ffa49a;
  padding: 9px 12px;
  border-radius: 999px;
  font-size: 10px;
}
.journal-stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.journal-stats article {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 17px;
  padding: 19px;
}
.journal-stats span,
.journal-stats small {
  display: block;
  color: var(--muted);
  font-size: 9px;
}
.journal-stats b {
  display: block;
  font: 26px Georgia;
  margin: 10px 0 4px;
}
.up {
  color: #ffa49a;
}
.down {
  color: #86dbc5;
}
.journal-form {
  display: grid;
  grid-template-columns: 1.2fr 0.65fr 1fr 0.8fr 0.8fr;
  gap: 9px;
  margin-top: 14px;
  padding: 16px;
  background: linear-gradient(135deg, #183f36, #216552);
  border-radius: 18px;
}
.journal-form label > span {
  display: block;
  color: #c6d7d1;
  font-size: 9px;
  margin: 0 0 5px 4px;
}
.journal-form input,
.journal-form select,
.journal-form textarea {
  width: 100%;
  border: 0;
  border-radius: 10px;
  background: var(--paper);
  padding: 11px;
  outline: none;
}
.reason {
  grid-column: span 2;
}
.reason textarea {
  height: 82px;
  resize: vertical;
}
.stock-field {
  position: relative;
}
.journal-suggestions {
  position: absolute;
  z-index: 10;
  top: 64px;
  left: 0;
  right: 0;
  background: var(--paper);
  border-radius: 10px;
  box-shadow: 0 16px 38px #102f2740;
  overflow: hidden;
}
.journal-suggestions button {
  display: grid;
  grid-template-columns: auto 1fr auto;
  width: 100%;
  border: 0;
  border-top: 1px solid #eee;
  background: var(--paper);
  padding: 10px;
  text-align: left;
}
.journal-suggestions small {
  color: var(--muted);
}
.submit {
  align-self: end;
  height: 82px;
  border: 0;
  border-radius: 11px;
  background: var(--lime);
  color: var(--green);
  font-weight: 800;
}
.journal-error {
  background: var(--paper);
  color: #ffa49a;
  padding: 11px 14px;
  border-radius: 10px;
}
.journal-tools {
  display: flex;
  gap: 8px;
  margin: 14px 0 9px;
}
.journal-tools input {
  flex: 1;
}
.journal-tools input,
.journal-tools select {
  border: 1px solid var(--line);
  background: var(--paper);
  border-radius: 10px;
  padding: 11px;
}
.journal-list {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 18px;
  overflow: hidden;
}
.journal-list article {
  display: grid;
  grid-template-columns: 90px 52px 1fr 145px 45px;
  gap: 12px;
  align-items: start;
  padding: 17px;
  border-top: 1px solid var(--line);
}
.journal-list article:first-child {
  border: 0;
}
.journal-list time {
  font: 11px monospace;
  color: var(--muted);
}
.journal-list i {
  font-style: normal;
  text-align: center;
  padding: 5px;
  border-radius: 7px;
  font-size: 10px;
}
.journal-list i.buy {
  background: #392822;
  color: #ffa49a;
}
.journal-list i.sell {
  background: var(--paper);
  color: #86dbc5;
}
.journal-list h3 {
  margin: 0;
  font-size: 13px;
}
.journal-list h3 small {
  color: var(--muted);
  font-weight: 400;
}
.journal-list p,
.journal-list blockquote {
  font-size: 10px;
  line-height: 1.65;
  margin: 6px 0 0;
  color: #86dbc5;
}
.journal-list blockquote {
  background: var(--paper);
  padding: 8px;
  border-radius: 8px;
}
.journal-list strong {
  text-align: right;
  font: 17px Georgia;
}
.journal-list strong small {
  display: block;
  margin-top: 5px;
  color: var(--muted);
  font: 9px sans-serif;
}
.journal-list article > button {
  border: 0;
  background: none;
  color: #ffa49a;
  font-size: 9px;
}
.journal-empty {
  padding: 60px;
  text-align: center;
  color: var(--muted);
  font-size: 11px;
}
@media (max-width: 900px) {
  .journal-stats {
    grid-template-columns: 1fr 1fr;
  }
  .journal-form {
    grid-template-columns: 1fr 1fr;
  }
  .reason {
    grid-column: span 1;
  }
  .submit {
    height: 44px;
  }
  .journal-list {
    overflow: auto;
  }
  .journal-list article {
    min-width: 760px;
  }
}
@media (max-width: 520px) {
  .journal-head {
    align-items: start;
    flex-direction: column;
    gap: 12px;
  }
  .journal-stats,
  .journal-form {
    grid-template-columns: 1fr;
  }
}
</style>
