"""移库交接清单领域服务：批量移库批次主表，只允许通过业务接口创建和流转。

通用资源路由仍可查询该模块；清单的创建、出库、签收等状态流转只在本模块的
业务函数（同文件下半部分）里改，确保「只能移动清单上的设备」「一台辅具
移库完成后只能由一个库位发给训练」等规则集中在一处。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

MOVE_MASTER_MODULE = "device_move"
MOVE_ITEM_MODULE = "device_move_item"
LEDGER_MODULE = "device_ledger"
DEVICE_MODULE = "device_mgr"
REHAB_MODULE = "rehab_train"

# 批次/明细/台账流水的业务状态
BATCH_DRAFT = "移库中"
BATCH_PARTIAL = "部分出库"
BATCH_DONE = "已完成"
BATCH_CLOSED = "已关闭"

ITEM_PENDING = "待出库"
ITEM_ISSUED = "已出库"
ITEM_RECEIVED = "已签收"
ITEM_SUSPENDED = "已暂扣"
ITEM_HOLD_PICKUP = "已暂扣(已补交)"

TRANSIT_LOCATION = "在途"


class DeviceMoveService(BaseModuleService):
    """移库交接清单（批次主表），通用接口只读，业务动作走 /api/business。"""

    MODULE = MOVE_MASTER_MODULE
    ENTITY = "移库交接清单"
    OPERATION_TERM = "发起移库"
    LIST_FIELDS = [
        "清单编号", "原库位", "新库位", "经手库管员", "发起时间",
        "状态", "设备总数", "已出库数", "未交割数", "备注说明",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = [BATCH_DRAFT, BATCH_PARTIAL, BATCH_DONE, BATCH_CLOSED]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]):  # type: ignore[override]
        return None, ["移库交接清单只能通过移库业务接口发起，通用登记已关闭"]

    def run_action(self, entry_id: int, action: str):  # type: ignore[override]
        return None, "移库交接清单不支持通用动作，请在移库工作台办理出库/签收"


class DeviceMoveItemService(BaseModuleService):
    """移库明细：一台辅具一条，跟随批次流转，通用接口只读。"""

    MODULE = MOVE_ITEM_MODULE
    ENTITY = "移库明细"
    OPERATION_TERM = "添加明细"
    LIST_FIELDS = [
        "清单编号", "设备ID", "设备编号", "设备名称", "设备型号",
        "原库位", "新库位", "状态", "出库时间", "签收时间", "备注说明",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = [ITEM_PENDING, ITEM_ISSUED, ITEM_RECEIVED, ITEM_SUSPENDED, ITEM_HOLD_PICKUP]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]):  # type: ignore[override]
        return None, ["移库明细随移库交接清单自动生成，不能单独登记"]

    def run_action(self, entry_id: int, action: str):  # type: ignore[override]
        return None, "移库明细不支持通用动作，请在移库工作台办理交割"


class DeviceLedgerService(BaseModuleService):
    """库存台账：流水只追加不改写，保留原始编号、经手人和盘点处理结果。"""

    MODULE = LEDGER_MODULE
    ENTITY = "库存台账流水"
    OPERATION_TERM = "登记流水"
    LIST_FIELDS = [
        "登记编号", "设备ID", "设备编号", "设备名称", "设备型号",
        "流水类型", "库位", "经手人", "发生时间", "盘点处理结果",
        "关联移库清单ID", "备注说明",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["已确认"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]):  # type: ignore[override]
        return None, ["库存台账流水只能通过领用/归还/移库业务接口追加"]

    def run_action(self, entry_id: int, action: str):  # type: ignore[override]
        return None, "库存台账流水只追加不改写，不支持通用动作"


# ============================================================================
# 工具函数
# ============================================================================

def _now() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


def _next_id(module: str) -> int:
    return max((int(row.get("id", 0)) for row in store.rows(module)), default=0) + 1


def _ledger_next_code() -> str:
    return f"LEDG-{_next_id(LEDGER_MODULE):04d}"


def _append_ledger(
    *,
    device: dict[str, Any],
    flow_type: str,
    location: str,
    handler: str,
    result: str,
    business_key: str,
    move_list_code: str = "",
    note: str = "",
) -> dict[str, Any]:
    """追加一条台账流水；相同业务键直接返回原流水，保证批量重试不重复交割。"""
    for row in store.rows(LEDGER_MODULE):
        if row.get("业务键") == business_key:
            return row
    entry = {
        "id": _next_id(LEDGER_MODULE),
        "status": "已确认",
        "pending": False,
        "abnormal": False,
        "登记编号": _ledger_next_code(),
        "设备ID": int(device.get("id", 0)),
        "设备编号": device.get("登记编号", ""),
        "设备名称": device.get("设备名称", ""),
        "设备型号": device.get("设备型号", ""),
        "流水类型": flow_type,
        "库位": location,
        "经手人": handler,
        "发生时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "盘点处理结果": result,
        "关联移库清单ID": move_list_code,
        "业务键": business_key,
        "负责人": handler,
        "生效版本": "v1",
        "备注说明": note,
    }
    store.rows(LEDGER_MODULE).append(entry)
    return entry


def _refresh_batch(batch: dict[str, Any]) -> dict[str, Any]:
    """按明细最新状态回算批次的出库/未交割统计与批次状态。"""
    items = [
        row for row in store.rows(MOVE_ITEM_MODULE)
        if row.get("移库清单ID") == batch["id"]
    ]
    total = len(items)
    issued = sum(1 for row in items if row.get("状态") in (ITEM_ISSUED, ITEM_RECEIVED))
    received = sum(1 for row in items if row.get("状态") == ITEM_RECEIVED)
    pending = total - issued
    batch["设备总数"] = total
    batch["已出库数"] = issued
    batch["已签收数"] = received
    batch["未交割数"] = pending
    if received == total and total > 0:
        batch["状态"] = BATCH_DONE
        batch["pending"] = False
    elif issued > 0:
        batch["状态"] = BATCH_PARTIAL
        batch["pending"] = True
    else:
        batch["状态"] = BATCH_DRAFT
        batch["pending"] = True
    return batch


def _find_batch(batch_id: int) -> dict[str, Any] | None:
    return store.find(MOVE_MASTER_MODULE, batch_id)


def _find_batch_items(batch_id: int) -> list[dict[str, Any]]:
    return [
        row for row in store.rows(MOVE_ITEM_MODULE)
        if row.get("移库清单ID") == batch_id
    ]


# ============================================================================
# 批量移库：发起清单
# ============================================================================

def create_move_batch(
    device_ids: list[int],
    *,
    target_location: str,
    keeper: str,
    remark: str = "",
) -> dict[str, Any]:
    """库管按移库交接清单发起批量移库，只允许移动清单上点名的辅具。"""
    ids = [int(value) for value in device_ids]
    if not ids:
        return {"ok": False, "message": "移库清单至少包含一台辅具"}
    if len(ids) != len(set(ids)):
        return {"ok": False, "message": "移库清单内存在重复设备，一台辅具只能列入一次"}
    if not target_location.strip():
        return {"ok": False, "message": "请填写新库位"}
    if not keeper.strip():
        return {"ok": False, "message": "请填写经手库管员"}

    devices: list[dict[str, Any]] = []
    source_location = ""
    for device_id in ids:
        device = store.find(DEVICE_MODULE, device_id)
        if device is None:
            return {"ok": False, "message": f"辅具 {device_id} 不存在，不能列入移库清单"}
        if int(device.get("移库清单ID", 0) or 0):
            return {
                "ok": False,
                "message": f"辅具「{device.get('登记编号')}」已在移库清单 "
                           f"{device.get('移库清单ID')} 中，不能重复发起",
            }
        current = str(device.get("库位", ""))
        if not source_location:
            source_location = current
        elif current != source_location:
            return {
                "ok": False,
                "message": "同一份移库清单只能包含同一原库位的辅具，"
                           f"「{device.get('登记编号')}」当前库位为 {current}",
            }
        if current == target_location.strip():
            return {
                "ok": False,
                "message": f"辅具「{device.get('登记编号')}」已在目标库位 {target_location}，无需移库",
            }
        devices.append(device)

    batch_id = _next_id(MOVE_MASTER_MODULE)
    list_code = f"MOVE-{batch_id:04d}"
    batch = {
        "id": batch_id,
        "status": BATCH_DRAFT,
        "pending": True,
        "abnormal": False,
        "清单编号": list_code,
        "原库位": source_location,
        "新库位": target_location.strip(),
        "经手库管员": keeper.strip(),
        "发起时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "状态": BATCH_DRAFT,
        "设备总数": len(devices),
        "已出库数": 0,
        "已签收数": 0,
        "未交割数": len(devices),
        "备注说明": remark,
    }
    store.rows(MOVE_MASTER_MODULE).append(batch)

    items: list[dict[str, Any]] = []
    for device in devices:
        item = {
            "id": _next_id(MOVE_ITEM_MODULE),
            "status": ITEM_PENDING,
            "pending": True,
            "abnormal": False,
            "移库清单ID": batch_id,
            "清单编号": list_code,
            "设备ID": int(device["id"]),
            "设备编号": device.get("登记编号", ""),
            "设备名称": device.get("设备名称", ""),
            "设备型号": device.get("设备型号", ""),
            "原库位": source_location,
            "新库位": target_location.strip(),
            "状态": ITEM_PENDING,
            "出库时间": "",
            "签收时间": "",
            "备注说明": f"保留原领用责任：{device.get('负责人', '')}",
        }
        store.rows(MOVE_ITEM_MODULE).append(item)
        items.append(item)
        # 只给清单上的设备挂接清单；其他同型号设备库位保持不变
        device["移库清单ID"] = batch_id

    return {
        "ok": True,
        "message": f"移库交接清单 {list_code} 已发起，共 {len(devices)} 台辅具待交割",
        "batch_id": batch_id,
        "list_code": list_code,
        "entry": batch,
        "items": items,
    }


def list_move_batches() -> list[dict[str, Any]]:
    return list(store.rows(MOVE_MASTER_MODULE))


def get_move_batch(batch_id: int) -> dict[str, Any] | None:
    return _find_batch(batch_id)


def list_move_items(batch_id: int | None = None) -> list[dict[str, Any]]:
    rows = store.rows(MOVE_ITEM_MODULE)
    if batch_id is None:
        return list(rows)
    return [row for row in rows if row.get("移库清单ID") == batch_id]


# ============================================================================
# 原库出库：单台办理与批量重试（幂等）
# ============================================================================

def dispatch_move_item(batch_id: int, device_id: int, *, handler: str) -> dict[str, Any]:
    """原库库管员办理单台出库；已出库/已签收的明细直接幂等返回，不重复交割。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    item = next(
        (row for row in _find_batch_items(batch_id) if int(row.get("设备ID", 0)) == device_id),
        None,
    )
    if item is None:
        return {
            "ok": False,
            "message": f"辅具 {device_id} 不在清单 {batch.get('清单编号')} 上，只能移动清单上的设备",
        }

    # 幂等：重试不产生重复交割
    if item["状态"] in (ITEM_ISSUED, ITEM_RECEIVED):
        return {
            "ok": True,
            "message": f"辅具「{item['设备编号']}」已出库，无需重复交割",
            "idempotent": True,
            "entry": item,
            "batch": _refresh_batch(batch),
        }
    if item["状态"] == ITEM_SUSPENDED:
        return {
            "ok": False,
            "message": f"辅具「{item['设备编号']}」出库确认已暂扣，需先核实领用结果",
            "entry": item,
            "batch": _refresh_batch(batch),
        }
    if item["状态"] == ITEM_HOLD_PICKUP:
        # 领用结果已补交，库管核实后允许补办出库
        item["备注说明"] = f"{item.get('备注说明', '')}；领用已补交，核实后补办出库"

    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}
    if str(device.get("库位", "")) != item["原库位"]:
        return {
            "ok": False,
            "message": f"辅具「{item['设备编号']}」当前库位 {device.get('库位')} "
                       f"与清单原库位 {item['原库位']} 不一致，暂停出库",
        }

    now_text = datetime.now().strftime("%Y-%m-%d %H:%M")
    item["状态"] = ITEM_ISSUED
    item["status"] = ITEM_ISSUED
    item["pending"] = False
    item["出库时间"] = now_text
    item["经手库管员"] = handler.strip() or batch["经手库管员"]
    device["库位"] = TRANSIT_LOCATION
    device["租借状态"] = "移库在途"

    business_key = f"move-out:{batch_id}:{device_id}"
    ledger = _append_ledger(
        device=device,
        flow_type="移库出库",
        location=TRANSIT_LOCATION,
        handler=item["经手库管员"],
        result=f"原库 {item['原库位']} 出库，移交新库 {item['新库位']}",
        business_key=business_key,
        move_list_code=batch["清单编号"],
        note=f"移库交接清单 {batch['清单编号']} 出库交割",
    )
    _refresh_batch(batch)
    return {
        "ok": True,
        "message": f"辅具「{item['设备编号']}」已从 {item['原库位']} 出库，等待新库签收",
        "entry": item,
        "ledger": ledger,
        "batch": batch,
    }


