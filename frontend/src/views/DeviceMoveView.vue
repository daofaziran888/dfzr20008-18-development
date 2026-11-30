<template>
  <section class="page" data-module="device_move">
    <header class="page-head">
      <div>
        <h2>辅具移库工作台</h2>
        <p class="page-desc">
          库管按移库交接清单批量交割多台辅具并保留每台领用责任；只能移动清单上的设备，
          其他同型号设备保持原库位。出库、签收均为幂等办理，批量重试不产生重复交割。
        </p>
      </div>
      <div class="page-actions">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="btn"
          :class="{ primary: activeTab === tab.key }"
          type="button"
          @click="switchTab(tab.key)"
        >
          {{ tab.label }}
        </button>
      </div>
    </header>

    <p v-if="message" class="page-desc" :class="{ 'error-text': !lastOk }">{{ message }}</p>

    <!-- ============================================================ -->
    <!-- 标签页 1：发起批量移库                                         -->
    <!-- ============================================================ -->
    <template v-if="activeTab === 'create'">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">在库辅具</span>
          <strong class="stat-value">{{ devices.length }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已选入清单</span>
          <strong class="stat-value">{{ selectedIds.length }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">进行中清单</span>
          <strong class="stat-value">{{ activeBatches.length }}</strong>
        </article>
      </div>

      <form class="analysis-form" @submit.prevent="submitBatch">
        <label>
          新库位
          <input v-model="targetLocation" data-testid="move-target-location" placeholder="如：辅具二库" required />
        </label>
        <label>
          经手库管员
          <input v-model="keeper" data-testid="move-keeper" placeholder="库管姓名" required />
        </label>
        <label class="grow">
          备注
          <input v-model="remark" placeholder="移库说明（可选）" />
        </label>
        <button class="btn primary" data-testid="submit-move-batch" type="submit" :disabled="!selectedIds.length">
          发起批量移库（{{ selectedIds.length }} 台）
        </button>
      </form>

      <table class="data-table">
        <thead>
          <tr>
            <th>选择</th><th>登记编号</th><th>设备名称</th><th>设备型号</th>
            <th>库位</th><th>租借状态</th><th>使用对象</th><th>负责人</th><th>备注说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in devices" :key="String(row.id)" :data-testid="`device-row-${row.id}`">
            <td>
              <input
                type="checkbox"
                :value="Number(row.id)"
                v-model="selectedIds"
                :data-testid="`select-device-${row.id}`"
                :disabled="Number(row.移库清单ID) > 0"
              />
            </td>
            <td>{{ row.登记编号 }}</td>
            <td>{{ row.设备名称 }}</td>
            <td>{{ row.设备型号 }}</td>
            <td>{{ row.库位 }}</td>
            <td>{{ row.租借状态 }}</td>
            <td>{{ row.使用对象 }}</td>
            <td>{{ row.负责人 }}</td>
            <td>
              {{ row.备注说明 }}
              <span v-if="Number(row.移库清单ID) > 0" class="tag tag-warn">
                已在清单 MOVE-{{ String(row.移库清单ID).padStart(4, '0') }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <!-- ============================================================ -->
    <!-- 标签页 2：移库清单交割（原库出库 + 新库签收）                    -->
    <!-- ============================================================ -->
    <template v-else-if="activeTab === 'batches'">
      <div v-for="batch in batches" :key="String(batch.id)" class="batch-card" data-testid="batch-card">
        <div class="batch-head">
          <div>
            <strong>{{ batch.清单编号 }}</strong>
            <span class="tag" :class="batchStatusTag(String(batch.状态))">{{ batch.状态 }}</span>
            <span class="muted">{{ batch.原库位 }} → {{ batch.新库位 }} ｜ 库管员：{{ batch.经手库管员 }}</span>
          </div>
          <div class="page-actions">
            <button class="btn" type="button" @click="retry(batch.id)">批量重试出库（幂等）</button>
            <button class="btn primary" type="button" @click="receiveAll(batch.id)">新库批量签收</button>
            <button class="btn ghost" type="button" @click="openBatch(batch.id)">刷新明细</button>
          </div>
        </div>
        <p class="muted small">
          共 {{ batch.设备总数 }} 台，已出库 {{ batch.已出库数 }} 台，已签收 {{ batch.已签收数 }} 台，
          未交割 {{ batch.未交割数 }} 台 ｜ 发起于 {{ batch.发起时间 }}
        </p>
        <table class="data-table">
          <thead>
            <tr>
              <th>设备编号</th><th>设备名称/型号</th><th>原库位</th><th>新库位</th>
              <th>交割状态</th><th>出库时间</th><th>签收时间</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in itemsOf(batch.id)" :key="String(item.id)" :data-testid="`item-row-${item.id}`">
              <td>{{ item.设备编号 }}</td>
              <td>{{ item.设备名称 }} / {{ item.设备型号 }}</td>
              <td>{{ item.原库位 }}</td>
              <td>{{ item.新库位 }}</td>
              <td>
                <span class="tag" :class="itemStatusTag(String(item.状态))">{{ item.状态 }}</span>
                <span v-if="item.暂扣原因" class="muted small">（{{ item.暂扣原因 }}）</span>
              </td>
              <td>{{ item.出库时间 || '—' }}</td>
              <td>{{ item.签收时间 || '—' }}</td>
              <td class="row-actions">
                <button
                  v-if="item.状态 === '待出库'"
                  class="link" type="button"
                  @click="dispatch(batch.id, Number(item.设备ID))"
                >原库出库</button>
                <button
                  v-if="item.状态 === '待出库' || item.状态 === '已暂扣'"
                  class="link" type="button"
                  @click="suspend(batch.id, Number(item.设备ID))"
                >暂扣确认</button>
                <button
                  v-if="item.状态 === '已暂扣'"
                  class="link" type="button"
                  @click="supplement(batch.id, Number(item.设备ID))"
                >补交领用</button>
                <button
                  v-if="item.状态 === '已暂扣(已补交)'"
                  class="link" type="button"
                  @click="dispatchAfterSupplement(batch.id, Number(item.设备ID))"
                >补办出库</button>
                <button
                  v-if="item.状态 === '已出库'"
                  class="link" type="button"
                  @click="receive(batch.id, Number(item.设备ID))"
                >新库签收</button>
                <span v-if="item.状态 === '已签收'" class="muted small">交割完成</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!batches.length" class="empty-state">暂无移库交接清单，请到「发起移库」页签创建。</p>
    </template>

    <!-- ============================================================ -->
    <!-- 标签页 3：库存台账（只追加不改写）                              -->
    <!-- ============================================================ -->
    <template v-else>
      <form class="analysis-form" @submit.prevent="addLedger">
        <label>
          辅具ID
          <input v-model.number="ledgerForm.deviceId" type="number" min="1" required />
        </label>
        <label>
          经手人
          <input v-model="ledgerForm.handler" required />
        </label>
        <label class="grow">
          盘点处理结果
          <input v-model="ledgerForm.result" placeholder="如：已归还，经检查可用" required />
        </label>
        <button class="btn" type="button" @click="ledgerForm.type = 'issue'">领用补报</button>
        <button class="btn primary" type="button" @click="ledgerForm.type = 'return'">归还登记</button>
      </form>
      <table class="data-table">
        <thead>
          <tr>
            <th>台账编号</th><th>设备编号</th><th>设备名称/型号</th><th>流水类型</th>
            <th>库位</th><th>经手人</th><th>发生时间</th><th>盘点处理结果</th><th>关联清单</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in ledger" :key="String(row.id)" :data-testid="`ledger-row-${row.id}`">
            <td>{{ row.登记编号 }}</td>
            <td>{{ row.设备编号 }}</td>
            <td>{{ row.设备名称 }} / {{ row.设备型号 }}</td>
            <td><span class="tag">{{ row.流水类型 }}</span></td>
            <td>{{ row.库位 }}</td>
            <td>{{ row.经手人 }}</td>
            <td>{{ row.发生时间 }}</td>
            <td>{{ row.盘点处理结果 }}</td>
            <td>{{ row.关联移库清单ID || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createMoveBatch,
  dispatchMoveItem,
  getMoveBatch,
  listLedger,
  listMoveBatches,
  receiveMoveBatch,
  receiveMoveItem,
  recordLedgerIssue,
  recordLedgerReturn,
  retryDispatch,
  supplementPickup,
  suspendMoveItem,
  listEntries,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const tabs = [
  { key: 'create', label: '发起移库' },
  { key: 'batches', label: '移库清单交割' },
  { key: 'ledger', label: '库存台账' },
] as const

type TabKey = (typeof tabs)[number]['key']
const activeTab = ref<TabKey>('create')
const message = ref('')
const lastOk = ref(true)

const devices = ref<EntryRow[]>([])
const selectedIds = ref<number[]>([])
const targetLocation = ref('辅具二库')
const keeper = ref('库管-王')
const remark = ref('')

const batches = ref<EntryRow[]>([])
const batchItems = ref<Record<number, EntryRow[]>>({})
const ledger = ref<EntryRow[]>([])

const ledgerForm = ref({ deviceId: 3, handler: '护理员-李', result: '', type: 'issue' as 'issue' | 'return' })

const activeBatches = computed(() => batches.value.filter((row) => row.状态 !== '已完成'))

function notify(ok: boolean, text: string) {
  lastOk.value = ok
  message.value = text
}

function itemsOf(batchId: number): EntryRow[] {
  return batchItems.value[batchId] ?? []
}

function batchStatusTag(status: string): string {
  if (status === '已完成') return 'tag-ok'
  if (status === '部分出库') return 'tag-warn'
  return 'tag-info'
}

function itemStatusTag(status: string): string {
  if (status === '已签收') return 'tag-ok'
  if (status === '已出库') return 'tag-info'
  if (status === '已暂扣' || status === '已暂扣(已补交)') return 'tag-warn'
  return ''
}

async function loadDevices() {
  const payload = await listEntries('device_mgr', {})
  devices.value = payload.items
}

async function loadBatches() {
  const payload = await listMoveBatches()
  batches.value = payload.items
  for (const batch of payload.items) {
    await openBatch(Number(batch.id))
  }
}

async function openBatch(batchId: number) {
  const detail = await getMoveBatch(batchId)
  batchItems.value = { ...batchItems.value, [batchId]: detail.items }
}

async function loadLedger() {
  const payload = await listLedger()
  ledger.value = payload.items
}

async function switchTab(tab: TabKey) {
  activeTab.value = tab
  message.value = ''
  if (tab === 'create') await loadDevices()
  if (tab === 'batches') await loadBatches()
  if (tab === 'ledger') await loadLedger()
}

async function submitBatch() {
  const result = await createMoveBatch(selectedIds.value, targetLocation.value, keeper.value, remark.value)
  notify(result.ok, result.message)
  if (result.ok) {
    selectedIds.value = []
    await loadDevices()
    await loadBatches()
  }
}

async function runAndRefresh(fn: () => Promise<{ ok: boolean; message: string }>, batchId: number) {
  const result = await fn()
  notify(result.ok, result.message)
  await loadBatches()
  await openBatch(batchId)
  await loadDevices()
  if (activeTab.value === 'ledger') await loadLedger()
}

function dispatch(batchId: number, deviceId: number) {
  return runAndRefresh(() => dispatchMoveItem(batchId, deviceId, keeper.value), batchId)
}

function retry(batchId: number) {
  return runAndRefresh(() => retryDispatch(batchId, keeper.value), batchId)
}

function suspend(batchId: number, deviceId: number) {
  return runAndRefresh(
    () => suspendMoveItem(batchId, deviceId, '老师是否已取走设备尚未核实'),
    batchId,
  )
}

function supplement(batchId: number, deviceId: number) {
  return runAndRefresh(
    () => supplementPickup(batchId, deviceId, '护理员-李', '原老师确认已取走设备，补交领用结果'),
    batchId,
  )
}

function dispatchAfterSupplement(batchId: number, deviceId: number) {
  return runAndRefresh(() => dispatchMoveItem(batchId, deviceId, keeper.value), batchId)
}

function receive(batchId: number, deviceId: number) {
  return runAndRefresh(() => receiveMoveItem(batchId, deviceId, '库管-赵'), batchId)
}

function receiveAll(batchId: number) {
  return runAndRefresh(() => receiveMoveBatch(batchId, '库管-赵'), batchId)
}

async function addLedger() {
  const form = ledgerForm.value
  if (!form.result.trim()) {
    notify(false, '请填写盘点处理结果')
    return
  }
  const result = form.type === 'issue'
    ? await recordLedgerIssue(form.deviceId, form.handler, form.result, '')
    : await recordLedgerReturn(form.deviceId, form.handler, form.result)
  notify(result.ok, result.message)
  if (result.ok) {
    form.result = ''
    await loadLedger()
  }
}

onMounted(loadDevices)
</script>
