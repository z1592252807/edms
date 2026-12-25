<script setup lang="ts">
import {ref,onMounted,watch} from 'vue'
import {api,post} from '../api'
import {ElMessage} from 'element-plus'
import type {Person} from '../types'
interface Row{user:number;username:string;name:string;permissions:string[];source:string;overridden:boolean;locked:boolean;pending_release:boolean;workflow_access:boolean}
const props=defineProps<{document:string;canManage:boolean;refresh:number}>(),emit=defineEmits<{(e:'updated'):void}>()
const rows=ref<Row[]>([]),people=ref<Person[]>([]),chosen=ref<number>(),permissions=ref(['view','download','upgrade']),busy=ref(false),error=ref('')
const options=[{value:'manage',label:'管理'},{value:'view',label:'查看'},{value:'download',label:'下载'},{value:'upgrade',label:'升版'},{value:'delete',label:'删除'}]
function selection(values:string[]){return values.includes('manage')?options.map(p=>p.value):values}
async function load(){try{rows.value=await api<Row[]>('documents/'+props.document+'/grants/');people.value=await api<Person[]>('directory/')}catch(e){error.value=(e as Error).message}}
async function save(user:number,values:string[]){busy.value=true;try{await post('documents/'+props.document+'/grants/',{user,permissions:values});await load();emit('updated');ElMessage.success('授权已更新')}catch(e){ElMessage.error((e as Error).message)}finally{busy.value=false}}
async function restore(user:number){busy.value=true;try{await api('documents/'+props.document+'/grants/',{method:'DELETE',body:JSON.stringify({user})});await load();emit('updated');ElMessage.success('已恢复范围默认授权')}catch(e){ElMessage.error((e as Error).message)}finally{busy.value=false}}
watch(()=>props.refresh,load)
onMounted(load)
</script>
<template><div class="grant-intro"><el-button text @click="load">刷新授权</el-button><el-alert v-if="error" :title="error" type="error"/><p class="notice grant-note">范围内成员默认具有查看、下载、升版权限，发布后生效。个人覆盖授权优先；空权限可停止其范围访问。管理为最高权限，勾选即包含其余全部权限。负责人、管理员权限固定，审批人保留审批所需的查看权限。</p></div><div v-if="canManage" class="filterbar"><el-select v-model="chosen" filterable placeholder="选择其他成员"><el-option v-for="p in people" :key="p.id" :label="p.name+' · '+p.username" :value="p.id"/></el-select><el-checkbox-group v-model="permissions" @change="permissions=selection($event as string[])"><el-checkbox v-for="p in options" :key="p.value" :value="p.value" :disabled="busy||(p.value!=='manage'&&permissions.includes('manage'))">{{p.label}}</el-checkbox></el-checkbox-group><el-button type="primary" :disabled="!chosen||busy" @click="chosen&&save(chosen,permissions)">保存授权</el-button></div><el-table :data="rows"><el-table-column label="成员" min-width="170"><template #default="{row}">{{row.name}}<small class="muted"> · {{row.username}}</small></template></el-table-column><el-table-column label="来源" min-width="130"><template #default="{row}">{{row.source}}<small v-if="row.pending_release" class="muted">（待发布）</small></template></el-table-column><el-table-column label="权限" min-width="460"><template #default="{row}"><el-checkbox-group v-model="row.permissions" :disabled="!canManage||row.locked||busy" @change="row.permissions=selection($event as string[])"><el-checkbox v-for="p in options" :key="p.value" :value="p.value" :disabled="!canManage||row.locked||busy||(p.value!=='manage'&&row.permissions.includes('manage'))">{{p.label}}</el-checkbox></el-checkbox-group></template></el-table-column><el-table-column v-if="canManage" label="操作" min-width="160"><template #default="{row}"><template v-if="!row.locked"><el-button text type="primary" :disabled="busy" @click="save(row.user,row.permissions)">保存</el-button><el-button v-if="row.overridden" text :disabled="busy" @click="restore(row.user)">恢复范围默认</el-button></template><span v-else class="muted">固定权限</span></template></el-table-column></el-table></template>

<style scoped>
.grant-intro{padding:16px 20px}
.grant-note{margin:8px 0 0}
.grant-intro>.el-button{padding-inline:0}
</style>
