<script setup lang="ts">
import {computed,ref} from 'vue'
import {ArrowRight,DataLine,Document,Grid,Location,Lock,Menu,Search,VideoCamera} from '@element-plus/icons-vue'

type AppItem={id:string;name:string;title?:string;category:string;icon:string;url:string;description:string;tags:string[];badge?:string}
const apps:AppItem[]=[
  {id:'monitor',name:'监盘',category:'生产运营',icon:'monitor',url:'https://192.168.3.106/monitor/',description:'面向场站和集控中心，集中接入多场站遥信、遥测实时测点，依托<b>阈值、横向对标、纵向工况相似度</b>三重遥测分析及<b>四类遥信变位</b>识别机制精准捕捉设备异常，配套告警可视化展示、测点监测策略自定义、一体化数据统计与自动报表能力。',tags:['遥测三重分析','遥信变位识别','告警可视化','自动报表']},
  {id:'area',name:'场站',title:'场站 · 视频融合分析平台',category:'安全管控',icon:'area',url:'https://192.168.3.106/area/',description:'构建<b>人、机、环</b>全场景智能分析。通过统一平台集中管理场站视频资源，利用人员、设备、环境专业算法持续识别异常，自动形成告警事件，支持<b>事件复核、处理留痕与统计分析</b>。',tags:['人机环全场景','视频资源管理','异常识别','事件留痕']},
  {id:'province',name:'省分',title:'省分 · 人员安全管控平台',category:'安全管控',icon:'province',url:'https://192.168.3.106/province/',description:'构筑<b>全天候无死角</b>安全防线，通过<b>大小模型协同</b>技术，实现从“被动监控”到“全程可控”。',tags:['大小模型协同','人员安全','全程可控']},
  {id:'unattended',name:'无人场站',category:'生产运营',icon:'unattended',badge:'智能中枢',url:'https://192.168.3.106/unattended/',description:'是<b>监盘与视频的整合升级</b>，优化故障诊断与预测。以高质量数据为基础、以差异化模型为核心，聚焦<b>风机关键大部件</b>，实现故障风险提前预测、部件多级故障预测。核心是<b>大模型诊断</b>作为产品矩阵的智能决策中枢。',tags:['监盘+视频整合','大模型诊断中枢','多级故障预测','专家级决策']},
  {id:'exam',name:'e考',category:'培训考试',icon:'exam',url:'https://192.168.3.106/e-test/login',description:'基于大模型的<b>智能组卷、智能批改</b>。<br><b>管理端：</b>数据概览、试卷管理、考试管理、考试评分、成绩分析；<br><b>考试端：</b>考试预览、在线考试、考试管理。',tags:['大模型组卷','智能批改','成绩分析','在线考试']},
]
const kw=ref(''),category=ref('全部应用'),view=ref<'grid'|'list'>('grid'),expanded=ref<string[]>([])
const categories=['全部应用','生产运营','安全管控','培训考试']
const filtered=computed(()=>apps.filter(item=>(category.value==='全部应用'||item.category===category.value)&&(!kw.value||`${item.name}${item.title||''}${item.description}${item.tags.join('')}`.toLowerCase().includes(kw.value.toLowerCase()))))
function iconFor(icon:string){return icon==='monitor'?DataLine:icon==='area'?VideoCamera:icon==='province'?Location:icon==='unattended'?Lock:Document}
function toggle(id:string){expanded.value=expanded.value.includes(id)?expanded.value.filter(x=>x!==id):[...expanded.value,id]}
</script>

<template>
  <section class="apps-banner"><span class="banner-logo"><el-icon><Grid/></el-icon></span><div><h2>系统应用中心</h2><p>统一入口，集成丰富的系统应用，覆盖管理、业务、办公等多个场景，助力组织高效协同。</p></div><el-icon class="banner-deco"><Grid/></el-icon><el-input v-model="kw" :prefix-icon="Search" clearable placeholder="搜索应用..."/></section>
  <div class="apps-toolbar"><nav><button v-for="item in categories" :key="item" :class="{active:category===item}" @click="category=item">{{item}}</button></nav><span>共 {{filtered.length}} 个应用</span><div class="view-toggle"><button :class="{active:view==='grid'}" @click="view='grid'"><el-icon><Grid/></el-icon></button><button :class="{active:view==='list'}" @click="view='list'"><el-icon><Menu/></el-icon></button></div></div>
  <div :class="['app-grid',view]">
    <article v-for="item in filtered" :key="item.id" class="app-card">
      <a class="open-overlay" :href="item.url" target="_blank" rel="noopener noreferrer" :aria-label="`进入${item.name}`"></a>
      <div class="card-top"><span class="app-icon"><el-icon><component :is="iconFor(item.icon)"/></el-icon></span><el-icon class="corner"><ArrowRight/></el-icon></div>
      <h3>{{item.title||item.name}} <em v-if="item.badge">{{item.badge}}</em><small :class="item.category==='安全管控'?'red':item.category==='培训考试'?'green':''">{{item.category}}</small></h3>
      <div :class="['description',{expanded:expanded.includes(item.id)}]" v-html="item.description"></div>
      <div class="tags"><span v-for="tag in item.tags" :key="tag">{{tag}}</span></div>
      <button class="expand" @click.stop="toggle(item.id)">{{expanded.includes(item.id)?'收起介绍':'展开介绍'}} <b>{{expanded.includes(item.id)?'▴':'▾'}}</b></button>
      <footer><a :href="item.url" target="_blank" rel="noopener noreferrer">进入应用 <el-icon><ArrowRight/></el-icon></a><span>HTTPS 安全访问</span></footer>
    </article>
  </div>
</template>