def retry_dispatch_batch(batch_id: int, *, handler: str) -> dict[str, Any]:
    """批量重试：逐台补办出库，已交割的跳过，不产生重复流水。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    results: list[dict[str, Any]] = []
    for item in _find_batch_items(batch_id):
        if item["状态"] in (ITEM_PENDING, ITEM_HOLD_PICKUP):
            results.append(
                dispatch_move_item(batch_id, int(item["设备ID"]), handler=handler)
            )
        else:
            results.append({
                "ok": True,
                "idempotent": True,
                "message": f"辅具「{item['设备编号']}」状态为{item['状态']}，跳过重试",
                "entry": item,
            })
    processed = [r for r in results if r.get("ok") and not r.get("idempotent")]
    blocked = [r for r in results if not r.get("ok")]
    return {
        "ok": not blocked,
        "message": f"批量重试完成：新办出库 {len(processed)} 台，"
                   f"跳过已交割/暂扣 {len(results) - len(processed) - len(blocked)} 台，"
                   f"受阻 {len(blocked)} 台",
        "batch": _refresh_batch(batch),
        "results": results,
    }


def suspend_move_item(batch_id: int, device_id: int, *, reason: str) -> dict[str, Any]:
    """暂扣某台辅具的出库确认（如老师是否已取走设备尚未核实）。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    item = next(
        (row for row in _find_batch_items(batch_id) if int(row.get("设备ID", 0)) == device_id),
        None,
    )
    if item is None:
        return {"ok": False, "message": f"辅具 {device_id} 不在清单 {batch.get('清单编号')} 上"}
    if item["状态"] in (ITEM_ISSUED, ITEM_RECEIVED):
        return {"ok": False, "message": "辅具已出库，不能再暂扣"}
    item["状态"] = ITEM_SUSPENDED
    item["status"] = ITEM_SUSPENDED
    item["pending"] = True
    item["暂扣原因"] = reason
    _refresh_batch(batch)
    return {
        "ok": True,
        "message": f"辅具「{item['设备编号']}」出库确认已暂扣：{reason}",
        "entry": item,
        "batch": batch,
    }


