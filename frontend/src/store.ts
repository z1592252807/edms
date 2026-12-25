import {defineStore} from 'pinia'
import {ref} from 'vue'
import {api,post,prepareCsrf} from './api'
import type {User} from './types'
export const useAuth=defineStore('auth',()=>{
 const user=ref<User|null>(null),ready=ref(false)
 async function restore(){try{user.value=await api<User>('auth/me/')}catch{user.value=null}finally{ready.value=true}}
 async function login(username:string,password:string,auth_source:string='local'){await prepareCsrf();await post('auth/login/',{username,password,auth_source});await restore();await prepareCsrf()}
 async function logout(){await post('auth/logout/');user.value=null;await prepareCsrf()}
 return {user,ready,restore,login,logout}
})
