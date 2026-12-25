<script setup lang="ts">
import {computed} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {ElMessage} from 'element-plus'
import {Document,Checked,FolderOpened,Setting,Clock,User,SwitchButton} from '@element-plus/icons-vue'
import {useAuth} from './store'
const auth=useAuth(),route=useRoute(),router=useRouter()
const title=computed(()=>route.path.startsWith('/approvals')?'审批中心':route.path.startsWith('/projects')?'项目管理':route.path.startsWith('/audit')?'操作审计':route.path.startsWith('/settings')?'基础设置':route.path.startsWith('/account')?'个人设置':'文档中心')
async function logout(){try{await auth.logout();await router.push('/login')}catch(e){ElMessage.error((e as Error).message)}}
</script>
<template>
 <router-view v-if="route.path==='/login'"/>
 <div v-else class="workspace">
  <aside class="sidebar">
   <router-link to="/documents" class="brand"><span class="brand-mark">E</span><div><strong>EDMS</strong><small>研发设计文档管理</small></div></router-link>
   <div class="nav-label">工作空间</div>
   <nav aria-label="主导航">
    <router-link to="/documents" :class="{active:route.path.startsWith('/documents')}"><el-icon><Document/></el-icon>文档中心</router-link>
    <router-link to="/approvals"><el-icon><Checked/></el-icon>审批中心</router-link>
    <router-link to="/audit"><el-icon><Clock/></el-icon>操作审计</router-link>
    <router-link to="/settings"><el-icon><Setting/></el-icon>基础设置</router-link>
   </nav>
   <div class="sidebar-bottom"><span class="online-dot"></span>企业文档工作空间<p>让设计有据可查，让版本井然有序。</p></div>
  </aside>
  <div class="main-area">
   <header class="topbar"><div class="breadcrumb">工作空间 <span>/</span> <strong>{{title}}</strong></div><div class="user-menu"><router-link to="/account"><el-icon><User/></el-icon>{{auth.user?.first_name||auth.user?.username}}</router-link><el-button text aria-label="退出登录" @click="logout"><el-icon><SwitchButton/></el-icon></el-button></div></header>
   <main class="page"><router-view/></main>
   <footer class="page-footer">EDMS <span>企业研发设计文档管理系统</span></footer>
  </div>
 </div>
</template>