<style scoped>
.apps-banner{height:108px;display:flex;align-items:center;gap:17px;padding:21px 25px;border:1px solid #d5e5fb;border-radius:14px;background:linear-gradient(105deg,#edf5ff,#f7fbff);position:relative;overflow:hidden}.banner-logo{width:55px;height:55px;display:grid;place-items:center;border-radius:15px;background:linear-gradient(145deg,#347cff,#1760e5);color:white;font-size:29px;box-shadow:0 10px 22px #2c6fe64a}.apps-banner h2{margin:0 0 8px;font-size:21px;color:#17233a}.apps-banner p{margin:0;color:#64748b;font-size:14px;line-height:1.6}.apps-banner .el-input{margin-left:auto;width:250px;z-index:2}.apps-banner :deep(.el-input__inner){font-size:13px}.banner-deco{position:absolute;right:110px;font-size:112px;color:#d0e5ff;opacity:.8}.apps-toolbar{height:68px;display:flex;align-items:center;border-bottom:1px solid #dce5f1}.apps-toolbar nav{display:flex;height:100%;gap:26px}.apps-toolbar nav button{border:0;background:none;color:#53647b;padding:0 3px;position:relative;cursor:pointer;font-size:14px}.apps-toolbar nav button.active{color:#1766e9;font-weight:600}.apps-toolbar nav button.active:after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;background:#2e75ee}.apps-toolbar>span{margin-left:auto;color:#7e8ba0;font-size:13px}.view-toggle{display:flex;margin-left:12px;border:1px solid #dfe6f0;border-radius:7px;overflow:hidden}.view-toggle button{width:36px;height:32px;border:0;border-left:1px solid #e6ebf2;background:#fff;color:#8b98aa;cursor:pointer;font-size:15px}.view-toggle button:first-child{border-left:0}.view-toggle button.active{color:#2870e8;background:#edf4ff}.app-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;padding-top:15px}.app-card{min-height:318px;padding:18px;background:#fff;border:1px solid #e0e7f0;border-radius:12px;cursor:pointer;transition:.2s;display:flex;flex-direction:column;position:relative}.open-overlay{position:absolute;inset:0;z-index:1;border-radius:12px}.app-card:hover{transform:translateY(-2px);border-color:#9fc2ff;box-shadow:0 10px 26px #31588b15}.app-card:first-child{border-top:3px solid #4d8cff}.card-top{display:flex;justify-content:space-between}.app-icon{width:46px;height:46px;display:grid;place-items:center;border-radius:12px;background:#edf4ff;color:#2d73ee;font-size:23px}.corner{color:#b4c3d6;font-size:17px}.app-card h3{margin:15px 0 10px;color:#17233a;font-size:16px;line-height:1.45}.app-card h3 small,.app-card h3 em{font-size:11px;font-weight:500;font-style:normal;padding:3px 7px;border-radius:4px;margin-left:5px;color:#2171dc;background:#eaf3ff}.app-card h3 small.red{color:#e14e58;background:#fff0f1}.app-card h3 small.green{color:#15956c;background:#e9faf3}.app-card h3 em{color:#a76a13;background:#fff3dc}.description{height:72px;overflow:hidden;color:#53647a;font-size:13px;line-height:1.75}.description.expanded{height:auto}.description:deep(b){color:#2e3e55}.tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:11px}.tags span{font-size:11px;color:#596b83;background:#f2f5f9;border:1px solid #e3e9f1;border-radius:4px;padding:4px 8px}.expand{position:relative;z-index:2;margin-top:9px;text-align:left;border:0;background:none;color:#1768e8;font-size:12px;padding:4px 0;cursor:pointer}.app-card footer{position:relative;z-index:2;display:flex;align-items:center;justify-content:space-between;border-top:1px dashed #e2e8f0;margin-top:auto;padding-top:12px}.app-card footer a{display:flex;align-items:center;gap:5px;color:#1768e8;font-size:13px;font-weight:600;text-decoration:none}.app-card footer span{font-size:11px;color:#8996a9}.app-grid.list{grid-template-columns:1fr}.app-grid.list .app-card{min-height:190px}.app-grid.list .description{height:auto}.app-grid.list .tags{max-width:70%}@media(max-width:1250px){.app-grid{grid-template-columns:repeat(3,1fr)}}@media(max-width:900px){.app-grid{grid-template-columns:repeat(2,1fr)}.apps-banner p{display:none}.banner-deco{display:none}}@media(max-width:650px){.app-grid{grid-template-columns:1fr}.apps-banner{align-items:flex-start;height:auto;flex-wrap:wrap}.apps-banner .el-input{width:100%;margin:0}.apps-toolbar nav{gap:9px}}
/* 整体可读性增强：在原有视觉层级上统一放大一档 */
.apps-banner{height:116px;padding:23px 27px;gap:19px}
.banner-logo{width:58px;height:58px;font-size:31px}
.apps-banner h2{font-size:23px}
.apps-banner p{font-size:16px}
.apps-banner .el-input{width:270px}
.apps-banner :deep(.el-input__inner){font-size:15px}
.apps-toolbar{height:72px}
.apps-toolbar nav button{font-size:16px}
.apps-toolbar>span{font-size:15px}
.view-toggle button{width:38px;height:34px;font-size:17px}
.app-grid{gap:18px;padding-top:18px}
.app-card{min-height:340px;padding:20px}
.app-icon{width:49px;height:49px;font-size:25px}
.corner{font-size:19px}
.app-card h3{font-size:18px;line-height:1.5}
.app-card h3 small,.app-card h3 em{font-size:13px}
.description{height:82px;font-size:15px;line-height:1.75}
.tags span{font-size:13px;padding:4px 9px}
.expand{font-size:14px}
.app-card footer a{font-size:15px}
.app-card footer span{font-size:13px}
</style>
