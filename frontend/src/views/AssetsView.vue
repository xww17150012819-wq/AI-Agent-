<script setup lang="ts">
import {computed,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {api,getDocumentGraph,getDocumentImage,getDocumentOriginal,listDocumentImages,listDocuments,listDocumentChunks,type DocumentItem} from '../api/client'
import {ElMessage,ElMessageBox} from 'element-plus'
import {DataAnalysis,Delete,Document,Download,Refresh,Search,Share} from '@element-plus/icons-vue'

type Chunk={id:string;chunk_no:number;text_content:string;token_count:number;page_from?:number;index_status:string;embedding_status:string;embedding_model?:string;embedding_dimensions:number;embedding_preview:number[]}
const rows=ref<DocumentItem[]>([]),loading=ref(false),drawer=ref(false),detailLoading=ref(false)
const active=ref<DocumentItem>(),tab=ref('original'),chunks=ref<Chunk[]>([]),graph=ref<any>({nodes:[],edges:[],evidence_count:0})
const originalUrl=ref(''),originalText=ref('')
const keyword=ref(''),statusFilter=ref(''),scopeFilter=ref('')
const currentPage=ref(1),pageSize=ref(10)
const documentImages=ref<{name:string;url:string}[]>([])
const documentImageUrls=computed(()=>documentImages.value.map(image=>image.url))
const vectorReady=computed(()=>chunks.value.filter(x=>x.embedding_status==='READY').length)
const graphPositions=computed(()=>graph.value.nodes.map((n:any,i:number)=>{
  const a=i/Math.max(1,graph.value.nodes.length)*Math.PI*2
  return {...n,x:360+Math.cos(a)*245,y:220+Math.sin(a)*165}
}))
const positionMap=computed(()=>Object.fromEntries(graphPositions.value.map((x:any)=>[x.id,x])))
const previewable=computed(()=>active.value?.mime_type==='application/pdf'||active.value?.mime_type?.startsWith('image/'))
const officeText=computed(()=>chunks.value.map(chunk=>chunk.text_content).join('\n\n'))
const filteredRows=computed(()=>rows.value.filter(row=>{
  const text=`${row.title} ${row.file_name} ${row.category}`.toLowerCase()
  const statusMatched=!statusFilter.value||(statusFilter.value==='ACTIVE'?!['READY','FAILED'].includes(row.status):row.status===statusFilter.value)
  return (!keyword.value||text.includes(keyword.value.toLowerCase()))&&statusMatched&&(!scopeFilter.value||row.scope_type===scopeFilter.value)
}))
const pagedRows=computed(()=>filteredRows.value.slice((currentPage.value-1)*pageSize.value,currentPage.value*pageSize.value))
watch([keyword,statusFilter,scopeFilter],()=>{currentPage.value=1})
const totalSize=computed(()=>rows.value.reduce((sum,row)=>sum+row.size_bytes,0))
function vectorPreview(chunk:Chunk){return chunk.embedding_preview.map(value=>Number(value).toFixed(5)).join(', ')}
function formatSize(bytes:number){if(bytes<1024)return`${bytes} B`;if(bytes<1024*1024)return`${(bytes/1024).toFixed(1)} KB`;return`${(bytes/1024/1024).toFixed(1)} MB`}
function formatDate(value:string){if(!value)return'-';return new Date(value).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})}
function statusText(status:string){return status==='READY'?'已就绪':status==='FAILED'?'处理失败':status==='QUEUED'?'等待处理':'处理中'}
function shortName(value:string){const chars=Array.from(value||'未命名文件');return chars.length>14?`${chars.slice(0,14).join('')}…`:chars.join('')}
function fileKind(row:DocumentItem){
  const ext=(row.file_name.split('.').pop()||'').toLowerCase()
  if(ext==='pdf'||row.mime_type==='application/pdf')return{label:'PDF',short:'P',className:'pdf'}
  if(['xls','xlsx','csv'].includes(ext)||row.mime_type?.includes('spreadsheet'))return{label:'Excel',short:'X',className:'excel'}
  if(['ppt','pptx'].includes(ext)||row.mime_type?.includes('presentation'))return{label:'PPT',short:'P',className:'ppt'}
  if(['doc','docx'].includes(ext)||row.mime_type?.includes('wordprocessing'))return{label:'Word',short:'W',className:'word'}
  if(row.mime_type?.startsWith('image/'))return{label:'图片',short:'图',className:'image'}
  if(['txt','md'].includes(ext)||row.mime_type?.startsWith('text/'))return{label:'文本',short:'T',className:'text'}
  return{label:ext.toUpperCase()||'文件',short:'文',className:'other'}
}

