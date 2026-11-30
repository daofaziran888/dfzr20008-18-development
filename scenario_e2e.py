"""端到端场景验证：题目描述的批量移库全流程（通过 ASGI 全路由栈）。"""
from __future__ import annotations

import sys

from fastapi.testclient import TestClient

sys.path.insert(0, "/workspace/backend")

from app.main import app  # noqa: E402
from app.seed import SEED_ROWS  # noqa: E402
from app.store import store  # noqa: E402

store._tables = {n: [dict(r) for r in rows] for n, rows in SEED_ROWS.items()}
c = TestClient(app)


def show(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def check(label: str, cond: bool) -> None:
    print(f"[{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        raise SystemExit(f"场景校验失败：{label}")


# 0. 初始状态 ---------------------------------------------------------------
show("0. 初始台账：编号3领用待确认、编号4已归还可用、编号7同型号在二库")
d3 = c.get("/api/device_mgr/3").json()
d4 = c.get("/api/device_mgr/4").json()
d7 = c.get("/api/device_mgr/7").json()
check("编号3在辅具一库且在库", d3["库位"] == "辅具一库" and d3["租借状态"] == "在库")
check("编号4在辅具一库且在库", d4["库位"] == "辅具一库" and d4["租借状态"] == "在库")
check("编号7在辅具二库（同型号、不在清单）", d7["库位"] == "辅具二库")
ledger0 = c.get("/api/business/device-ledger").json()["items"]
check("台账保留编号3原始领用记录（经手人/盘点结果）",
      any(x["设备编号"] == "DEVI-0003" and x["流水类型"] == "领用"
          and x["经手人"] == "护理员-李" and "待确认" in x["盘点处理结果"]
          for x in ledger0))
check("台账保留编号4原始归还记录",
      any(x["设备编号"] == "DEVI-0004" and x["流水类型"] == "归还"
          and x["经手人"] == "护理员-张" and "经检查可用" in x["盘点处理结果"]
          for x in ledger0))

# 1. 对三台设备 3/4/6 发起移库 ----------------------------------------------
show("1. 对编号3/4/6发起批量移库到辅具二库")
r = c.post("/api/business/device-move/batches", json={
    "device_ids": [3, 4, 6], "target_location": "辅具二库",
    "keeper": "库管-王", "remark": "下午批量移库"}).json()
check("清单创建成功", r["ok"])
bid = r["batch_id"]
check("清单含3台、未交割3台", r["entry"]["设备总数"] == 3 and r["entry"]["未交割数"] == 3)
d7 = c.get("/api/device_mgr/7").json()
check("编号7未挂接任何清单、库位不变", d7["移库清单ID"] == 0 and d7["库位"] == "辅具二库")

# 2. 暂扣编号3 ---------------------------------------------------------------
show("2. 暂扣编号3的出库确认（老师是否取走尚未核实）")
r = c.post(f"/api/business/device-move/batches/{bid}/suspend", json={
    "device_id": 3, "reason": "老师是否已取走设备尚未核实"}).json()
check("编号3已暂扣", r["ok"] and r["entry"]["状态"] == "已暂扣")
r = c.post(f"/api/business/device-move/batches/{bid}/dispatch",
           json={"device_id": 3, "handler": "库管-王"}).json()
check("暂扣期间编号3出库被拒", not r["ok"])

# 3. 排课员给下午课申请编号4 --------------------------------------------------
show("3. 排课员为下午课程(REHA-0006)申请已归还可用的编号4")
r = c.post("/api/business/rehab-courses/apply-device", json={
    "course_id": 6, "device_id": 4, "move_list_id": bid}).json()
check("课程6申请编号4并关联清单", r["ok"] and r["entry"]["关联移库清单ID"] == f"MOVE-{bid:04d}")
r = c.post("/api/business/rehab-courses/6/confirm").json()
check("编号4未出库前课程不能确认", not r["ok"] and r["blocked_device"]["device_code"] == "DEVI-0004")

# 4. 库管工作台同时办理原库/新库请求 -----------------------------------------
show("4. 原库批量重试出库（编号4/6出库，编号3暂扣跳过）+ 新库签收")
r = c.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
           json={"device_id": 0, "handler": "库管-王"}).json()
check("批量重试：已出库2台、未交割仍1台",
      r["batch"]["已出库数"] == 2 and r["batch"]["未交割数"] == 1)
# 幂等：再次重试不产生重复交割
ledger_before = c.get("/api/business/device-ledger").json()["total"]
c.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
       json={"device_id": 0, "handler": "库管-王"})
check("批量重试幂等，台账流水不重复",
      c.get("/api/business/device-ledger").json()["total"] == ledger_before)
# 单台重复出库同样幂等
r = c.post(f"/api/business/device-move/batches/{bid}/dispatch",
           json={"device_id": 4, "handler": "库管-王"}).json()
