const BASE='/api/v1/'
export class ApiError extends Error {constructor(message:string,public status:number){super(message)}}
function detail(value:unknown):string {
 if(typeof value==='string')return value
 if(Array.isArray(value))return value.map(detail).join('；')
 if(value&&typeof value==='object')return Object.entries(value).map(([key,val])=>`${key==='detail'?'':key+'：'}${detail(val)}`).join('；')
 return '请求未完成，请重试。'
}
function csrfCookie(){return document.cookie.split('; ').find(v=>v.startsWith('csrftoken='))?.split('=')[1]||''}
export async function api<T=unknown>(path:string,options:RequestInit={}):Promise<T>{
 const method=options.method||'GET',headers=new Headers(options.headers)
 if(options.body&&!(options.body instanceof FormData))headers.set('Content-Type','application/json')
 if(!['GET','HEAD','OPTIONS'].includes(method))headers.set('X-CSRFToken',decodeURIComponent(csrfCookie()))
 const response=await fetch(BASE+path,{...options,headers,credentials:'same-origin'})
 if(!response.ok){const data=await response.json().catch(()=>({detail:'服务连接失败。'}));throw new ApiError(detail(data),response.status)}
 return response.status===204?undefined as T:await response.json()
}
export async function prepareCsrf(){await api('auth/csrf/')}
export function post<T=unknown>(path:string,body:unknown={}){return api<T>(path,{method:'POST',body:JSON.stringify(body)})}
export const date=(value:string)=>new Intl.DateTimeFormat('zh-CN',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value))
export const size=(bytes:number)=>bytes>=1048576?`${(bytes/1048576).toFixed(1)} MB`:`${Math.ceil(bytes/1024)} KB`
export const statusLabels:Record<string,string>={draft:'草稿',in_review:'审批中',approved:'已批准',released:'已发布',archived:'已归档',pending:'审批中',rejected:'已退回',cancelled:'已撤回'}
export const visibilityLabels:Record<string,string>={project:'项目参与人员',approval:'审批流程参与人员',company:'全公司人员',private:'指定人员',department:'本部门'}
export async function download(path:string,filename:string){
 const response=await fetch(BASE+path,{credentials:'same-origin'})
 if(!response.ok){throw new ApiError(detail(await response.json().catch(()=>({detail:'下载失败。'}))),response.status)}
 const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download=response.headers.get('Content-Type')==='application/pdf'?filename.replace(/\.[^.]+$/,'.pdf'):filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)
 return response.headers.get('X-EDMS-Signature-Unavailable')==='1'
}