async function load(){
  loading.value=true
  try{
    const first=await listDocuments(1,100)
    const all=[...(first.items||[])]
    const total=Number(first.total||all.length)
    for(let page=2;all.length<total;page++){
      const next=await listDocuments(page,100)
      all.push(...(next.items||[]))
      if(!(next.items||[]).length)break
    }
    rows.value=all
    currentPage.value=1
  }finally{loading.value=false}
}
function clearOriginal(){
  if(originalUrl.value)URL.revokeObjectURL(originalUrl.value)
  documentImages.value.forEach(image=>URL.revokeObjectURL(image.url))
  originalUrl.value=''
  originalText.value=''
  documentImages.value=[]
}
async function openAsset(row:DocumentItem){
  clearOriginal()
  drawer.value=true
  active.value=row
  tab.value='original'
  detailLoading.value=true
  try{
    const [chunkData,graphData,blob,imageData]=await Promise.all([
      listDocumentChunks(row.id),getDocumentGraph(row.id),getDocumentOriginal(row.id),listDocumentImages(row.id)
    ])
    chunks.value=chunkData.items
    graph.value=graphData
    originalUrl.value=URL.createObjectURL(blob)
    if(imageData.items.length){const blobs=await Promise.all(imageData.items.map((item:any)=>getDocumentImage(row.id,item.index)));documentImages.value=blobs.map((image,index)=>({name:imageData.items[index].name,url:URL.createObjectURL(image)}))}
    if(row.mime_type?.startsWith('text/'))originalText.value=await blob.text()
  }catch(e:any){
    ElMessage.error(e.response?.data?.detail||'资产详情加载失败')
  }finally{
    detailLoading.value=false
  }
}
function downloadOriginal(){
  if(!originalUrl.value||!active.value)return
  const a=document.createElement('a')
  a.href=originalUrl.value
  a.download=active.value.file_name
  a.click()
}
async function remove(row:DocumentItem){
  await ElMessageBox.confirm(`确认删除《${row.title}》？`,'删除知识')
  await api.delete(`/documents/${row.id}`)
  ElMessage.success('已删除')
  load()
}
onMounted(load);onBeforeUnmount(clearOriginal)
</script>
<template>
  <div class="stats">
    <div class="stat-card blue"><span class="stat-icon"><el-icon><Document/></el-icon></span><div><small>知识原文</small><b>{{rows.length}}</b><em>共 {{formatSize(totalSize)}}</em></div></div>
    <div class="stat-card green"><span class="stat-icon"><el-icon><DataAnalysis/></el-icon></span><div><small>处理就绪</small><b>{{rows.filter(x=>x.status==='READY').length}}</b><em>可用于检索与问答</em></div></div>
    <div class="stat-card orange"><span class="stat-icon"><el-icon><Refresh/></el-icon></span><div><small>处理中</small><b>{{rows.filter(x=>!['READY','FAILED'].includes(x.status)).length}}</b><em>正在进入知识流水线</em></div></div>
    <div class="stat-card purple"><span class="stat-icon"><el-icon><Share/></el-icon></span><div><small>图谱资产</small><b>{{rows.filter(x=>x.process_graph).length}}</b><em>已启用知识关联</em></div></div>
  </div>
  <el-card class="panel asset-panel">
    <div class="asset-toolbar"><div><h3>资产目录</h3><span>共 {{filteredRows.length}} 项知识资产</span></div><div class="filters"><el-input v-model="keyword" clearable :prefix-icon="Search" placeholder="搜索标题、文件名或分类"/><el-select v-model="scopeFilter" clearable placeholder="归属范围" popper-class="asset-filter-popper"><el-option label="公司级" value="company"/><el-option label="项目级" value="project"/></el-select><el-select v-model="statusFilter" clearable placeholder="处理状态" popper-class="asset-filter-popper"><el-option label="已就绪" value="READY"/><el-option label="处理中" value="ACTIVE"/><el-option label="处理失败" value="FAILED"/></el-select></div></div>
    <el-table :data="pagedRows" v-loading="loading" class="asset-table" row-class-name="asset-row" @row-dblclick="openAsset">
      <el-table-column type="index" label="序号" width="64" align="center"/>
      <el-table-column label="知识文档" min-width="370"><template #default="{row}"><div class="doc-cell"><span :class="['file-icon',fileKind(row).className]">{{fileKind(row).short}}</span><div class="doc-main"><el-tooltip :content="row.title" placement="top-start" :disabled="Array.from(row.title||'').length<=14"><b>{{shortName(row.title)}}</b></el-tooltip><strong class="file-kind-label">{{fileKind(row).label}}</strong><em class="file-size">{{formatSize(row.size_bytes)}}</em></div></div></template></el-table-column>
      <el-table-column label="归属" min-width="100"><template #default="{row}"><span class="asset-text">{{row.scope_type==='company'?'公司级':'项目级'}}</span></template></el-table-column>
      <el-table-column label="分类" min-width="110"><template #default="{row}"><el-tooltip :content="row.category||'未分类'" placement="top"><span class="asset-text category-text">{{row.category||'未分类'}}</span></el-tooltip></template></el-table-column>
      <el-table-column label="知识处理" min-width="190"><template #default="{row}"><div class="capabilities"><span :class="{on:row.process_chunking}"><i></i>语义分块</span><span :class="{on:row.process_graph}"><i></i>知识图谱</span></div></template></el-table-column>
      <el-table-column label="状态" width="120"><template #default="{row}"><span :class="['status-pill',row.status.toLowerCase()]"><i></i>{{statusText(row.status)}}</span></template></el-table-column>
      <el-table-column label="写入时间" width="135"><template #default="{row}"><span class="date-text">{{formatDate(row.created_at)}}</span></template></el-table-column>
      <el-table-column label="操作" width="145" fixed="right"><template #default="{row}"><el-button class="asset-detail-button" link type="primary" @click="openAsset(row)">查看详情</el-button><el-button link type="danger" :icon="Delete" @click="remove(row)"/></template></el-table-column>
      <template #empty><el-empty description="暂无符合条件的知识资产"/></template>
    </el-table>
    <div class="asset-pagination" v-if="filteredRows.length"><span>共 {{filteredRows.length}} 项</span><el-pagination v-model:current-page="currentPage" v-model:page-size="pageSize" :page-sizes="[10,50,100]" popper-class="asset-pagination-popper" :pager-count="5" layout="sizes, prev, pager, next, jumper" :total="filteredRows.length"/></div>
  </el-card>

  <el-drawer v-model="drawer" :title="`《${active?.title||''}》资产详情`" size="72%" @closed="clearOriginal">
    <div v-loading="detailLoading" class="asset-detail">
      <div v-if="active" class="detail-hero"><span :class="['detail-icon',fileKind(active).className]">{{fileKind(active).short}}</span><div class="detail-title"><h3>{{active.title}}</h3><p>{{active.file_name}} · {{formatSize(active.size_bytes)}} · {{fileKind(active).label}}</p><div><el-tag class="compact-tag" size="small" type="success">{{statusText(active.status)}}</el-tag><el-tag class="compact-tag" size="small" effect="plain">{{active.scope_type==='company'?'公司级':'项目级'}}</el-tag><el-tag class="compact-tag" size="small" effect="plain" type="info">{{active.category||'未分类'}}</el-tag></div></div><div class="detail-metrics"><span><b>{{chunks.length}}</b><small>语义切片</small></span><span><b>{{vectorReady}}</b><small>向量就绪</small></span><span><b>{{graph.nodes.length}}</b><small>图谱实体</small></span><span><b>{{graph.edges.length}}</b><small>实体关系</small></span></div></div>
      <el-tabs v-model="tab" class="tabs">
        <el-tab-pane name="original"><template #label><span class="tab-label"><el-icon><Document/></el-icon>原文预览</span></template><div class="toolbar"><el-button type="primary" :icon="Download" @click="downloadOriginal">下载原文</el-button><span>原始文件是知识资产的唯一事实来源</span></div><iframe v-if="previewable&&originalUrl" :src="originalUrl" class="original-frame"></iframe><pre v-else-if="originalText" class="text-preview">{{originalText}}</pre><div v-else class="office-preview"><div v-if="documentImages.length" class="image-section"><div class="image-head"><b>原文图片</b><span>共 {{documentImages.length}} 张，提取自 Word 原文件</span></div><div class="image-gallery"><figure v-for="image in documentImages" :key="image.url"><el-image :src="image.url" :preview-src-list="documentImageUrls" fit="contain" lazy/><figcaption>{{image.name}}</figcaption></figure></div></div><el-empty v-else description="浏览器无法直接预览该 Office 文件"><template #description><p>该文件未检测到内嵌图片，可下载原文；下方展示解析后的正文。</p></template></el-empty><pre v-if="chunks.length" class="text-preview">{{officeText}}</pre></div></el-tab-pane>
        <el-tab-pane :label="`切片与向量 (${chunks.length})`" name="chunks"><el-alert v-if="chunks.length&&!vectorReady" title="当前切片尚未生成向量；Embedding 服务启用并重新处理后会展示真实维度与向量预览。" type="warning" :closable="false" show-icon/><el-card v-for="chunk in chunks" :key="chunk.id" class="chunk" shadow="never"><template #header><div><b>切片 #{{chunk.chunk_no+1}}</b><span>{{chunk.token_count}} tokens</span></div><div><el-tag size="small" type="success">文本索引 {{chunk.index_status}}</el-tag><el-tag size="small" :type="chunk.embedding_status==='READY'?'success':'info'">向量 {{chunk.embedding_status==='READY'?'已生成':'未生成'}}</el-tag></div></template><pre>{{chunk.text_content}}</pre><div v-if="chunk.embedding_status==='READY'" class="vector"><b>{{chunk.embedding_model}} · {{chunk.embedding_dimensions}} 维</b><code>[{{vectorPreview(chunk)}} …]</code></div></el-card></el-tab-pane>
        <el-tab-pane :label="`知识图谱 (${graph.nodes.length})`" name="graph"><div class="graph-meta">从该文档抽取 {{graph.nodes.length}} 个实体、{{graph.edges.length}} 条关系，包含 {{graph.evidence_count}} 条原文证据</div><div v-if="graph.nodes.length" class="graph-canvas"><svg viewBox="0 0 720 440"><line v-for="e in graph.edges" :key="e.id" :x1="positionMap[e.source]?.x" :y1="positionMap[e.source]?.y" :x2="positionMap[e.target]?.x" :y2="positionMap[e.target]?.y"/><g v-for="n in graphPositions" :key="n.id"><circle :cx="n.x" :cy="n.y" r="29"/><text :x="n.x" :y="n.y+4" text-anchor="middle">{{n.name.slice(0,7)}}</text><title>{{n.name}} · {{n.type}}</title></g></svg></div><el-empty v-else description="该文档暂无图谱数据"/></el-tab-pane>
      </el-tabs>
    </div>
  </el-drawer>
