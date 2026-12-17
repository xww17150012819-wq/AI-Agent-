<script setup lang="ts">
import {computed,defineAsyncComponent,onBeforeUnmount,onMounted,ref} from 'vue'
import {ElMessage} from 'element-plus'
import * as Icons from '@element-plus/icons-vue'
import {api,getMe,login,type User} from './api/client'

const token=ref(localStorage.getItem('kh_token')||'')
const user=ref<User|null>(null), page=ref('search'),loading=ref(false)
const health=ref<'ok'|'degraded'|'offline'>('offline');let healthTimer:number|undefined
const username=ref('admin'),password=ref('Admin@123')
type SwitchAccount={username:string;name:string;role:string;token?:string}
const builtinAccounts:SwitchAccount[]=[
  {username:'admin',name:'系统管理员',role:'管理员'},
  {username:'knowledge_admin',name:'知识管理员',role:'知识治理'},
  {username:'company_member',name:'公司级成员',role:'公司范围'},
  {username:'project_member',name:'项目成员',role:'项目范围'},
]
function readSavedAccounts():SwitchAccount[]{try{return JSON.parse(localStorage.getItem('kh_accounts')||'[]')}catch{return[]}}
const savedAccounts=ref<SwitchAccount[]>(readSavedAccounts())
const testAccounts=computed(()=>{const merged=new Map<string,SwitchAccount>();builtinAccounts.forEach(item=>merged.set(item.username,item));savedAccounts.value.forEach(item=>merged.set(item.username,{...merged.get(item.username),...item}));return [...merged.values()].slice(0,2)})
const visibleAccounts=computed(()=>user.value&&user.value.role!=='admin'?[{username:user.value.username,name:user.value.display_name,role:user.value.role,token:token.value}]:testAccounts.value)
const pages:any={
  search:defineAsyncComponent(()=>import('./views/SearchView.vue')),
  qa:defineAsyncComponent(()=>import('./views/ChatView.vue')),
  graph:defineAsyncComponent(()=>import('./views/GraphView.vue')),
  ingest:defineAsyncComponent(()=>import('./views/IngestView.vue')),
  assets:defineAsyncComponent(()=>import('./views/AssetsView.vue')),
  apps:defineAsyncComponent(()=>import('./views/AppsView.vue')),
  permissions:defineAsyncComponent(()=>import('./views/PermissionsView.vue')),
}
const titles:any={search:'统一检索',qa:'智能问答',graph:'知识图谱',ingest:'知识写入',assets:'知识资产',apps:'系统应用',permissions:'权限管理'}
const menus=[['知识服务',[['search','Search','统一检索'],['qa','ChatDotRound','智能问答'],['graph','Share','知识图谱']]],['知识治理',[['ingest','UploadFilled','知识写入'],['assets','FolderOpened','知识资产']]],['系统',[['apps','Grid','系统应用'],['permissions','Lock','权限管理']]]]
const current=computed(()=>pages[page.value])
async function loadMe(){try{user.value=await getMe()}catch{logout()}}
function rememberAccount(account:SwitchAccount){savedAccounts.value=[account,...savedAccounts.value.filter(item=>item.username!==account.username)].slice(0,10);localStorage.setItem('kh_accounts',JSON.stringify(savedAccounts.value))}
async function submit(){loading.value=true;try{const data=await login(username.value,password.value);localStorage.setItem('kh_token',data.access_token);token.value=data.access_token;rememberAccount({username:data.user.username,name:data.user.display_name,role:data.user.role,token:data.access_token});await loadMe()}catch(e:any){ElMessage.error(e.response?.data?.detail||'登录失败')}finally{loading.value=false}}
async function switchTestAccount(account:SwitchAccount){username.value=account.username;if(account.token){localStorage.setItem('kh_token',account.token);token.value=account.token;await loadMe()}else{password.value='Admin@123';await submit()}if(token.value){page.value='search';ElMessage.success(`已切换至${account.name}`)}}
function removeSavedAccount(account:SwitchAccount){savedAccounts.value=savedAccounts.value.filter(item=>item.username!==account.username);localStorage.setItem('kh_accounts',JSON.stringify(savedAccounts.value))}
function logout(){localStorage.removeItem('kh_token');token.value='';user.value=null}
async function checkHealth(){try{const r=await fetch('/health/ready');const data=await r.json();health.value=data.status==='ready'?'ok':'degraded'}catch{health.value='offline'}}
onMounted(()=>{if(token.value)loadMe();checkHealth();healthTimer=window.setInterval(checkHealth,30000);window.addEventListener('auth-expired',logout)})
onBeforeUnmount(()=>{if(healthTimer)clearInterval(healthTimer);window.removeEventListener('auth-expired',logout)})
</script>

