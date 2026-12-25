import {createApp,h} from 'vue'
import {createPinia} from 'pinia'
import {
 ElConfigProvider,ElAlert,ElButton,ElDialog,ElEmpty,ElForm,ElFormItem,ElIcon,ElInput,ElInputNumber,ElSlider,ElCheckbox,ElCheckboxGroup,ElTooltip,
 ElLoading,ElOption,ElPagination,ElPopover,ElRadio,ElRadioButton,ElRadioGroup,
 ElSelect,ElSwitch,ElTable,ElTableColumn,ElTabPane,ElTabs,ElTag,
} from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import {router} from './router'
const app=createApp({render:()=>h(ElConfigProvider,{locale:zhCn},()=>h(App))})
app.use(createPinia()).use(router).use(ElLoading)
for(const component of [ElAlert,ElButton,ElDialog,ElEmpty,ElForm,ElFormItem,ElIcon,ElInput,ElInputNumber,ElSlider,ElCheckbox,ElCheckboxGroup,ElTooltip,
 ElOption,ElPagination,ElPopover,ElRadio,ElRadioButton,ElRadioGroup,
 ElSelect,ElSwitch,ElTable,ElTableColumn,ElTabPane,ElTabs,ElTag])app.use(component)
app.mount('#app')