</template>
<style scoped>
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:16px}.stat-card{display:flex;align-items:center;gap:14px;min-height:96px;padding:18px;border:1px solid #e5eaf2;border-radius:12px;background:#fff;box-shadow:0 3px 14px rgba(31,52,79,.04)}.stat-icon{width:48px;height:48px;flex:none;display:grid;place-items:center;border-radius:13px;font-size:23px}.stat-card>div{display:grid;grid-template-columns:auto auto;align-items:end;column-gap:8px}.stat-card small{grid-column:1/-1;color:#77859a}.stat-card b{font-size:27px;line-height:1.2;color:#25344d}.stat-card em{font-size:11px;color:#9ba6b7;font-style:normal;padding-bottom:3px}.stat-card.blue .stat-icon{color:#2564cb;background:#edf4ff}.stat-card.green .stat-icon{color:#169765;background:#eaf9f2}.stat-card.orange .stat-icon{color:#d98120;background:#fff5e8}.stat-card.purple .stat-icon{color:#7b61c9;background:#f3efff}
.asset-panel:deep(.el-card__body){padding:0}.asset-toolbar{display:flex;justify-content:space-between;align-items:center;padding:16px 18px 13px}.asset-toolbar h3{margin:0 0 3px;color:#24324a}.asset-toolbar>div>span{font-size:12px;color:#8b96a8}.filters{display:flex;align-items:center;gap:7px}.filters .el-input{width:210px}.filters .el-select{width:108px}.filters :deep(.el-input__wrapper),.filters :deep(.el-select__wrapper){min-height:32px!important;height:32px!important;padding:0 9px!important;border-radius:7px!important;background:#f8fafc!important;box-shadow:0 0 0 1px #e1e7ef inset!important}.filters :deep(.el-input__wrapper:hover),.filters :deep(.el-select__wrapper:hover){background:#fff!important;box-shadow:0 0 0 1px #a9bfdf inset!important}.filters :deep(.el-input__inner),.filters :deep(.el-select__selected-item),.filters :deep(.el-select__placeholder){font-size:12px!important;color:#52637a!important}.filters :deep(.el-input__prefix),.filters :deep(.el-select__caret){font-size:13px!important}.asset-detail-button{font-size:14px!important}.asset-table{border-top:1px solid #edf0f5}.asset-table:deep(th.el-table__cell){background:#f8fafc;color:#778398;font-weight:600}.asset-table:deep(.asset-row){cursor:pointer}.asset-table:deep(.asset-row:hover>td.el-table__cell){background:#f6f9ff}.doc-cell{display:flex;align-items:center;gap:11px}.file-icon{width:34px;height:34px;flex:none;display:grid;place-items:center;border-radius:8px;background:#edf4ff;color:#2564cb;font-size:13px;font-weight:800}.file-icon.pdf,.detail-icon.pdf{background:#fff0f0;color:#dc4545}.file-icon.excel,.detail-icon.excel{background:#eaf8f0;color:#198754}.file-icon.word,.detail-icon.word{background:#eaf2ff;color:#2868d7}.file-icon.ppt,.detail-icon.ppt{background:#fff2e8;color:#d96a27}.file-icon.image,.detail-icon.image{background:#f2edff;color:#7256c9}.doc-main{min-width:0;display:flex;align-items:center;gap:8px;color:#657288}.doc-cell b{display:block;color:#29384f;font-size:14px;font-weight:600;white-space:nowrap}.file-kind-label{color:#52637a;font-size:11px;font-weight:700;white-space:nowrap}.file-size{color:#8d99aa;font-size:10px;font-style:normal;white-space:nowrap}.compact-tag{height:20px!important;padding:0 6px!important;font-size:10px!important;line-height:18px!important;border-radius:5px!important}.asset-text{display:inline-block;color:#657288;font-size:11px;line-height:1.4}.category-text{max-width:98px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:middle}.capabilities{display:flex;gap:12px}.capabilities span{font-size:11px;color:#657288}.capabilities i,.status-pill i{display:inline-block;width:6px;height:6px;margin-right:5px;border-radius:50%;background:#c9d0da}.capabilities span.on{color:#657288}.capabilities span.on i{background:#3f7de0}.capabilities span.on+span.on i{background:#20a66a}.status-pill{display:inline-flex;align-items:center;padding:3px 7px;border-radius:20px;font-size:10px;background:#fff6e8;color:#b87017}.status-pill i{background:#e79b37}.status-pill.ready{background:#eaf9f2;color:#178459}.status-pill.ready i{background:#20a66a}.status-pill.failed{background:#fff0f0;color:#d64d4d}.status-pill.failed i{background:#e45656}.date-text{color:#657288;font-size:11px}
.detail-hero{display:flex;align-items:center;gap:15px;margin-bottom:16px;padding:16px;border:1px solid #e3eaf3;border-radius:12px;background:linear-gradient(135deg,#f8fbff,#fff)}.detail-icon{width:48px;height:48px;display:grid;place-items:center;flex:none;border-radius:10px;background:#e9f2ff;color:#2564cb;font-size:18px;font-weight:800}.detail-title{min-width:0;flex:1}.detail-title h3{margin:0;color:#24324a}.detail-title p{margin:6px 0 9px;color:#7d899a;font-size:12px}.detail-title>div{display:flex;gap:6px}.detail-metrics{display:flex;align-items:center}.detail-metrics span{display:grid;gap:3px;min-width:82px;padding:3px 16px;text-align:center;border-left:1px solid #e6ebf2}.detail-metrics b{font-size:21px;color:#2d4161}.detail-metrics small{font-size:11px;color:#929dad}.tabs{min-height:520px}.tab-label{display:inline-flex;align-items:center;gap:6px}.toolbar{display:flex;align-items:center;gap:14px;margin-bottom:12px;color:#64748b}.original-frame{width:100%;height:650px;border:1px solid #dfe7f1;border-radius:8px}.text-preview,.chunk pre{white-space:pre-wrap;word-break:break-word;font:14px/1.75 system-ui;color:#334155}.text-preview{max-height:650px;overflow:auto;background:#f8fafc;padding:18px;border-radius:8px}.image-section{margin-bottom:18px}.image-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}.image-head span{color:#8a96a8;font-size:12px}.image-gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;max-height:520px;overflow:auto}.image-gallery figure{margin:0;border:1px solid #e1e8f0;border-radius:8px;background:#f8fafc;padding:8px}.image-gallery .el-image{width:100%;height:170px}.image-gallery figcaption{font-size:11px;color:#7c8798;margin-top:6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.chunk{margin:12px 0}.chunk:deep(.el-card__header){display:flex;justify-content:space-between}.chunk:deep(.el-card__header)>div{display:flex;gap:10px;align-items:center}.chunk:deep(.el-card__header) span{color:#64748b}.vector{display:grid;gap:8px;background:#eef6ff;padding:12px;border-radius:6px;color:#245fc7}.vector code{white-space:normal;word-break:break-all}.graph-meta{background:#eef6ff;color:#245fc7;padding:12px;border-radius:8px}.graph-canvas{margin-top:12px;background:linear-gradient(180deg,#fafdff,#f1f6fc);border-radius:8px}.graph-canvas svg{width:100%;height:520px}.graph-canvas line{stroke:#b8c8e3;stroke-width:1.5}.graph-canvas circle{fill:#4c82df}.graph-canvas text{fill:white;font-size:10px}.office-preview :deep(.el-empty){padding:20px}
@media(max-width:1100px){.stats{grid-template-columns:repeat(2,1fr)}.asset-toolbar{align-items:flex-start;gap:14px;flex-direction:column}.filters{width:100%}.filters .el-input{flex:1}.detail-metrics{display:none}}@media(max-width:700px){.stats{grid-template-columns:1fr}.filters{flex-wrap:wrap}.filters .el-input,.filters .el-select{width:100%}.image-gallery{grid-template-columns:1fr}.graph-canvas svg{height:400px}}
.filters :deep(.el-select__selected-item),.filters :deep(.el-select__placeholder){font-size:12px!important;color:#8b96a8!important;font-weight:400!important}
.asset-pagination{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:11px 18px;border-top:1px solid #edf0f5;background:linear-gradient(180deg,#fff,#fbfcfe);color:#8290a4;font-size:14px}.asset-pagination>span{padding-left:2px;font-size:14px}.asset-pagination :deep(.el-pagination){font-size:14px;gap:4px}.asset-pagination :deep(.el-pagination .el-pagination__sizes){margin:0 6px 0 0}.asset-pagination :deep(.el-select .el-input__wrapper){height:28px;min-height:28px;border-radius:7px;box-shadow:0 0 0 1px #e1e7ef inset!important}.asset-pagination :deep(.el-select__selected-item){font-size:12px;color:#66758a}.asset-pagination :deep(.el-pagination button),.asset-pagination :deep(.el-pager li){min-width:30px;height:30px;line-height:30px;border-radius:7px;font-size:14px;color:#718096;background:transparent}.asset-pagination :deep(.el-pager li:hover),.asset-pagination :deep(.el-pagination button:hover){color:#2563d5;background:#edf4ff}.asset-pagination :deep(.el-pager li.is-active){color:#fff;background:#3478e5;font-weight:600;box-shadow:0 3px 8px #3478e533}.asset-pagination :deep(.el-pagination__jump){margin-left:5px;color:#8b96a8;font-size:14px}.asset-pagination :deep(.el-pagination__editor.el-input){width:36px}.asset-pagination :deep(.el-pagination__editor.el-input .el-input__inner){font-size:14px}@media(max-width:700px){.asset-pagination{justify-content:center;flex-wrap:wrap}.asset-pagination>span{display:none}}
.asset-table :deep(.asset-detail-button),.asset-table :deep(.asset-detail-button span){font-size:14px!important;line-height:1.2!important;font-weight:400!important}
.asset-table .file-icon{width:28px!important;height:28px!important;border-radius:7px!important;font-size:10px!important;line-height:1!important}.asset-table .doc-cell{gap:9px}
.stats{gap:10px;margin-bottom:10px}.stat-card{min-height:72px;padding:11px 14px;gap:10px;border-radius:10px}.stat-icon{width:36px;height:36px;border-radius:10px;font-size:18px}.stat-card b{font-size:22px}.stat-card small{font-size:12px}.stat-card em{font-size:10px}.asset-toolbar{padding:10px 14px 8px}.asset-toolbar h3{font-size:16px}.asset-table:deep(.el-table__cell){padding:7px 0}.asset-pagination{padding:6px 12px;gap:8px}.asset-pagination>span{font-size:12px}.asset-pagination :deep(.el-pagination){font-size:12px;gap:2px}.asset-pagination :deep(.el-pagination button),.asset-pagination :deep(.el-pager li){min-width:26px;height:26px;line-height:26px;font-size:12px;border-radius:6px}.asset-pagination :deep(.el-select .el-input__wrapper){height:26px;min-height:26px}.asset-pagination :deep(.el-pagination__jump){font-size:12px}.asset-pagination :deep(.el-pagination__editor.el-input .el-input__inner){font-size:12px}
</style>
<style>
.asset-filter-popper .el-select-dropdown__item{height:30px!important;padding:0 10px!important;font-size:12px!important;line-height:30px!important}.asset-filter-popper .el-select-dropdown__item span{font-size:12px!important}
.asset-filter-popper .el-select-dropdown__item,.asset-filter-popper .el-select-dropdown__item span{color:#7f8b9d!important;font-weight:400!important}
.asset-pagination-popper .el-select-dropdown__item,.asset-pagination-popper .el-select-dropdown__item span{font-size:12px!important;line-height:30px!important}
</style>
