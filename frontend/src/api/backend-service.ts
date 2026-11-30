import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ============================================================================
// 辅具批量移库 / 库存台账 / 康复课程联动
// ============================================================================

async function postBusiness<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as T
}

async function getBusiness<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw new Error('业务数据读取失败')
  return (await response.json()) as T
}

export type BusinessResult = {
  ok: boolean
  message: string
  idempotent?: boolean
  entry?: Record<string, unknown>
  batch?: Record<string, unknown>
  ledger?: Record<string, unknown>
  results?: BusinessResult[]
  blocked_device?: Record<string, unknown>
}

export function createMoveBatch(
  deviceIds: number[],
  targetLocation: string,
  keeper: string,
  remark: string,
): Promise<BusinessResult> {
  return postBusiness('/api/business/device-move/batches', {
    device_ids: deviceIds,
    target_location: targetLocation,
    keeper,
    remark,
  })
}

export function listMoveBatches(): Promise<{ items: EntryRow[]; total: number }> {
  return getBusiness('/api/business/device-move/batches')
}

export function getMoveBatch(batchId: number): Promise<{ batch: EntryRow; items: EntryRow[] }> {
  return getBusiness(`/api/business/device-move/batches/${batchId}`)
}

export function dispatchMoveItem(batchId: number, deviceId: number, handler: string): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/dispatch`, { device_id: deviceId, handler })
}

export function retryDispatch(batchId: number, handler: string): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/retry-dispatch`, { device_id: 0, handler })
}

export function suspendMoveItem(batchId: number, deviceId: number, reason: string): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/suspend`, { device_id: deviceId, reason })
}

export function supplementPickup(
  batchId: number,
  deviceId: number,
  handler: string,
  note: string,
): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/supplement-pickup`, {
    device_id: deviceId,
    handler,
    note,
  })
}

export function receiveMoveItem(batchId: number, deviceId: number, handler: string): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/receive`, { device_id: deviceId, handler })
}

export function receiveMoveBatch(batchId: number, handler: string): Promise<BusinessResult> {
  return postBusiness(`/api/business/device-move/batches/${batchId}/receive-all`, { device_id: 0, handler })
}

export function listLedger(deviceId?: number): Promise<{ items: EntryRow[]; total: number }> {
  const query = deviceId ? `?device_id=${deviceId}` : ''
  return getBusiness(`/api/business/device-ledger${query}`)
}

export function recordLedgerIssue(
  deviceId: number,
  handler: string,
  result: string,
  elderName: string,
): Promise<BusinessResult> {
  return postBusiness('/api/business/device-ledger/issue', {
    device_id: deviceId,
    handler,
    result,
    elder_name: elderName,
  })
}

export function recordLedgerReturn(
  deviceId: number,
  handler: string,
  result: string,
): Promise<BusinessResult> {
  return postBusiness('/api/business/device-ledger/return', { device_id: deviceId, handler, result })
}

export function applyDeviceForCourse(
  courseId: number,
  deviceId: number,
  moveListId?: number,
): Promise<BusinessResult> {
  return postBusiness('/api/business/rehab-courses/apply-device', {
    course_id: courseId,
    device_id: deviceId,
    move_list_id: moveListId ?? null,
  })
}

export function confirmRehabCourse(courseId: number): Promise<BusinessResult> {
  return postBusiness(`/api/business/rehab-courses/${courseId}/confirm`)
}

export type CourseDispatchRow = {
  course_id: number
  course_code: string
  训练项目: string
  上课时段: string
  课程状态: string
  device_id: number
  device_code: string
  move_state: string
  location: string
  can_confirm: boolean
}

export function listCourses(): Promise<{ items: CourseDispatchRow[]; total: number }> {
  return getBusiness('/api/business/rehab-courses')
}

export type DispatchOverview = {
  confirmable_courses: CourseDispatchRow[]
  blocked_courses: CourseDispatchRow[]
  open_move_items: {
    list_code: string
    device_id: number
    device_code: string
    state: string
    from: string
    to: string
  }[]
}

export function dispatchOverview(): Promise<DispatchOverview> {
  return getBusiness('/api/business/rehab-courses/dispatch')
}
