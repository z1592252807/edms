import {createRouter,createWebHashHistory} from 'vue-router'
const Login=()=>import('./views/Login.vue')
const Projects=()=>import('./views/Projects.vue')
const Documents=()=>import('./views/Documents.vue')
const DocumentDetail=()=>import('./views/DocumentDetail.vue')
const Approvals=()=>import('./views/Approvals.vue')
const Audit=()=>import('./views/Audit.vue')
const Settings=()=>import('./views/Settings.vue')
const Account=()=>import('./views/Account.vue')
import {useAuth} from './store'
export const router=createRouter({history:createWebHashHistory(),routes:[
 {path:'/login',component:Login},{path:'/',redirect:'/documents'},
 {path:'/documents',component:Documents},{path:'/documents/:id',component:DocumentDetail},
 {path:'/projects',redirect:'/settings?tab=projects'},{path:'/approvals',component:Approvals},{path:'/audit',component:Audit},
 {path:'/settings',component:Settings},{path:'/account',component:Account},
 {path:'/:pathMatch(.*)*',redirect:'/documents'}
]})
router.beforeEach(async to=>{const auth=useAuth();if(!auth.ready)await auth.restore();if(!auth.user&&to.path!='/login')return '/login';if(auth.user&&to.path==='/login')return '/documents';if(to.meta.admin&&!auth.user?.is_staff)return '/documents'})
