# 社区居家养老管理平台

社区管家、护理员和健康管理师共同管理老人档案、照护计划与上门服务，确保每一位老人在家就能获得定制化的日常照料。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/DeviceMoveView.vue     辅具移库工作台（发起/出库/签收/台账）
│   ├── src/views/RehabCourseView.vue    训练课程与移库交割核对页
│   ├── src/data/modules.ts              业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/business.py  跨模块业务接口（含批量移库链 14）
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/device_move.py  移库清单/明细/台账与交割规则
│   ├── app/services/rehab_course.py 课程申请辅具与确认规则
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── scenario_e2e.py           辅具批量移库端到端场景校验脚本
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 老人档案 | `elder` | 服务对象 | 姓名、身份证号、居住地址 |
| 健康档案 | `health_file` | 健康记录 | 基础疾病、过敏史、用药情况 |
| 照护计划 | `care_plan` | 照护方案 | 照护等级、服务项目、执行周期 |
| 上门探访 | `home_visit` | 探访记录 | 探访日期、精神状态、生活自理 |
| 助餐配送 | `meal_deliver` | 配送单 | 餐食类型、禁忌备注、配送地址 |
| 居家清洁 | `house_clean` | 清洁任务 | 清洁项目、服务时长、清洁用品 |
| 用药提醒 | `medicine_rem` | 提醒记录 | 药品名称、服用时间、用量 |
| 康复训练 | `rehab_train` | 训练计划 | 训练项目、训练频次、指导人员 |
| 定期体检 | `health_check` | 体检记录 | 体检日期、体检机构、主要发现 |
| 紧急救助 | `emer_rescue` | 救助记录 | 求助时间、求助方式、响应时长 |
| 志愿者调配 | `volunteer` | 志愿者 | 志愿者姓名、特长方向、可服务时段 |
| 文娱活动 | `activity_org` | 活动安排 | 活动主题、活动日期、参与人数 |
| 辅具管理 | `device_mgr` | 辅具设备 | 设备名称、设备型号、使用对象 |
| 心理关怀 | `mental_care` | 关怀记录 | 对象、评估工具、主要情绪 |
| 家属通知 | `family_notify` | 通知记录 | 通知事项、家属联系、通知方式 |
| 服务评价 | `service_eval` | 评价记录 | 评价对象、服务项、评分 |
| 机构对接 | `agency_link` | 对接记录 | 对接机构、对接事项、经办人员 |
| 经费使用 | `fund_use` | 支出记录 | 支出项目、金额、支出日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载各模块的业务规则。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 辅具批量移库（链 14）

库管按**移库交接清单**批量交割多台辅具，覆盖「辅具一库 → 辅具二库 → 康复训练」全链路：

- 新增三张内存表：`device_move`（清单主表）、`device_move_item`（每台一条明细）、
  `device_ledger`（库存台账，只追加不改写）。
- 只能移动清单上点名的设备；其他同型号设备（如编号 7）保持原库位，出库接口对
  非清单设备直接拒绝。
- 出库、签收均按 `业务键` 幂等，批量重试对已交割明细跳过，不产生重复交割；
  一台辅具移库完成后只能由一个库位发给训练（禁止两节已确认课程占用同一台）。
- 领用结果未核实时可**暂扣**出库确认；原老师确认取走后可**补交**领用结果，
  补交只追加台账流水、不自动出库，库管核实后再补办出库。
- 已报领用和已归还的原记录保留原编号、经手人及盘点处理结果，任何补报都只新增流水。
- 康复课程通过 `rehab-courses/apply-device` 关联移库清单申请具体辅具，
  只有完成出库（已出库/已签收）的辅具才能确认需要它的课程。

主要接口（前缀 `/api/business`）：

| 接口 | 作用 |
| --- | --- |
| `POST /device-move/batches` | 按设备 ID 清单发起批量移库 |
| `POST /device-move/batches/{id}/dispatch` / `retry-dispatch` | 原库单台出库 / 批量重试（幂等） |
| `POST /device-move/batches/{id}/suspend` / `supplement-pickup` | 暂扣出库确认 / 补交领用结果 |
| `POST /device-move/batches/{id}/receive` / `receive-all` | 新库单台签收 / 批量签收 |
| `GET /device-ledger`、`POST /device-ledger/issue|return` | 台账查询与领用/归还补登记 |
| `POST /rehab-courses/apply-device`、`POST /rehab-courses/{id}/confirm` | 课程申请辅具、按交割结果确认 |
| `GET /rehab-courses/dispatch` | 核对可确认课程与仍有未办交割的设备 |

端到端校验：`backend/.venv/bin/python -I scenario_e2e.py`（35 项断言）。