check("编号4重复出库返回幂等", r["ok"] and r.get("idempotent") is True)
# 非清单设备编号7不能出库
r = c.post(f"/api/business/device-move/batches/{bid}/dispatch",
           json={"device_id": 7, "handler": "库管-王"}).json()
check("编号7不在清单，出库被拒", not r["ok"])
# 新库批量签收
r = c.post(f"/api/business/device-move/batches/{bid}/receive-all",
           json={"device_id": 0, "handler": "库管-赵"}).json()
check("新库签收2台，编号3因未出库暂挂", not r["ok"] and r["batch"]["已签收数"] == 2)
d4 = c.get("/api/device_mgr/4").json()
d6 = c.get("/api/device_mgr/6").json()
check("编号4/6已落入辅具二库", d4["库位"] == "辅具二库" and d6["库位"] == "辅具二库")
d7 = c.get("/api/device_mgr/7").json()
check("编号7全程保持辅具二库且无清单挂接", d7["移库清单ID"] == 0)

# 5. 训练页核对 ---------------------------------------------------------------
show("5. 训练页核对：可确认哪节课、哪台仍有未办交割")
ov = c.get("/api/business/rehab-courses/dispatch").json()
check("课程6（编号4）可确认",
      any(x["course_id"] == 6 for x in ov["confirmable_courses"]))
open_items = {x["device_code"]: x["state"] for x in ov["open_move_items"]}
check("编号3仍有未办交割（暂扣）", open_items.get("DEVI-0003") == "已暂扣")
r = c.post("/api/business/rehab-courses/6/confirm").json()
check("课程6确认成功，由辅具二库发给训练",
      r["ok"] and r["entry"]["课程状态"] == "已确认" and "辅具二库" in r["message"])
# 一台辅具只能由一个库位发给训练：课程7再申请编号4应被拒
c.post("/api/business/rehab-courses/apply-device", json={
    "course_id": 7, "device_id": 4, "move_list_id": bid})
r = c.post("/api/business/rehab-courses/7/confirm").json()
check("同一台编号4不能再发给课程7", not r["ok"] and "一个库位" in r["message"])

# 6. 原老师取走编号3 → 补交 ---------------------------------------------------
show("6. 原老师确认取走编号3，补交领用结果（不自动出库）")
r = c.post(f"/api/business/device-move/batches/{bid}/supplement-pickup", json={
    "device_id": 3, "handler": "护理员-李",
    "note": "原老师上午已取走编号3"}).json()
check("补交成功且状态为已暂扣(已补交)",
      r["ok"] and r["entry"]["状态"] == "已暂扣(已补交)")
ov = c.get("/api/business/rehab-courses/dispatch").json()
check("补交后编号3仍是未办交割",
      any(x["device_code"] == "DEVI-0003" for x in ov["open_move_items"]))
# 库管核实后补办出库 + 新库签收，批次完成
r = c.post(f"/api/business/device-move/batches/{bid}/dispatch",
           json={"device_id": 3, "handler": "库管-王"}).json()
check("编号3补办出库成功", r["ok"] and r["entry"]["状态"] == "已出库")
r = c.post(f"/api/business/device-move/batches/{bid}/receive",
           json={"device_id": 3, "handler": "库管-赵"}).json()
check("编号3新库签收成功", r["ok"] and r["entry"]["状态"] == "已签收")
batch = c.get(f"/api/business/device-move/batches/{bid}").json()["batch"]
check("批次已完成", batch["状态"] == "已完成" and batch["未交割数"] == 0)

# 7. 台账审计 -----------------------------------------------------------------
show("7. 台账审计：原始记录保留、流水只追加、每台责任可追溯")
ledger = c.get("/api/business/device-ledger").json()["items"]
orig3 = next(x for x in ledger if x["业务键"] == "issue:3:202511250920")
check("编号3原始领用记录未被改写",
      orig3["经手人"] == "护理员-李" and orig3["盘点处理结果"].startswith("上午领用结果待确认"))
check("编号3补交流水存在", any(x["流水类型"] == "领用补交" and x["设备编号"] == "DEVI-0003" for x in ledger))
for dev in ("DEVI-0003", "DEVI-0004", "DEVI-0006"):
    outs = [x for x in ledger if x["设备编号"] == dev and x["流水类型"] == "移库出库"]
    ins = [x for x in ledger if x["设备编号"] == dev and x["流水类型"] == "移库签收"]
    check(f"{dev} 出库/签收流水各恰好一条", len(outs) == 1 and len(ins) == 1)
check("编号7无任何移库流水", not any(x["设备编号"] == "DEVI-0007" for x in ledger))
# 明细保留每台原领用责任
items = c.get(f"/api/business/device-move/batches/{bid}").json()["items"]
check("每台明细保留原领用责任", all("保留原领用责任" in x["备注说明"] for x in items))

print("\n全部场景校验通过 ✔")