def supplement_pickup(batch_id: int, device_id: int, *, handler: str, note: str) -> dict[str, Any]:
    """原老师确认已取走设备后补交领用结果；仅补记台账，不自动补办出库交割。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    item = next(
        (row for row in _find_batch_items(batch_id) if int(row.get("设备ID", 0)) == device_id),
        None,
    )
    if item is None:
        return {"ok": False, "message": f"辅具 {device_id} 不在清单 {batch.get('清单编号')} 上"}
    if item["状态"] != ITEM_SUSPENDED:
        return {"ok": False, "message": "只有已暂扣的明细才能补交领用结果"}
    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}

    business_key = f"pickup-supplement:{batch_id}:{device_id}:{_now()}"
    ledger = _append_ledger(
        device=device,
        flow_type="领用补交",
        location=str(device.get("库位", "")),
        handler=handler.strip(),
        result=f"原老师已取走设备，补交领用确认；{note}",
        business_key=business_key,
        move_list_code=batch["清单编号"],
        note="补交不改变移库交割状态，出库仍需库管单独办理",
    )
    item["状态"] = ITEM_HOLD_PICKUP
    item["status"] = ITEM_HOLD_PICKUP
    item["pending"] = True
    item["补交说明"] = note
    item["补交经手人"] = handler.strip()
    _refresh_batch(batch)
    return {
        "ok": True,
        "message": f"辅具「{item['设备编号']}」领用结果已补交，移库出库仍处于未办交割状态",
        "entry": item,
        "ledger": ledger,
        "batch": batch,
    }


# ============================================================================
# 新库签收：整批移库完成
# ============================================================================

def receive_move_item(batch_id: int, device_id: int, *, handler: str) -> dict[str, Any]:
    """新库库管员签收单台辅具并落入新库位；未出库的不能签收。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    item = next(
        (row for row in _find_batch_items(batch_id) if int(row.get("设备ID", 0)) == device_id),
        None,
    )
    if item is None:
        return {"ok": False, "message": f"辅具 {device_id} 不在清单 {batch.get('清单编号')} 上"}
    if item["状态"] == ITEM_RECEIVED:
        return {
            "ok": True,
            "idempotent": True,
            "message": f"辅具「{item['设备编号']}」已签收，无需重复办理",
            "entry": item,
            "batch": _refresh_batch(batch),
        }
    if item["状态"] != ITEM_ISSUED:
        return {
            "ok": False,
            "message": f"辅具「{item['设备编号']}」尚未出库（当前{item['状态']}），新库不能签收",
            "entry": item,
        }

    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}
    now_text = datetime.now().strftime("%Y-%m-%d %H:%M")
    item["状态"] = ITEM_RECEIVED
    item["status"] = ITEM_RECEIVED
    item["pending"] = False
    item["签收时间"] = now_text
    item["签收库管员"] = handler.strip() or batch["经手库管员"]
    device["库位"] = item["新库位"]
    device["租借状态"] = "在库"
    device["移库清单ID"] = 0

    ledger = _append_ledger(
        device=device,
        flow_type="移库签收",
        location=item["新库位"],
        handler=item["签收库管员"],
        result=f"新库 {item['新库位']} 签收入库",
        business_key=f"move-in:{batch_id}:{device_id}",
        move_list_code=batch["清单编号"],
        note=f"移库交接清单 {batch['清单编号']} 签收交割",
    )
    _refresh_batch(batch)
    return {
        "ok": True,
        "message": f"辅具「{item['设备编号']}」已签收进入 {item['新库位']}",
        "entry": item,
        "ledger": ledger,
        "batch": batch,
    }


