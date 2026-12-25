<script setup lang="ts">
import {ref,watch,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import {api} from '../api'
import type {Project,Page} from '../types'
const props=withDefaults(defineProps<{modelValue?:number|null;placeholder?:string;clearable?:boolean}>(),{placeholder:'搜索项目编号或名称',clearable:false})
const emit=defineEmits<{ 'update:modelValue':[value:number|null];change:[] }>()
const options=ref<Project[]>([]),selected=ref<Project|null>(null),loading=ref(false),query=ref(''),page=ref(1),hasMore=ref(false)
let request=0
async function search(q:string,append=false){const token=++request;query.value=q;if(!append)page.value=1;loading.value=true;try{const data=await api<Page<Project>>('projects/?'+new URLSearchParams({q,page:String(page.value)}));if(token!==request)return;options.value=append?[...options.value,...data.results]:data.results;hasMore.value=!!data.next}catch(e){if(token===request)ElMessage.error((e as Error).message)}finally{if(token===request)loading.value=false}}
async function resolve(){if(!props.modelValue){selected.value=null;return}const id=props.modelValue;try{const item=await api<Project>('projects/'+id+'/');if(props.modelValue===id)selected.value=item}catch(e){ElMessage.error((e as Error).message)}}
function change(value:number|undefined){selected.value=options.value.find(p=>p.id===value)||selected.value;emit('update:modelValue',value??null);emit('change')}
function visible(open:boolean){if(open)search('' )}
function more(){page.value++;search(query.value,true)}
watch(()=>props.modelValue,resolve)
onMounted(()=>{resolve();search('')})
</script>
<template><el-select :model-value="modelValue" filterable remote :remote-method="search" :loading="loading" :clearable="clearable" :placeholder="placeholder" aria-label="搜索项目编号或名称" style="width:100%" @change="change" @visible-change="visible"><el-option v-if="selected&&!options.some(p=>p.id===selected!.id)" :value="selected.id" :label="selected.code+' · '+selected.name"/><el-option v-for="p in options" :key="p.id" :value="p.id" :label="p.code+' · '+p.name"/><template #footer><el-button v-if="hasMore" text :disabled="loading" @click="more">加载更多项目</el-button><span v-else class="muted">按项目编号或名称搜索已有项目</span></template></el-select></template>
