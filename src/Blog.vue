<script>
import { supabase } from './supabase.js'

const COLORS={技术手记:'#d9e7e8',生活随笔:'#f2d7c8',成长思考:'#dfe8c7'}
const SAMPLE_POSTS=[
  {id:'sample-1',cat:'成长思考',date:'2026.07.20',title:'在快时代，重新练习缓慢思考',excerpt:'真正有价值的答案，往往不会在第一个念头里出现。关于注意力、阅读与独处的几条笔记。',content:'真正有价值的答案，往往不会在第一个念头里出现。\n\n这是一篇示例文章。登录后，你可以从页面右上角开始写作，并将完整内容保存到 Supabase。',time:'6 min',color:'#dfe8c7'},
  {id:'sample-2',cat:'技术手记',date:'2026.07.12',title:'我如何搭建自己的数字花园',excerpt:'从信息收集到持续输出，一套不过度复杂、却能长期运行的个人知识系统。',content:'从信息收集到持续输出，系统最重要的不是复杂，而是能够长期运行。',time:'9 min',color:'#d9e7e8'},
  {id:'sample-3',cat:'生活随笔',date:'2026.06.28',title:'夏日傍晚的城市漫游',excerpt:'没有目的地的散步，是成年人少有的自由。沿着旧街道，重新认识生活的附近。',content:'没有目的地的散步，是成年人少有的自由。',time:'4 min',color:'#f2d7c8'}
]