def receive_move_batch(batch_id: int, *, handler: str) -> dict[str, Any]:
    """新库批量签收：只签收已出库的设备，仍有未出库的留在原库/在途。"""
    batch = _find_batch(batch_id)
    if batch is None:
        return {"ok": False, "message": f"移库交接清单 {batch_id} 不存在"}
    results: list[dict[str, Any]] = []
    for item in _find_batch_items(batch_id):
        if item["状态"] == ITEM_ISSUED:
            results.append(receive_move_item(batch_id, int(item["设备ID"]), handler=handler))
        elif item["状态"] == ITEM_RECEIVED:
            results.append({"ok": True, "idempotent": True,
                            "message": f"辅具「{item['设备编号']}」已签收", "entry": item})
        else:
            results.append({
                "ok": False,
                "message": f"辅具「{item['设备编号']}」尚未出库，暂不签收",
                "entry": item,
            })
    blocked = [r for r in results if not r.get("ok")]
    return {
        "ok": not blocked,
        "message": f"批量签收完成，{len([r for r in results if r.get('ok')])} 台已处理，"
                   f"{len(blocked)} 台因未出库暂挂",
        "batch": _refresh_batch(batch),
        "results": results,
    }


# ============================================================================
# 库存台账查询与手工补登记（领用/归还）
# ============================================================================

