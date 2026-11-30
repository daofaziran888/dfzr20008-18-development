import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import DeviceMoveView from '@/views/DeviceMoveView.vue'
import RehabCourseView from '@/views/RehabCourseView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/device-move', name: 'device-move', component: DeviceMoveView },
    { path: '/rehab-courses', name: 'rehab-courses', component: RehabCourseView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