<template>
  <div v-if="!token" class="login-page">
    <section class="brand-panel"><div class="brand-mark">AI</div><h1>AI Agent<br>企业平台</h1><p>连接企业知识、智能问答、自动化流程与业务应用。</p><div class="features"><span>权限隔离</span><span>智能检索</span><span>全程溯源</span></div></section>
    <section class="login-panel"><el-card class="login-card"><h2>欢迎登录 AI Agent 企业平台</h2><p>AI Agent 企业平台</p><el-form @submit.prevent="submit"><el-form-item><el-input v-model="username" size="large" placeholder="账号" :prefix-icon="Icons.User"/></el-form-item><el-form-item><el-input v-model="password" size="large" type="password" show-password placeholder="密码" :prefix-icon="Icons.Lock" @keyup.enter="submit"/></el-form-item><el-button type="primary" size="large" :loading="loading" native-type="submit">登录</el-button></el-form></el-card></section>
  </div>
  <el-container v-else class="app-shell">
    <el-aside width="226px" class="sidebar"><div class="logo"><b>AI</b><span>AI Agent 企业平台</span></div><el-menu :default-active="page" @select="page=$event" background-color="transparent" text-color="#cbd7ee" active-text-color="#fff">
      <template v-for="group in menus"><div class="menu-group">{{group[0]}}</div><template v-for="item in group[1]"><el-menu-item v-if="item[0]!=='permissions'||user?.role==='admin'" :index="item[0]"><el-icon><component :is="Icons[item[1] as keyof typeof Icons]"/></el-icon><span>{{item[2]}}</span></el-menu-item></template></template>
    </el-menu></el-aside>
    <el-container><el-header class="topbar"><div><h3>{{titles[page]}}</h3></div><div class="top-actions"><el-tag :type="health==='ok'?'success':health==='degraded'?'warning':'danger'" effect="plain">{{health==='ok'?'服务正常':health==='degraded'?'部分服务降级':'服务离线'}}</el-tag><el-popover placement="bottom-end" :width="286" trigger="click" popper-class="account-popper"><template #reference><el-avatar size="small" class="top-account">{{user?.display_name?.[0]}}</el-avatar></template><div class="account-switch"><div class="switch-title"><b>切换账号</b><span>选择账号快速进入</span></div><button v-for="account in visibleAccounts" :key="account.username" class="quick-account" @click="switchTestAccount(account)"><span class="account-letter" :class="{current:user?.username===account.username}">{{account.name[0]}}</span><span class="account-name">{{account.name}}</span><i v-if="user?.username===account.username">当前</i><button v-if="savedAccounts.some(item=>item.username===account.username)" class="account-remove" @click.stop="removeSavedAccount(account)">删除</button><el-icon v-else><Icons.ArrowRight/></el-icon></button><div class="switch-separator"></div><button class="login-more" @click="logout"><span class="plus-icon">＋</span><b>登录更多账号</b></button><button class="logout-more" @click="logout"><span class="logout-icon">↪</span><b>退出登录</b></button></div></el-popover></div></el-header><el-main class="main"><Suspense><component :is="current"/><template #fallback><div class="page-loading"><el-skeleton :rows="8" animated/></div></template></Suspense></el-main></el-container>
  </el-container>
</template>