def list_ledger(device_id: int | None = None) -> list[dict[str, Any]]:
    rows = store.rows(LEDGER_MODULE)
    if device_id is None:
        return list(rows)
    return [row for row in rows if int(row.get("设备ID", 0)) == device_id]


def record_ledger_issue(
    device_id: int, *, handler: str, result: str, elder_name: str = ""
) -> dict[str, Any]:
    """补报领用结果（如编号3上午领用），原记录保留不改写，只追加新流水。"""
    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}
    ledger = _append_ledger(
        device=device,
        flow_type="领用",
        location=str(device.get("库位", "")),
        handler=handler.strip(),
        result=result.strip() or "领用结果补报",
        business_key=f"issue:{device_id}:{_now()}",
        note=f"使用对象：{elder_name}" if elder_name else "领用补报",
    )
    if elder_name:
        device["使用对象"] = elder_name
    return {"ok": True, "message": f"辅具「{device.get('登记编号')}」领用流水已登记", "ledger": ledger}


def record_ledger_return(device_id: int, *, handler: str, result: str) -> dict[str, Any]:
    """登记归还检查结果，只追加台账流水，历史领用/归还记录保持原样。"""
    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}
    ledger = _append_ledger(
        device=device,
        flow_type="归还",
        location=str(device.get("库位", "")),
        handler=handler.strip(),
        result=result.strip() or "已归还，检查可用",
        business_key=f"return:{device_id}:{_now()}",
        note="归还检查登记",
    )
    device["租借状态"] = "在库"
    device["使用对象"] = "空置"
    return {"ok": True, "message": f"辅具「{device.get('登记编号')}」归还流水已登记", "ledger": ledger}
