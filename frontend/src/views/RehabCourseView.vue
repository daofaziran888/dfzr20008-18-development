<template>
  <section class="page" data-module="rehab_course">
    <header class="page-head">
      <div>
        <h2>康复训练 · 辅具课程核对</h2>
        <p class="page-desc">
          排课员安排课程时关联移库交接清单并申请具体辅具；只有完成出库的辅具才能确认需要它的课程。
          一台辅具移库完成后只能由一个库位发给训练。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" @click="reload">刷新核对结果</button>
      </div>
    </header>

    <p v-if="message" class="page-desc" :class="{ 'error-text': !lastOk }">{{ message }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">可确认课程（辅具已出库）</span>
        <strong class="stat-value">{{ overview.confirmable_courses.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">被阻塞课程（等待交割）</span>
        <strong class="stat-value">{{ overview.blocked_courses.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">仍有未办交割的辅具</span>
        <strong class="stat-value">{{ overview.open_move_items.length }}</strong>
      </article>
    </div>

    <div v-if="overview.open_move_items.length" class="batch-card">
      <strong>未办交割设备核对</strong>
      <table class="data-table">
        <thead>
          <tr><th>移库清单</th><th>设备编号</th><th>当前状态</th><th>原库位</th><th>新库位</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in overview.open_move_items" :key="`${item.list_code}-${item.device_id}`">
            <td>{{ item.list_code }}</td>
            <td>{{ item.device_code }}</td>
            <td><span class="tag tag-warn">{{ item.state }}</span></td>
            <td>{{ item.from }}</td>
            <td>{{ item.to }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3 class="block-title">课程与辅具交割对照</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>课程编号</th><th>训练项目</th><th>上课时段</th><th>课程状态</th>
          <th>申请辅具</th><th>移库交割状态</th><th>当前库位</th><th>排课操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in courses" :key="String(row.course_id)" :data-testid="`course-row-${row.course_id}`">
          <td>{{ row.course_code }}</td>
          <td>{{ row.训练项目 }}</td>
          <td>{{ row.上课时段 || '—' }}</td>
          <td><span class="tag" :class="courseTag(row.课程状态)">{{ row.课程状态 }}</span></td>
          <td>{{ row.device_code || '未申请' }}</td>
          <td>
            <span class="tag" :class="dispatchTag(row.move_state)">{{ row.move_state }}</span>
          </td>
          <td>{{ row.location || '—' }}</td>
          <td class="row-actions">
            <template v-if="row.课程状态 !== '已确认'">
              <button class="link" type="button" @click="openApply(row)">申请/更换辅具</button>
              <button
                class="link"
                type="button"
                :disabled="!row.can_confirm"
                :data-testid="`confirm-course-${row.course_id}`"
                @click="confirm(row.course_id)"
              >
                确认课程
              </button>
            </template>
            <span v-else class="muted small">已确认，辅具已锁定给本节课</span>
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showApply" class="modal-backdrop" data-testid="apply-modal">
      <form class="modal" @submit.prevent="submitApply">
        <h3>为课程 {{ applyForm.courseCode }} 申请辅具</h3>
        <label class="create-field">
          <span>选择辅具（仅可选择移库清单上或在库设备）</span>
          <select v-model.number="applyForm.deviceId" data-testid="apply-device-select" required>
            <option v-for="device in availableDevices" :key="String(device.id)" :value="Number(device.id)">
              {{ device.登记编号 }} ｜ {{ device.设备名称 }} {{ device.设备型号 }} ｜ 库位：{{ device.库位 }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>关联移库交接清单ID（设备已在清单上时自动带出，可留空）</span>
          <input v-model.number="applyForm.moveListId" type="number" min="0" placeholder="如 1" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showApply = false">取消</button>
          <button class="btn primary" data-testid="submit-apply" type="submit">提交申请</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  applyDeviceForCourse,
  confirmRehabCourse,
  dispatchOverview,
  listCourses,
  listEntries,
  type CourseDispatchRow,
  type DispatchOverview,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const emptyOverview: DispatchOverview = {
  confirmable_courses: [],
  blocked_courses: [],
  open_move_items: [],
}

const courses = ref<CourseDispatchRow[]>([])
const overview = ref<DispatchOverview>(emptyOverview)
const availableDevices = ref<EntryRow[]>([])
const message = ref('')
const lastOk = ref(true)
const showApply = ref(false)
const applyForm = ref({ courseId: 0, courseCode: '', deviceId: 0, moveListId: 0 })

function notify(ok: boolean, text: string) {
  lastOk.value = ok
  message.value = text
}

function courseTag(status: string): string {
  if (status === '已确认') return 'tag-ok'
  if (status === '待辅具交割') return 'tag-warn'
  return 'tag-info'
}

function dispatchTag(state: string): string {
  if (state === '已签收' || state === '已出库') return 'tag-ok'
  if (state === '待出库' || state.startsWith('已暂扣')) return 'tag-warn'
  return ''
}

async function reload() {
  const [coursePayload, overviewPayload, devicePayload] = await Promise.all([
    listCourses(),
    dispatchOverview(),
    listEntries('device_mgr', {}),
  ])
  courses.value = coursePayload.items
  overview.value = overviewPayload
  availableDevices.value = devicePayload.items
}

function openApply(row: CourseDispatchRow) {
  const linked = availableDevices.value.find((device) => Number(device.id) === row.device_id)
  applyForm.value = {
    courseId: row.course_id,
    courseCode: row.course_code,
    deviceId: row.device_id || Number(availableDevices.value[0]?.id ?? 0),
    moveListId: Number(linked?.移库清单ID ?? 0),
  }
  showApply.value = true
}

async function submitApply() {
  const result = await applyDeviceForCourse(
    applyForm.value.courseId,
    applyForm.value.deviceId,
    applyForm.value.moveListId || undefined,
  )
  notify(result.ok, result.message)
  if (result.ok) {
    showApply.value = false
    await reload()
  }
}

async function confirm(courseId: number) {
  const result = await confirmRehabCourse(courseId)
  notify(result.ok, result.message)
  await reload()
}

onMounted(reload)
</script>
