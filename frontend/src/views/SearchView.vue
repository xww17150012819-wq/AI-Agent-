<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { listDocumentChunks, listProjects, searchKnowledge, type SearchItem } from '../api/client'

const query = ref('')
const loading = ref(false)
const items = ref<SearchItem[]>([])
const modes = ref(['vector'])
const took = ref(0)
const summary = ref('')
const overviewExpanded = ref(false)
function summaryHtml(text:string){return text.replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]||c)).replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>')}
const scope = ref<'all'|'company'|'project'>('all')
const category = ref('全部')
const projectId = ref('')
const projects = ref<{id:string;name:string}[]>([])
const categories = ['全部','财务','招投标','营销','培训','平台','人力','产品','技术']
const previewVisible = ref(false)
const previewLoading = ref(false)
const selected = ref<SearchItem | null>(null)
const fullContent = ref('')

async function run() {
  if (!query.value.trim()) return
  loading.value = true
  try {
    const data = await searchKnowledge(query.value, modes.value, {scope:scope.value, categories:scope.value==='company'&&category.value!=='全部'?[category.value]:[], project_ids:scope.value==='project'&&projectId.value?[projectId.value]:[]})
    items.value = data.items
    took.value = data.took_ms
    summary.value = data.summary || ''
    overviewExpanded.value = false
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '检索失败')
} finally { loading.value = false }
}
function switchScope(value:'all'|'company'|'project'){scope.value=value;category.value='全部';projectId.value=''}
listProjects().then(data=>projects.value=data.items||[]).catch(()=>{})
function escapeHtml(text: string) { return text.replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char] || char)) }
function escapeRegExp(text: string) { return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') }
function matchedKeyword(text: string) {
  const source = text.toLowerCase()
  const question = query.value.replace(/\s+/g, '').replace(/什么|哪些|怎么|如何|为什么|请问|介绍|一下|有关|相关/g, '')
  // 由长到短寻找问题中真正出现在原文里的连续词组，避免高亮无关词。
  for (let size = Math.min(10, question.length); size >= 2; size--) {
    for (let start = 0; start <= question.length - size; start++) {
      const term = question.slice(start, start + size)
      const index = source.indexOf(term.toLowerCase())
      if (index >= 0) return { term, index }
    }
  }
  const words = query.value.match(/[a-zA-Z0-9_-]{2,}/g) || []
  for (const term of words) {
    const index = source.indexOf(term.toLowerCase())
    if (index >= 0) return { term, index }
  }
  return null
}
function formattedSnippet(text: string) {
  const clean = text.replace(/\s+/g, ' ').trim()
  const match = matchedKeyword(clean)
  const start = match ? Math.max(0, match.index - 16) : 0
  const window = clean.slice(start, start + 50)
  let html = escapeHtml(`${start > 0 ? '…' : ''}${window}${start + 50 < clean.length ? '…' : ''}`)
  if ((modes.value.includes('bm25') || modes.value.includes('keyword')) && match) html = html.replace(new RegExp(escapeRegExp(escapeHtml(match.term)), 'gi'), '<mark class="keyword-hit">$&</mark>')
  return html
}
function formattedTitle(text: string) {
  const html = escapeHtml(text)
  const match = matchedKeyword(text)
  if (!(modes.value.includes('bm25') || modes.value.includes('keyword')) || !match) return html
  return html.replace(new RegExp(escapeRegExp(escapeHtml(match.term)), 'gi'), '<mark class="keyword-hit">$&</mark>')
}
async function openPreview(item: SearchItem) {
  selected.value = item
  fullContent.value = ''
  previewVisible.value = true
  previewLoading.value = true
  try {
    const data = await listDocumentChunks(item.doc_id)
    const chunks = data.items || []
    fullContent.value = chunks.map((chunk: any) => chunk.text_content).filter(Boolean).join('\n\n') || item.snippet
  } catch (e: any) {
    fullContent.value = item.snippet
    ElMessage.warning('暂时无法加载完整原文，已展示命中内容')
  } finally { previewLoading.value = false }
}
</script>

<template>
  <section class="hero">
    <div class="hero-copy"><span class="hero-icon"><el-icon><Search /></el-icon></span><div><h1>统一知识检索</h1><p>融合语义、全文与图谱关系，一次搜索直达企业知识与原文证据</p></div></div>
    <div class="search-box"><el-input v-model="query" size="large" placeholder="输入问题或关键词，例如：风机巡检前需要准备什么？" @keyup.enter="run"><template #prefix><el-icon><Search /></el-icon></template></el-input><el-button type="primary" :icon="Search" :loading="loading" @click="run">开始检索</el-button></div>
    <div class="search-foot"><span>检索方式</span><el-checkbox-group v-model="modes"><el-checkbox-button value="vector">向量</el-checkbox-button><el-checkbox-button value="bm25">全文关键词</el-checkbox-button><el-checkbox-button value="graph">图谱</el-checkbox-button></el-checkbox-group><em>可组合</em><div class="scope-inline"><button :class="{active:scope==='all'}" @click="switchScope('all')">全部</button><button :class="{active:scope==='company'}" @click="switchScope('company')">公司级</button><button :class="{active:scope==='project'}" @click="switchScope('project')">项目级</button></div></div>
  </section>
  <div v-if="scope==='company'" class="sub-bar"><span>公司域</span><button v-for="item in categories" :key="item" :class="{active:category===item}" @click="category=item">{{item}}</button></div>
  <div v-if="scope==='project'" class="sub-bar"><span>项目域</span><el-select v-model="projectId" clearable placeholder="全部项目" size="small"><el-option v-for="item in projects" :key="item.id" :label="item.name" :value="item.id"/></el-select></div>
  <div class="result-meta" v-if="items.length"><b>检索结果</b><span>找到 {{ items.length }} 条相关知识 · 用时 {{ took }} ms · 双击查看完整内容</span></div>
  <el-card v-if="summary" class="ai-overview panel" shadow="never"><div class="overview-head"><span class="overview-badge">AI</span><b>AI 概述</b><em>基于当前授权知识生成</em><button class="overview-toggle" @click="overviewExpanded=!overviewExpanded">{{overviewExpanded?'收起':'展开'}}</button></div><div :class="['overview-body',{collapsed:!overviewExpanded}]" v-html="summaryHtml(summary)"></div></el-card>
  <el-card v-for="item in items" :key="item.chunk_id" class="result panel" shadow="hover" @dblclick="openPreview(item)">
    <div class="result-title"><span class="file-mark">文</span><b v-html="formattedTitle(item.title)"></b><el-tag v-for="c in item.channels.filter(channel=>!['keyword','char-ngram'].includes(channel))" :key="c" size="small" effect="plain">{{ c }}</el-tag></div>
    <p v-html="formattedSnippet(item.snippet)"></p>
    <div class="result-foot"><span>相关度 <b>{{ Math.round(item.score * 100) }}%</b></span></div>
  </el-card>
  <el-card v-if="!items.length" class="panel empty"><span class="empty-icon">⌕</span><b>开始搜索企业知识</b><p>输入关键词、问题或业务场景，系统将从文档、切片和知识图谱中返回结果。</p></el-card>

  <el-dialog v-model="previewVisible" width="650px" class="knowledge-preview" :show-close="true" destroy-on-close>
    <template #header><div class="preview-title"><span class="file-mark">文</span><b>{{ selected?.title }}</b></div></template>
    <div class="preview-tags"><el-tag v-for="c in (selected?.channels || []).filter(channel=>!['keyword','char-ngram'].includes(channel))" :key="c" size="small">{{ c }}</el-tag><span>{{ selected?.chunk_id }}</span><em>原文内容</em></div>
    <div v-loading="previewLoading" class="preview-content"><pre>{{ fullContent }}</pre></div>
  </el-dialog>
</template>

<style scoped>
.hero{padding:24px 28px 18px;border:1px solid #dbeafe;border-radius:17px;background:linear-gradient(115deg,#dceaff,#eff4ff 55%,#cbdcff);color:#102b66;margin-bottom:12px;box-shadow:0 12px 30px rgba(74,116,202,.13)}.hero-copy{display:flex;gap:14px;align-items:center}.hero-icon{width:42px;height:42px;display:grid;place-items:center;border-radius:12px;background:#eaf2ff;color:#2563d5;font-size:22px}.hero h1{font-size:27px;margin:0 0 3px}.hero p{color:#38588e;margin:0;font-size:14px}.search-box{display:flex;margin:18px 0 12px;gap:10px}.search-box .el-input{flex:1}.search-box :deep(.el-input__wrapper){border-radius:13px;padding:4px 14px;background:#fff;box-shadow:0 7px 20px #3965c21f}.search-box :deep(.el-input__inner){font-size:16px}.search-box .el-button{height:42px;border-radius:9px;padding:0 22px;font-size:16px}.search-foot,.scope-bar,.sub-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.search-foot{font-size:13px;color:#52637d}.search-foot em{font-style:normal;font-size:12px;color:#71819a}.search-foot :deep(.el-checkbox-button__inner){font-size:12px;padding:5px 11px}.scope-bar{padding:4px 3px;margin:0 0 8px}.scope-bar button,.sub-bar button{border:1px solid transparent;border-radius:7px;padding:6px 12px;background:transparent;color:#64748b;font-size:13px;cursor:pointer}.scope-bar button.active{border-color:#bfdbfe;background:#eaf2ff;color:#1d4ed8;font-weight:600}.sub-bar{padding:9px 13px;margin-bottom:12px;border:1px solid #e2e8f0;border-radius:10px;background:#f8fafc}.sub-bar>span{font-size:12px;color:#64748b}.sub-bar button{padding:4px 9px;background:#fff;border-color:#e4e9f1;font-size:12px}.sub-bar button.active{background:#2563eb;border-color:#2563eb;color:#fff}.sub-bar .el-select{width:220px}.result-meta{display:flex;align-items:center;gap:12px;margin:12px 0 10px;padding:10px 13px;border:1px solid #eef2f7;border-radius:9px;background:#f8fafc;color:#74839a;font-size:13px}.result-meta b{color:#2c4365;font-size:16px}.result{margin-bottom:10px;border-color:#d9e5fa!important;cursor:zoom-in;transition:.18s}.result:hover{border-color:#9fc2f8!important;transform:translateY(-1px)}.result :deep(.el-card__body){padding:15px 20px}.result-title{display:flex;align-items:center;gap:9px;color:#263951}.result-title>b{font-size:17px}.file-mark{width:27px;height:27px;display:grid;place-items:center;border-radius:7px;background:#eaf2ff;color:#2670df;font-size:13px}.result p{line-height:1.75;color:#61718a;margin:10px 0;font-size:14px}.result :deep(.keyword-hit){padding:0 2px;background:#fff0f0;color:#e13e3e;font-weight:700}.result-foot{display:flex;gap:24px;color:#7f8da1;font-size:12px;padding-top:9px;border-top:1px dashed #e5ebf3}.result-foot b{color:#2871e5}.empty{min-height:290px;display:grid;place-items:center;align-content:center;gap:9px;color:#627187}.empty-icon{font-size:45px;color:#8bb4f3}.empty b{font-size:20px;color:#3b4c65}.empty p{margin:0;max-width:470px;text-align:center;font-size:14px;line-height:1.7}.preview-title{display:flex;align-items:center;gap:10px;color:#213b67}.preview-title b{font-size:20px}.preview-tags{display:flex;align-items:center;gap:8px;padding:0 0 13px;border-bottom:1px solid #e6ecf5;color:#8a96aa;font-size:12px}.preview-tags em{font-style:normal;color:#6b7b92}.preview-content{height:370px;overflow:auto;margin-top:14px;padding:15px;border:1px solid #e3eaf3;border-radius:7px;background:#f7f9fc}.preview-content pre{margin:0;white-space:pre-wrap;word-break:break-word;font:15px/1.9 system-ui;color:#304563}@media(max-width:700px){.hero{padding:20px}.search-box{margin:16px 0 12px}.search-box .el-button{padding:0 14px}.hero p{display:none}}
.search-foot,.search-foot>span,.scope-bar button,.sub-bar>span,.sub-bar button{font-size:12px!important}.sub-bar :deep(.el-select__selected-item),.sub-bar :deep(.el-select__selected-item span),.sub-bar :deep(.el-select__placeholder),.sub-bar :deep(.el-select__placeholder span),.sub-bar :deep(.el-select__input){font-size:12px!important;color:#7f8b9d!important;font-weight:400!important}
.scope-bar{display:inline-flex!important;gap:3px!important;padding:4px!important;margin:2px 0 10px!important;border:1px solid #e0e7f1;border-radius:10px;background:#f4f7fb}.scope-bar button{min-width:76px;padding:7px 15px!important;border:0!important;border-radius:7px!important;background:transparent!important;color:#69778c!important;font-size:14px!important;font-weight:500;transition:.18s}.scope-bar button:hover{background:#eaf1fb!important;color:#2864c7!important}.scope-bar button.active{background:#fff!important;color:#2563d5!important;font-weight:600;box-shadow:0 2px 8px rgba(37,99,213,.13),0 0 0 1px #bfd5fb inset}
.search-foot :deep(.el-checkbox-group){display:inline-flex;padding:3px;border:1px solid #dce5f2;border-radius:10px;background:#f4f7fb;gap:3px}.search-foot :deep(.el-checkbox-button){margin:0}.search-foot :deep(.el-checkbox-button__inner){min-width:70px;padding:7px 14px!important;border:0!important;border-radius:7px!important;background:transparent;color:#66758b;font-size:14px!important;font-weight:500;box-shadow:none!important;transition:.18s}.search-foot :deep(.el-checkbox-button__inner:hover){background:#eaf1fb;color:#2764c8}.search-foot :deep(.el-checkbox-button.is-checked .el-checkbox-button__inner){background:#3585ee!important;color:#fff!important;font-weight:600;box-shadow:0 3px 9px rgba(53,133,238,.24)!important}.search-foot>span{font-size:13px!important;color:#65758d}.search-foot>em{font-size:12px!important;color:#8794a7}
.scope-inline{display:inline-flex;align-items:center;gap:2px;margin-left:auto;padding:3px;border:1px solid #dce5f2;border-radius:10px;background:#f4f7fb}.scope-inline button{border:0;border-radius:7px;padding:6px 12px;background:transparent;color:#69778c;font-size:12px;cursor:pointer;transition:.18s}.scope-inline button:hover{background:#eaf1fb;color:#2864c7}.scope-inline button.active{background:#fff;color:#2563d5;font-weight:600;box-shadow:0 2px 7px rgba(37,99,213,.13)}
.result p{font-size:13px!important;line-height:1.65}.result-foot,.result-foot span,.result-foot b,.result-foot em{font-size:10px!important}.result-foot{gap:18px;padding-top:7px}
.result-meta>span{font-size:12px!important;color:#8a96a8!important;font-weight:400!important}
.ai-overview{margin:0 0 12px;border:1px solid #cfe0ff!important;background:linear-gradient(135deg,#f8fbff,#eef5ff)}.ai-overview :deep(.el-card__body){padding:14px 18px}.overview-head{display:flex;align-items:center;gap:8px;margin-bottom:4px;color:#23436f}.overview-head b{font-size:16px}.overview-head em{font-size:11px;color:#8a9ab2;font-style:normal;margin-left:4px}.overview-badge{display:grid;place-items:center;width:25px;height:25px;border-radius:8px;background:linear-gradient(135deg,#3478ed,#6d9cff);color:#fff;font-size:11px;font-weight:700}.overview-toggle{margin-left:auto;border:0;background:transparent;color:#3276d9;font-size:12px;cursor:pointer;padding:2px 6px}.overview-toggle:hover{color:#1e4fa8}.overview-body{margin-top:6px;margin-bottom:0;color:#405675;font-size:14px;line-height:1.55;white-space:pre-wrap}.overview-body.collapsed{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:6;overflow:hidden}
 .overview-body :deep(strong){font-weight:700;color:#243f69}
</style>
