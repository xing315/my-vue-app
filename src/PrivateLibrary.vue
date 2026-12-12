<script>
import { supabase } from './supabase.js'

const textOf = block => block.type === 'table'
  ? block.rows.flat().join(' ')
  : block.type === 'slides'
    ? [block.title, ...(block.content || [])].join(' ')
    : block.text || ''

export default {
  name: 'PrivateLibrary',
  data() {
    return { library: [], activeId: '', query: '', category: '全部', outlineOpen: false, loading: true, error: '' }
  },
  async mounted() {
    const { data, error } = await supabase.from('private_library_documents').select('*').order('category').order('title')
    if (error) this.error = error.message
    else {
      this.library = (data || []).map(item => ({ ...item, sourceName: item.source_name, count: item.content_count }))
      this.activeId = this.library[0]?.id || ''
    }
    this.loading = false
  },
  computed: {
    categories() { return ['全部', ...new Set(this.library.map(item => item.category))] },
    filteredDocuments() {
      const q = this.query.trim().toLowerCase()
      return this.library.filter(item => {
        const categoryMatch = this.category === '全部' || item.category === this.category
        if (!categoryMatch) return false
        if (!q) return true
        return [item.title, item.sourceName, ...item.content.map(textOf)].join(' ').toLowerCase().includes(q)
      })
    },
    activeDocument() { return this.library.find(item => item.id === this.activeId) || this.filteredDocuments[0] || null },
    visibleContent() {
      if (!this.activeDocument) return []
      const q = this.query.trim().toLowerCase()
      if (!q) return this.activeDocument.content
      return this.activeDocument.content.filter(block => textOf(block).toLowerCase().includes(q))
    },
    outline() {
      if (!this.activeDocument || this.activeDocument.kind === 'slides') return []
      return this.activeDocument.content.map((block, index) => ({ ...block, index }))
        .filter(block => ['h1', 'h2', 'h3'].includes(block.type)).slice(0, 120)
    },
    totalCount() { return this.library.reduce((sum, item) => sum + item.count, 0) }
  },
  watch: {
    filteredDocuments(items) {
      if (items.length && !items.some(item => item.id === this.activeId)) this.activeId = items[0].id
    }
  },
  methods: {
    selectDocument(id) { this.activeId = id; this.outlineOpen = false; this.$nextTick(() => document.querySelector('.library-reader')?.scrollTo(0, 0)) },
    jumpTo(index) { document.getElementById(`library-block-${index}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); this.outlineOpen = false },
    iconFor(icon) { return ({ system: '⌘', bolt: 'ϟ', route: '↗', spark: '✦', heart: '♡', medical: '✚' })[icon] || '◇' },
    blockTag(type) { return ({ h1: 'h2', h2: 'h3', h3: 'h4', h4: 'h5' })[type] || 'p' }
  }
}
</script>

<template>
  <div class="library-page">
    <aside class="library-sidebar">
      <div class="library-brand"><span>PRIVATE ARCHIVE</span><h1>个人资料库</h1><p>{{ library.length }} 份资料 · {{ totalCount.toLocaleString() }} 个内容单元</p></div>
      <label class="search-box"><span>⌕</span><input v-model="query" type="search" placeholder="搜索全部资料…"></label>
      <div class="category-tabs">
        <button v-for="item in categories" :key="item" :class="{ active: category === item }" @click="category = item">{{ item }}</button>
      </div>
      <div class="document-list">
        <button v-for="doc in filteredDocuments" :key="doc.id" :class="{ active: activeDocument?.id === doc.id }" @click="selectDocument(doc.id)">
          <i>{{ iconFor(doc.icon) }}</i><span><b>{{ doc.title }}</b><small>{{ doc.kind === 'slides' ? `${doc.count} 页幻灯片` : `${doc.count} 个段落` }}</small></span>
        </button>
        <p v-if="!filteredDocuments.length" class="empty">没有匹配的资料</p>
      </div>
      <div class="privacy-note"><span>●</span><p><b>仅限本人</b><br>此入口和内容只对指定账号开放</p></div>
    </aside>

    <main v-if="loading" class="library-state"><span></span><p>正在解锁私人资料库…</p></main>
    <main v-else-if="error" class="library-state error-state"><b>资料库暂未就绪</b><p>{{ error }}</p></main>
    <main v-else-if="activeDocument" class="library-reader">
      <header class="reader-header">
        <div><span>{{ activeDocument.category }} · {{ activeDocument.kind === 'slides' ? 'PRESENTATION' : 'DOCUMENT' }}</span><h2>{{ activeDocument.title }}</h2><p>{{ activeDocument.sourceName }}</p></div>
        <button v-if="outline.length" class="outline-toggle" @click="outlineOpen = !outlineOpen">目录 {{ outlineOpen ? '×' : '☰' }}</button>
      </header>

      <nav v-if="outline.length" class="outline" :class="{ open: outlineOpen }">
        <strong>文档目录</strong>
        <button v-for="item in outline" :key="item.index" :class="item.type" @click="jumpTo(item.index)">{{ item.text }}</button>
      </nav>

      <div class="reader-body" :class="{ 'has-outline': outline.length }">
        <div v-if="query" class="search-summary">当前文档中找到 {{ visibleContent.length }} 条“{{ query }}”相关内容</div>
        <template v-if="activeDocument.kind === 'slides'">
          <article v-for="slide in visibleContent" :key="slide.number" class="slide-card">
            <span>SLIDE {{ String(slide.number).padStart(2, '0') }}</span><h3>{{ slide.title }}</h3>
            <ul><li v-for="(line, index) in slide.content" :key="index">{{ line }}</li></ul>
          </article>
        </template>
        <template v-else>
          <template v-for="(block, index) in visibleContent" :key="index">
            <component :is="blockTag(block.type)" v-if="block.type !== 'table'" :id="`library-block-${activeDocument.content.indexOf(block)}`" :class="['content-block', block.type]">{{ block.text }}</component>
            <div v-else class="table-wrap"><table><tbody><tr v-for="(row, r) in block.rows" :key="r"><td v-for="(cell, c) in row" :key="c">{{ cell }}</td></tr></tbody></table></div>
          </template>
        </template>
        <div v-if="!visibleContent.length" class="no-results"><b>没有找到匹配内容</b><p>换一个关键词试试。</p></div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.library-page{height:calc(100vh - 74px);display:grid;grid-template-columns:320px 1fr;background:var(--paper);overflow:hidden}.library-sidebar{background:#173f36;color:#f8f4e9;padding:32px 22px 20px;display:flex;flex-direction:column;min-height:0}.library-brand>span,.reader-header span{font-size:10px;letter-spacing:2px;font-weight:800;color:#c8f560}.library-brand h1{font:36px/1.1 Georgia,"Songti SC",serif;margin:9px 0 7px}.library-brand p{color:#aac0b8;font-size:12px;margin:0}.search-box{display:flex;gap:8px;align-items:center;background:#2b544a;border:1px solid #41675d;border-radius:12px;padding:10px 12px;margin:25px 0 12px}.search-box input{width:100%;border:0;outline:0;background:none;color:white}.search-box input::placeholder{color:#9cb2ab}.category-tabs{display:flex;gap:6px;overflow:auto;padding-bottom:10px}.category-tabs button{white-space:nowrap;border:1px solid #41675d;background:none;color:#bcd0c9;border-radius:99px;padding:6px 10px;font-size:11px;cursor:pointer}.category-tabs button.active{background:var(--paper);border-color:var(--line);color:#86dbc5}.document-list{overflow:auto;display:grid;gap:5px;padding:4px 0 12px}.document-list button{border:0;background:none;color:#d9e4df;padding:11px 9px;border-radius:12px;display:flex;gap:10px;text-align:left;cursor:pointer}.document-list button:hover,.document-list button.active{background:#2b544a}.document-list i{width:32px;height:32px;border-radius:9px;background:#315f53;display:grid;place-items:center;color:#c8f560;font-style:normal;flex:none}.document-list b,.document-list small{display:block}.document-list b{font-size:13px;line-height:1.4}.document-list small{font-size:10px;color:#92aaa2;margin-top:3px}.empty{color:#aac0b8;text-align:center}.privacy-note{margin-top:auto;border-top:1px solid #41675d;padding-top:15px;display:flex;gap:9px;color:#aac0b8;font-size:10px}.privacy-note span{color:#c8f560}.privacy-note p{margin:0;line-height:1.5}.privacy-note b{color:#e8f0ed}.library-reader{position:relative;overflow:auto;scroll-behavior:smooth}.reader-header{position:sticky;top:0;z-index:5;background:rgba(244,241,233,.94);backdrop-filter:blur(14px);border-bottom:1px solid #d9dbd2;padding:24px clamp(24px,5vw,72px);display:flex;justify-content:space-between;align-items:center}.reader-header span{color:#86dbc5}.reader-header h2{font:clamp(28px,4vw,48px)/1.08 Georgia,"Songti SC",serif;margin:5px 0}.reader-header p{color:#7b8581;margin:0;font-size:11px}.outline-toggle{border:1px solid var(--line);background:var(--paper);border-radius:10px;padding:9px 13px;cursor:pointer}.outline{position:fixed;z-index:8;right:24px;top:150px;width:min(360px,calc(100vw - 48px));max-height:68vh;overflow:auto;background:var(--paper);border:1px solid var(--line);box-shadow:0 18px 60px #173f3622;border-radius:16px;padding:18px;display:none}.outline.open{display:block}.outline strong{display:block;margin-bottom:10px}.outline button{display:block;width:100%;border:0;background:none;text-align:left;padding:7px 8px;border-radius:7px;cursor:pointer;font-size:12px}.outline button:hover{background:var(--paper)}.outline .h2{padding-left:18px;color:#86dbc5}.outline .h3{padding-left:30px;color:var(--muted)}.reader-body{max-width:900px;margin:auto;padding:48px 40px 100px}.content-block{color:#86dbc5;line-height:1.9;margin:0 0 15px;white-space:pre-wrap}.content-block.h1{font:32px/1.35 Georgia,"Songti SC",serif;color:#86dbc5;margin:58px 0 21px;padding-bottom:11px;border-bottom:2px solid #c8f560}.content-block.h2{font:26px/1.4 Georgia,"Songti SC",serif;color:#86dbc5;margin:45px 0 18px}.content-block.h3,.content-block.h4{font-size:19px;color:#86dbc5;margin:32px 0 13px}.content-block.question{font-weight:800;color:#86dbc5;margin-top:27px}.content-block.answer{background:var(--paper);border-left:3px solid #c8f560;padding:14px 18px;border-radius:0 9px 9px 0}.content-block.li{padding-left:22px;position:relative}.content-block.li:before{content:'•';position:absolute;left:6px;color:#86dbc5}.table-wrap{overflow:auto;margin:22px 0}.table-wrap table{width:100%;border-collapse:collapse;background:var(--paper)}.table-wrap td{border:1px solid var(--line);padding:10px 12px;line-height:1.6;font-size:13px;min-width:120px}.table-wrap tr:first-child td{font-weight:700;background:var(--paper)}.slide-card{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:28px 32px;margin-bottom:20px;box-shadow:0 8px 30px #24483e0a}.slide-card>span{font-size:10px;letter-spacing:1.7px;color:#86dbc5;font-weight:800}.slide-card h3{font:26px/1.35 Georgia,"Songti SC",serif;color:#86dbc5;margin:8px 0 16px}.slide-card li{margin:8px 0;line-height:1.7;color:var(--muted)}.search-summary{background:var(--paper);color:#86dbc5;padding:11px 14px;border-radius:10px;margin-bottom:25px;font-size:13px}.no-results{text-align:center;padding:80px 20px;color:#7b8581}.no-results b{color:#86dbc5}.no-results p{font-size:13px}
.library-state{display:grid;place-content:center;text-align:center;color:var(--muted)}.library-state span{width:34px;height:34px;border:3px solid var(--line);border-top-color:#174f42;border-radius:50%;animation:spin 1s linear infinite;margin:auto}.error-state b{color:#86dbc5;font-size:20px}.error-state p{max-width:520px;font-size:12px}
@media(max-width:800px){.library-page{height:auto;min-height:calc(100vh - 74px);display:block;overflow:visible}.library-sidebar{padding:22px 16px 12px}.library-brand h1{font-size:29px}.document-list{display:flex;overflow:auto}.document-list button{min-width:190px}.privacy-note{display:none}.library-reader{overflow:visible}.reader-header{top:74px;padding:18px}.reader-header h2{font-size:27px}.reader-header p{max-width:230px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.outline{top:155px;right:12px}.reader-body{padding:28px 17px 70px}.content-block.h1{font-size:27px;margin-top:40px}.content-block.h2{font-size:23px}.slide-card{padding:22px 20px}.slide-card h3{font-size:23px}}
</style>
