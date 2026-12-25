<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {api} from '../api'
import type {Person} from '../types'
defineProps<{modelValue:number[]}>()
const emit=defineEmits<{(e:'update:modelValue',value:number[]):void}>()
const people=ref<Person[]>([]),error=ref('')
onMounted(async()=>{try{people.value=await api<Person[]>('directory/')}catch(e){error.value=(e as Error).message}})
</script>
<template><el-select :model-value="modelValue" multiple filterable clearable class="full-width" placeholder="搜索姓名或账号，支持多选" @update:model-value="emit('update:modelValue',$event)"><el-option v-for="p in people" :key="p.id" :label="p.name+' · '+p.username" :value="p.id"/><el-option v-for="id in modelValue.filter(id=>!people.some(p=>p.id===id))" :key="'inactive-'+id" :label="'停用或不可用账号 #'+id" :value="id" disabled/></el-select><small v-if="error" role="alert">{{error}}</small></template>
