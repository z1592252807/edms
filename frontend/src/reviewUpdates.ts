import {api} from './api'
import type {Approval} from './types'
const active=new Set<string>()
function notify(approval:Approval){window.dispatchEvent(new CustomEvent('edms:review-updated',{detail:approval}))}
export function trackReview(initial:Approval){
 notify(initial)
 if(initial.sync_status==='ready'||active.has(initial.id))return
 active.add(initial.id)
 const deadline=Date.now()+10*60*1000
 async function check(){try{const current=await api<Approval>('approvals/'+initial.id+'/');notify(current);if(current.sync_status==='ready'){active.delete(initial.id);return}}catch{}
 if(Date.now()<deadline)setTimeout(check,2000);else active.delete(initial.id)}
 setTimeout(check,500)
}