export default {
  props:{user:{type:Object,default:null}},
  emits:['login'],
  data(){return{active:'全部',query:'',selected:null,cats:['全部','技术手记','生活随笔','成长思考'],posts:[...SAMPLE_POSTS],loading:true,cloudReady:false,editorOpen:false,saving:false,message:'',editor:{title:'',cat:'技术手记',excerpt:'',content:''}}},
  computed:{
    filtered(){const q=this.query.trim().toLowerCase();return this.posts.filter(p=>(this.active==='全部'||p.cat===this.active)&&(!q||`${p.title}${p.excerpt}${p.cat}`.toLowerCase().includes(q)))},
    contentCount(){return this.editor.content.trim().length}
  },
  mounted(){this.loadPosts()},
  methods:{
    formatPost(row){const created=new Date(row.created_at);return{id:row.id,userId:row.user_id,cat:row.category,date:Number.isNaN(created.getTime())?'—':created.toLocaleDateString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit'}).replaceAll('/','.'),title:row.title,excerpt:row.excerpt,content:row.content,time:`${row.read_minutes||1} min`,color:row.color||COLORS[row.category]}},
    async loadPosts(){
      this.loading=true
      const {data,error}=await supabase.from('blog_posts').select('id,user_id,title,category,excerpt,content,read_minutes,color,created_at').eq('status','published').order('created_at',{ascending:false})
      if(!error){this.cloudReady=true;if(data?.length)this.posts=data.map(this.formatPost)}
      else if(!['PGRST205','42P01'].includes(error.code)) this.message=`云端文章读取失败：${error.message}`
      this.loading=false
    },
    beginWrite(){
      this.message=''
      if(!this.user){this.message='登录后才能写作并保存到云端。';this.$emit('login');return}
      this.editor={title:'',cat:'技术手记',excerpt:'',content:''};this.editorOpen=true
    },
    async savePost(){
      if(!this.editor.title.trim()||!this.editor.content.trim()){this.message='请填写文章标题和正文。';return}
      if(!this.user){this.editorOpen=false;this.$emit('login');return}
      this.saving=true;this.message=''
      const clean=this.editor.content.trim();const payload={user_id:this.user.id,title:this.editor.title.trim(),category:this.editor.cat,excerpt:this.editor.excerpt.trim()||`${clean.replace(/\s+/g,' ').slice(0,96)}${clean.length>96?'…':''}`,content:clean,status:'published',read_minutes:Math.max(1,Math.ceil(clean.length/450)),color:COLORS[this.editor.cat]}
      const {data,error}=await supabase.from('blog_posts').insert(payload).select('id,user_id,title,category,excerpt,content,read_minutes,color,created_at').single()
      this.saving=false
      if(error){this.message=error.code==='PGRST205'?'博客数据表尚未创建，请先执行 supabase/migrations/202608090001_blog_posts.sql。':`保存失败：${error.message}`;return}
      this.posts.unshift(this.formatPost(data));this.editorOpen=false;this.cloudReady=true;this.message='文章已发布，并保存到 Supabase。'
    }
  }
}
</script>

<template>
  <div class="page-wrap blog-page">
    <section class="blog-hero">
      <div><p class="eyebrow">Words & Notes</p><h1 class="page-title">文章与随笔</h1><p class="page-lead">记录技术的锋芒，也收藏生活的纹理。所有认真想过的事情，都值得被好好写下来。</p></div>
      <button class="write-button" @click="beginWrite"><span>＋</span><b>写新文章</b><small>{{user?'保存至 Supabase':'登录后开始'}}</small></button>
    </section>
    <p v-if="message" :class="['status-message',{success:message.includes('已发布')}]"><i></i>{{message}}</p>
    <div class="blog-tools"><div class="filters"><button v-for="c in cats" :key="c" :class="['pill',{active:active===c}]" @click="active=c">{{c}}</button></div><label class="blog-search"><span>⌕</span><input v-model="query" placeholder="搜索标题或正文摘要…"></label></div>
    <div class="post-list">
      <article v-for="(p,i) in filtered" :key="p.id" @click="selected=p">
        <div class="post-num">{{String(i+1).padStart(2,'0')}}</div><div class="post-art" :style="{background:p.color}"><span>✦</span></div>
        <div class="post-copy"><div><b>{{p.cat}}</b><span>{{p.date}} · {{p.time}}</span></div><h2>{{p.title}}</h2><p>{{p.excerpt}}</p></div><button aria-label="阅读文章">↗</button>
      </article>
      <div v-if="loading" class="empty">正在读取云端文章…</div><div v-else-if="!filtered.length" class="empty">没有找到相关文章，换个关键词试试。</div>
    </div>

    <div v-if="selected" class="modal reader-modal" @click.self="selected=null"><article><button @click="selected=null">×</button><p class="eyebrow">{{selected.cat}} · {{selected.date}} · {{selected.time}}</p><h2>{{selected.title}}</h2><p class="reader-lead">{{selected.excerpt}}</p><div class="article-content">{{selected.content}}</div></article></div>
    <div v-if="editorOpen" class="modal editor-modal" @click.self="editorOpen=false"><article>
      <header><div><p class="eyebrow">New Journal</p><h2>写一篇新文章</h2></div><button @click="editorOpen=false">×</button></header>
      <label><span>标题</span><input v-model="editor.title" maxlength="120" placeholder="一个清晰、有吸引力的标题"></label>
      <div class="editor-row"><label><span>分类</span><select v-model="editor.cat"><option v-for="c in cats.slice(1)" :key="c">{{c}}</option></select></label><label><span>摘要（可选）</span><input v-model="editor.excerpt" maxlength="240" placeholder="留空将从正文自动生成"></label></div>
      <label><span>正文</span><textarea v-model="editor.content" maxlength="50000" placeholder="从这里开始写作…"></textarea></label>
      <footer><span>{{contentCount}} 字 · 预计 {{Math.max(1,Math.ceil(contentCount/450))}} 分钟阅读</span><button :disabled="saving" @click="savePost">{{saving?'正在保存…':'保存并发布'}}<i>↗</i></button></footer>
    </article></div>
  </div>
</template>

<style scoped>
.blog-page{max-width:1240px}.blog-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:40px;padding:28px 0 8px}.blog-hero>div{max-width:720px}.write-button{display:grid;grid-template-columns:44px auto;column-gap:11px;align-items:center;min-width:190px;border:0;border-radius:18px;background:linear-gradient(135deg,#174f42,#26745f);color:white;padding:13px 17px;text-align:left;cursor:pointer;box-shadow:0 16px 34px #174f4230;transition:.2s}.write-button:hover{transform:translateY(-3px);box-shadow:0 22px 42px #174f4238}.write-button>span{grid-row:1/3;display:grid;place-content:center;width:44px;height:44px;border-radius:13px;background:var(--lime);color:var(--green);font-size:25px}.write-button b{font-size:13px}.write-button small{font-size:9px;color:#c9dad4}.status-message{display:flex;align-items:center;gap:9px;background:var(--paper);border:1px solid var(--line);color:#ffa49a;padding:11px 14px;border-radius:12px;font-size:11px;margin:20px 0}.status-message i{width:8px;height:8px;border-radius:50%;background:#c26949}.status-message.success{background:var(--paper);border-color:var(--line);color:#86dbc5}.status-message.success i{background:#55a66c}.blog-tools{display:flex;justify-content:space-between;gap:20px;margin:38px 0 20px;padding:8px;border-radius:16px;background:var(--paper);border:1px solid var(--line)}.filters{display:flex;gap:6px;flex-wrap:wrap}.blog-search{display:flex;align-items:center;gap:8px;min-width:270px;background:var(--paper);border:1px solid transparent;border-radius:11px;padding:0 13px}.blog-search:focus-within{border-color:#87ae9a;box-shadow:0 0 0 3px #75a9901c}.blog-search span{font-size:20px;color:#86dbc5}.blog-search input{width:100%;border:0;background:transparent;padding:10px 0;outline:none;font-size:11px}.post-list{border-top:1px solid var(--line)}.post-list>article{display:grid;grid-template-columns:45px 120px 1fr 40px;gap:24px;align-items:center;padding:25px 8px;border-bottom:1px solid var(--line);cursor:pointer;border-radius:15px;transition:.22s}.post-list>article:hover{background:var(--paper);transform:translateX(5px);box-shadow:0 12px 32px #173d310b}.post-num{font-family:Georgia;color:var(--muted)}.post-art{height:90px;border-radius:14px;display:grid;place-items:center;font-size:28px;color:var(--green);box-shadow:inset 0 0 0 1px #ffffff80}.post-copy>div{display:flex;gap:14px;font-size:10px}.post-copy b{color:var(--green)}.post-copy span{color:var(--muted)}h2{font-family:Georgia,"Songti SC";font-size:25px;margin:8px 0}p{color:var(--muted);line-height:1.6;margin:0}.post-list article>button{border:0;background:var(--paper);width:36px;height:36px;border-radius:50%;font-size:17px;cursor:pointer}.empty{text-align:center;padding:70px;color:var(--muted)}.modal{position:fixed;inset:0;background:#10241fda;z-index:200;display:grid;place-items:center;padding:20px;backdrop-filter:blur(10px)}.modal article{background:var(--paper);width:min(720px,100%);max-height:90vh;overflow:auto;padding:44px;border-radius:24px;position:relative;box-shadow:0 30px 90px #07130f80}.modal article>button,.editor-modal header>button{position:absolute;right:20px;top:15px;border:0;background:var(--paper);width:36px;height:36px;border-radius:50%;font-size:22px;cursor:pointer}.reader-modal h2{font-size:38px}.reader-lead{font-size:16px;margin:20px 0;padding-bottom:20px;border-bottom:1px solid var(--line)}.article-content{white-space:pre-wrap;color:#86dbc5;font:16px/2 Georgia,"Songti SC",serif}.editor-modal article{width:min(850px,100%);padding:36px}.editor-modal header{display:flex;justify-content:space-between;border-bottom:1px solid var(--line);margin-bottom:22px}.editor-modal header h2{font-size:32px;margin-top:5px}.editor-modal label{display:block;margin-top:16px}.editor-modal label>span{display:block;font-size:10px;color:#86dbc5;font-weight:700;margin-bottom:7px}.editor-modal input,.editor-modal select,.editor-modal textarea{width:100%;border:1px solid var(--line);background:var(--paper);border-radius:11px;padding:12px 13px;outline:0}.editor-modal input:focus,.editor-modal select:focus,.editor-modal textarea:focus{border-color:#77a88f;box-shadow:0 0 0 4px #75a99019;background:var(--paper)}.editor-modal textarea{height:270px;resize:vertical;line-height:1.8}.editor-row{display:grid;grid-template-columns:180px 1fr;gap:12px}.editor-modal footer{display:flex;align-items:center;justify-content:space-between;margin-top:18px;color:var(--muted);font-size:10px}.editor-modal footer button{border:0;background:var(--green);color:white;border-radius:11px;padding:12px 17px;font-weight:700;cursor:pointer}.editor-modal footer button:disabled{opacity:.55}.editor-modal footer i{font-style:normal;margin-left:14px;color:var(--lime)}
@media(max-width:700px){.blog-hero{align-items:flex-start;flex-direction:column}.write-button{width:100%}.blog-tools{display:block}.blog-search{margin-top:8px;min-width:0}.post-list>article{grid-template-columns:34px 1fr}.post-art,.post-list article>button{display:none}.modal article,.editor-modal article{padding:27px 20px}.editor-row{grid-template-columns:1fr}.reader-modal h2{font-size:30px}}
</style>
