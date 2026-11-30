"""康复训练与移库联动：课程申请辅具、按移库出库结果确认课程。

业务规则：
- 安排课程时关联移库交接清单，记录申请的具体辅具；
- 只有完成出库（已出库/已签收）的辅具才能确认需要它的课程；
- 一台辅具移库完成后只能由一个库位发给训练：同一台设备不能被两节
  已确认课程重复占用；
- 排课员只负责申请，是否可用由库管交割结果决定。
"""
from __future__ import annotations

from typing import Any

from app.services.device_move import (
    DEVICE_MODULE,
    ITEM_ISSUED,
    ITEM_RECEIVED,
    MOVE_ITEM_MODULE,
    MOVE_MASTER_MODULE,
    REHAB_MODULE,
)
from app.store import store

COURSE_PENDING = "待确认"
COURSE_CONFIRMED = "已确认"
COURSE_BLOCKED = "待辅具交割"


def _find_course(course_id: int) -> dict[str, Any] | None:
    return store.find(REHAB_MODULE, course_id)


def apply_device_for_course(
    course_id: int, device_id: int, *, move_list_id: int | None = None
) -> dict[str, Any]:
    """排课员为课程申请一台可用辅具，并关联移库交接清单。"""
    course = _find_course(course_id)
    if course is None:
        return {"ok": False, "message": f"康复训练课程 {course_id} 不存在"}
    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}

    linked_list_id = move_list_id
    if linked_list_id is None:
        linked_list_id = int(device.get("移库清单ID", 0) or 0)
    list_code = ""
    if linked_list_id:
        batch = store.find(MOVE_MASTER_MODULE, int(linked_list_id))
        if batch is None:
            return {"ok": False, "message": f"移库交接清单 {linked_list_id} 不存在"}
        on_list = any(
            int(row.get("设备ID", 0)) == device_id
            for row in store.rows(MOVE_ITEM_MODULE)
            if row.get("移库清单ID") == int(linked_list_id)
        )
        if not on_list:
            return {
                "ok": False,
                "message": f"辅具「{device.get('登记编号')}」不在移库清单 "
                           f"{batch.get('清单编号')} 上，不能凭该清单申请",
            }
        list_code = str(batch.get("清单编号", ""))

    course["申请辅具设备ID"] = device_id
    course["申请辅具编号"] = device.get("登记编号", "")
    course["关联移库清单ID"] = list_code or (str(linked_list_id) if linked_list_id else "")
    course["课程状态"] = COURSE_PENDING
    course["pending"] = True
    return {
        "ok": True,
        "message": f"课程 {course.get('登记编号')} 已申请辅具「{device.get('登记编号')}」"
                   + (f"，关联清单 {list_code}" if list_code else "，等待库管交割"),
        "entry": course,
    }


def _device_dispatch_state(device_id: int) -> tuple[str, dict[str, Any] | None]:
    """返回辅具在移库明细中的交割状态；不在任何清单上时按库位判断。"""
    for row in store.rows(MOVE_ITEM_MODULE):
        if int(row.get("设备ID", 0)) == device_id:
            return str(row.get("状态", "")), row
    return "", None


def confirm_rehab_course(course_id: int) -> dict[str, Any]:
    """确认课程：所需辅具必须已完成出库，且未被其他已确认课程占用。"""
    course = _find_course(course_id)
    if course is None:
        return {"ok": False, "message": f"康复训练课程 {course_id} 不存在"}

    device_id = int(course.get("申请辅具设备ID", 0) or 0)
    if not device_id:
        return {"ok": False, "message": "课程尚未申请辅具，不能确认"}
    device = store.find(DEVICE_MODULE, device_id)
    if device is None:
        return {"ok": False, "message": f"辅具 {device_id} 不存在"}

    # 一台辅具只能由一个库位发给训练：禁止两节已确认课程占用同一台
    for other in store.rows(REHAB_MODULE):
        if int(other.get("id", 0)) == course_id:
            continue
        if (
            int(other.get("申请辅具设备ID", 0) or 0) == device_id
            and other.get("课程状态") == COURSE_CONFIRMED
        ):
            return {
                "ok": False,
                "message": f"辅具「{device.get('登记编号')}」已发给课程 "
                           f"{other.get('登记编号')}，一台辅具只能由一个库位发给训练",
            }

    state, item = _device_dispatch_state(device_id)
    if state in (ITEM_ISSUED, ITEM_RECEIVED):
        course["课程状态"] = COURSE_CONFIRMED
        course["status"] = "已确认"
        course["pending"] = False
        location = device.get("库位", "")
        return {
            "ok": True,
            "message": f"课程 {course.get('登记编号')} 已确认：辅具「{device.get('登记编号')}」"
                       f"已完成出库（{state}），由{location}发给训练",
            "entry": course,
            "device": device,
        }

    # 未完成出库：明确指出卡在哪台设备、哪个交割环节
    if state:
        reason = f"辅具「{device.get('登记编号')}」移库交割状态为 {state}，尚未完成出库"
    else:
        reason = (f"辅具「{device.get('登记编号')}」未关联移库出库记录，"
                  f"当前库位 {device.get('库位', '—')}")
    course["课程状态"] = COURSE_BLOCKED
    return {
        "ok": False,
        "message": f"课程暂不能确认：{reason}",
        "blocked_device": {
            "device_id": device_id,
            "device_code": device.get("登记编号", ""),
            "move_state": state or "未列入移库清单",
            "location": device.get("库位", ""),
        },
        "entry": course,
    }


def list_courses_with_dispatch() -> list[dict[str, Any]]:
    """训练页核对：每节课程的申请辅具及其移库交割状态一目了然。"""
    result: list[dict[str, Any]] = []
    for course in store.rows(REHAB_MODULE):
        device_id = int(course.get("申请辅具设备ID", 0) or 0)
        state = ""
        location = ""
        device_code = course.get("申请辅具编号", "")
        if device_id:
            state, _ = _device_dispatch_state(device_id)
            device = store.find(DEVICE_MODULE, device_id)
            if device:
                location = str(device.get("库位", ""))
                device_code = device.get("登记编号", device_code)
        result.append({
            "course_id": course.get("id"),
            "course_code": course.get("登记编号"),
            "训练项目": course.get("训练项目"),
            "上课时段": course.get("上课时段", ""),
            "课程状态": course.get("课程状态", "常规训练"),
            "device_id": device_id,
            "device_code": device_code,
            "move_state": state or ("未申请" if not device_id else "未列入移库清单"),
            "location": location,
            "can_confirm": bool(device_id) and state in (ITEM_ISSUED, ITEM_RECEIVED),
        })
    return result


def pending_dispatch_overview() -> dict[str, Any]:
    """工作台/训练页核对：可确认的课程与仍有未办交割的设备。"""
    courses = list_courses_with_dispatch()
    confirmable = [c for c in courses if c["can_confirm"]
                   and c["课程状态"] != COURSE_CONFIRMED]
    blocked = [c for c in courses if c["device_id"] and not c["can_confirm"]]
    open_items = [
        {
            "list_code": row.get("清单编号"),
            "device_id": row.get("设备ID"),
            "device_code": row.get("设备编号"),
            "state": row.get("状态"),
            "from": row.get("原库位"),
            "to": row.get("新库位"),
        }
        for row in store.rows(MOVE_ITEM_MODULE)
        if row.get("状态") not in (ITEM_ISSUED, ITEM_RECEIVED)
    ]
    return {
        "confirmable_courses": confirmable,
        "blocked_courses": blocked,
        "open_move_items": open_items,
    }
