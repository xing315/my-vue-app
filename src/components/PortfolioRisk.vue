<script>
export default {
  props:{portfolio:{type:Array,default:()=>[]}},
  computed:{
    total(){return this.portfolio.reduce((s,h)=>s+h.value,0)},
    industries(){const map={};for(const h of this.portfolio){const key=h.stock?.industry||'未分类';map[key]=(map[key]||0)+h.value}return Object.entries(map).map(([name,value])=>({name,value,weight:this.total?value/this.total:0})).sort((a,b)=>b.value-a.value)},
    largest(){return Math.max(0,...this.portfolio.map(h=>h.weight||0))},
    concentration(){return this.portfolio.reduce((s,h)=>s+(h.weight/100)**2,0)},
    weightedVol(){return this.portfolio.reduce((s,h)=>s+(h.weight/100)*Number(h.stock?.metrics?.volatility||0),0)},
    weightedDrawdown(){return this.portfolio.reduce((s,h)=>s+(h.weight/100)*Number(h.stock?.metrics?.maxDrawdown||0),0)},
    riskLevel(){return this.largest>35||this.industries[0]?.weight>.5?'高':this.largest>25||this.industries[0]?.weight>.35?'中':'低'},
    contributions(){return [...this.portfolio].sort((a,b)=>Math.abs(b.pnl)-Math.abs(a.pnl)).slice(0,6)}
  },methods:{money(v){return Number(v||0).toLocaleString('zh-CN',{style:'currency',currency:'CNY',maximumFractionDigits:0})}}
}
</script>
<template>
  <section class="risk-head"><div><span>PORTFOLIO RISK</span><h2>组合风险分析</h2></div><p>使用当前持仓权重与历史统计估算，不代表未来最大损失。</p></section>
  <section class="risk-metrics"><article><span>风险等级</span><b :class="`level-${riskLevel}`">{{riskLevel}}</b><small>集中度与历史风险综合</small></article><article><span>最大单股权重</span><b>{{largest.toFixed(1)}}%</b><small>建议控制在 25% 以下</small></article><article><span>加权年化波动</span><b>{{(weightedVol*100).toFixed(1)}}%</b><small>线性近似，未计相关性</small></article><article><span>历史回撤压力</span><b>{{(weightedDrawdown*100).toFixed(1)}}%</b><small>按持仓权重估算</small></article></section>
  <section class="risk-grid"><article><header><span>INDUSTRY EXPOSURE</span><h3>行业暴露</h3></header><div v-for="item in industries" :key="item.name" class="bar"><label>{{item.name}}<b>{{(item.weight*100).toFixed(1)}}%</b></label><p><i :style="{width:`${item.weight*100}%`}"></i></p></div><div v-if="!industries.length" class="empty">添加持仓后生成行业分布</div></article><article><header><span>PNL CONTRIBUTION</span><h3>盈亏贡献</h3></header><div v-for="item in contributions" :key="item.code" class="contribution"><span><b>{{item.name}}</b><small>{{item.code}} · 权重 {{item.weight.toFixed(1)}}%</small></span><strong :class="item.pnl>=0?'up':'down'">{{money(item.pnl)}}</strong></div><div v-if="!contributions.length" class="empty">暂无持仓盈亏数据</div></article></section>
  <p class="risk-note">集中度指数 {{concentration.toFixed(3)}}。这里没有足够的跨股票历史序列计算真实相关矩阵，因此没有伪造“精确组合波动率”；加权波动仅作为压力参考。</p>
</template>
<style scoped>
.risk-head{display:flex;align-items:end;justify-content:space-between;padding:40px 0 16px}.risk-head span,.risk-grid header span{font:800 10px monospace;letter-spacing:1.5px;color:#86dbc5}.risk-head h2{font:35px Georgia,"Songti SC";margin:7px 0}.risk-head p{font-size:10px;color:var(--muted)}.risk-metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.risk-metrics article,.risk-grid>article{background:var(--paper);border:1px solid var(--line);border-radius:17px;padding:18px}.risk-metrics span,.risk-metrics small{display:block;font-size:9px;color:var(--muted)}.risk-metrics b{display:block;font:26px Georgia;margin:10px 0 4px}.level-高{color:#ffa49a}.level-中{color:#ffa49a}.level-低{color:#86dbc5}.risk-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.risk-grid h3{font:24px Georgia;margin:6px 0 18px}.bar{margin:11px 0}.bar label{display:flex;justify-content:space-between;font-size:10px}.bar p{height:7px;background:var(--paper);border-radius:9px;margin:6px 0}.bar i{display:block;height:100%;background:linear-gradient(90deg,#174f42,var(--paper));border-radius:9px}.contribution{display:flex;justify-content:space-between;align-items:center;padding:11px 0;border-top:1px solid var(--line)}.contribution b,.contribution small{display:block}.contribution small{font-size:9px;color:var(--muted);margin-top:4px}.contribution strong{font-size:12px}.up{color:#ffa49a}.down{color:#86dbc5}.empty,.risk-note{padding:20px;text-align:center;color:var(--muted);font-size:10px}.risk-note{line-height:1.7}@media(max-width:800px){.risk-metrics,.risk-grid{grid-template-columns:1fr 1fr}}@media(max-width:520px){.risk-metrics,.risk-grid{grid-template-columns:1fr}}
</style>