<style>
.account-popper.el-popover{padding:8px 0!important;border:1px solid #e5eaf2!important;border-radius:15px!important;box-shadow:0 16px 42px rgba(29,48,82,.18)!important;overflow:hidden}.account-switch{display:grid}.switch-title{display:grid;gap:2px;padding:10px 17px 9px}.switch-title b{color:#223654;font-size:15px}.switch-title span{color:#98a3b4;font-size:11px}.quick-account,.login-more{display:flex;align-items:center;width:100%;border:0;background:#fff;cursor:pointer;text-align:left}.quick-account{gap:12px;min-height:54px;padding:8px 17px;transition:.16s}.quick-account:hover{background:#f3f7fd}.account-letter{width:36px;height:36px;flex:none;display:grid;place-items:center;border-radius:50%;background:linear-gradient(145deg,#5b92f4,#356fd8);color:#fff;font-size:15px;font-weight:700;box-shadow:0 4px 10px rgba(53,111,216,.2)}.account-letter.current{box-shadow:0 0 0 3px #d9e8ff,0 4px 10px rgba(53,111,216,.2)}.quick-account:nth-of-type(2) .account-letter{background:linear-gradient(145deg,#29b994,#168b70)}.quick-account:nth-of-type(3) .account-letter{background:linear-gradient(145deg,#8b78ed,#6754ca)}.quick-account:nth-of-type(4) .account-letter{background:linear-gradient(145deg,#ee9c50,#d97722)}.account-name{flex:1;color:#2b3d58;font-size:14px;font-weight:600}.quick-account i{padding:3px 6px;border-radius:8px;background:#e8f1ff;color:#2763c5;font-size:10px;font-style:normal}.quick-account>.el-icon{color:#b0bac8;font-size:13px}.switch-separator{height:1px;margin:6px 0;background:#e8ecf2}.login-more{gap:12px;padding:10px 17px 12px;color:#2b3d58;font-size:14px}.login-more:hover{background:#f5f7fa}.plus-icon{width:36px;height:36px;display:grid;place-items:center;border-radius:50%;background:#f0f3f7;color:#69768a;font-size:23px;font-weight:300}.login-more b{font-weight:600}
.top-account{cursor:pointer;background:linear-gradient(145deg,#5b8ff5,#315fd2)!important;color:#fff;box-shadow:0 3px 10px rgba(49,95,210,.3);border:2px solid #fff;outline:1px solid #dce7fb}.account-remove{border:0;background:transparent;color:#c47b85;font-size:11px;cursor:pointer;padding:3px 5px}.account-remove:hover{color:#d33;background:#fff0f2;border-radius:5px}.logout-more{display:flex;align-items:center;gap:12px;width:100%;padding:8px 17px 11px;border:0;background:#fff;color:#d05a63;cursor:pointer;font-size:14px;text-align:left}.logout-more:hover{background:#fff5f5}.logout-icon{width:36px;height:36px;display:grid;place-items:center;border-radius:50%;background:#fff0f1;font-size:20px}
</style>
<style>
/* restore the previous login layout */
.login-page{margin:0;min-height:100vh;grid-template-columns:1.15fr .85fr;border-radius:0;box-shadow:none}
.brand-panel{padding:11vh 9vw;border-radius:0}
.brand-panel:before{display:none}
.brand-panel:after{width:420px;height:420px;right:-150px;bottom:-150px;border-color:#72c9ff55}
.login-panel{border-radius:0;padding:48px;background:transparent}
.login-card{width:min(450px,100%);padding:30px!important;border-radius:24px!important}
.login-card h2{font-size:25px;line-height:1.35}
.login-card>div>p{font-size:13px;margin-bottom:28px}
.login-card :deep(.el-input__wrapper){min-height:46px;border-radius:11px}
.login-card .el-button{height:46px;border-radius:11px;font-size:15px;margin-top:0}
.login-card:after{display:none}
.login-card .el-form:before{display:none}
@media(max-width:800px){.login-page{margin:0;min-height:100vh;border-radius:0;grid-template-columns:1fr}.brand-panel{display:flex;border-radius:0;padding:56px 32px 38px}.login-panel{border-radius:0;padding:24px}.login-card{padding:24px!important}.brand-panel h1{font-size:38px;margin-top:28px}}
</style>
<style>
.login-page{position:relative;isolation:isolate;background:#f6f9ff;overflow:hidden}.login-page:before{content:"";position:absolute;inset:0;pointer-events:none;background:radial-gradient(circle at 82% 18%,#dceaff 0,transparent 28%),radial-gradient(circle at 18% 88%,#e8f1ff 0,transparent 30%)}.brand-panel{z-index:1;display:flex;flex-direction:column;justify-content:center;padding:11vh 9vw;background:radial-gradient(circle at 78% 18%,#5f9bff 0,transparent 27%),linear-gradient(145deg,#071d48,#124494 62%,#2875ed);box-shadow:18px 0 55px #183e8026}.brand-mark{width:76px;height:76px;border-radius:22px;font-size:34px;letter-spacing:-2px;box-shadow:0 16px 35px #00173c66}.brand-panel h1{margin:42px 0 20px;font-size:52px;letter-spacing:1px}.brand-panel p{font-size:16px;max-width:500px;color:#e5efff}.features{margin-top:34px}.features span{font-size:13px;padding:9px 15px;background:#ffffff18;backdrop-filter:blur(8px)}.login-panel{z-index:1;padding:48px}.login-card{width:min(450px,100%);padding:30px!important;border-radius:24px!important;background:#fffffff2!important;box-shadow:0 24px 70px #31588b26!important}.login-card h2{font-size:25px;letter-spacing:.3px}.login-card>div>p{font-size:13px;margin-bottom:28px}.login-card .el-form-item{margin-bottom:18px}.login-card :deep(.el-input__wrapper){min-height:46px;border-radius:11px;box-shadow:0 0 0 1px #dce5f2 inset!important}.login-card :deep(.el-input__wrapper.is-focus){box-shadow:0 0 0 1px #377af0 inset,0 0 0 4px #377af01a!important}.login-card .el-button{height:46px;border-radius:11px;font-size:15px;box-shadow:0 8px 18px #2b70e83d}.login-card .el-button:hover{transform:translateY(-1px);box-shadow:0 11px 24px #2b70e84d}@media(max-width:800px){.login-panel{padding:24px}.login-card{padding:24px!important}}
.login-page{margin:14px;min-height:calc(100vh - 28px);grid-template-columns:58% 42%;border-radius:28px;box-shadow:0 18px 55px rgba(24,61,120,.16)}.brand-panel{padding:10vh 9vw;border-radius:28px 0 0 28px}.brand-panel:before{content:"";position:absolute;width:680px;height:260px;left:-80px;bottom:-75px;border-radius:50%;background:linear-gradient(180deg,#42baff55,#1265e5);transform:rotate(-8deg);box-shadow:0 -18px 60px #54c9ff36}.brand-panel:after{width:520px;height:520px;right:-170px;bottom:-180px;border-color:#72c9ff66}.login-panel{background:linear-gradient(145deg,#f4f8ff,#e6efff);border-radius:0 28px 28px 0;padding:40px}.login-card{width:min(520px,100%);padding:48px 46px!important;border-radius:28px!important}.login-card h2{font-size:29px;line-height:1.35}.login-card>div>p{font-size:15px;margin-bottom:34px}.login-card :deep(.el-input__wrapper){min-height:54px;border-radius:10px}.login-card .el-button{height:54px;border-radius:12px;font-size:18px;margin-top:8px}.login-card:after{content:"";display:block;height:8px;width:150px;margin:22px auto -26px;border-radius:10px;background:#e8f1ff}@media(max-width:800px){.login-page{margin:0;min-height:100vh;border-radius:0;grid-template-columns:1fr}.brand-panel{display:flex;border-radius:0;padding:56px 32px 38px}.login-panel{border-radius:0;padding:28px 20px}.login-card{padding:30px 24px!important}.brand-panel h1{font-size:38px;margin-top:28px}}
.login-card .el-form:before{content:"✓  记住我";display:block;width:max-content;margin:-2px 0 10px;color:#42546f;font-size:14px;font-weight:500;letter-spacing:.2px}
.login-page{margin:0;min-height:100vh;grid-template-columns:1.15fr .85fr;border-radius:0;box-shadow:none}.brand-panel{padding:11vh 9vw;border-radius:0}.brand-panel:before{display:none}.brand-panel:after{width:420px;height:420px;right:-150px;bottom:-150px;border-color:#72c9ff55}.login-panel{border-radius:0;padding:48px;background:transparent}.login-card{width:min(450px,100%);padding:30px!important;border-radius:24px!important}.login-card h2{font-size:25px;line-height:1.35}.login-card>div>p{font-size:13px;margin-bottom:28px}.login-card :deep(.el-input__wrapper){min-height:46px;border-radius:11px}.login-card .el-button{height:46px;border-radius:11px;font-size:15px;margin-top:0}.login-card:after{display:none}.login-card .el-form:before{display:none}
</style>
