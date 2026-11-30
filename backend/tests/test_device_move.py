"""辅具批量移库端到端场景测试。

覆盖题目要求：
- 库管按移库交接清单批量交割多台辅具，保留每台领用责任；
- 编号 3 领用结果补报、暂扣出库确认、原老师取走后可补交；
- 编号 4 已归还检查可用，排课员为下午课申请；
- 只能移动清单上的设备，同型号编号 7 保持原库位；
- 一台辅具移库完成后只能由一个库位发给训练，批量重试幂等不重复交割；
- 已报领用/已归还原记录保留原编号、经手人及盘点处理结果；
- 课程关联移库交接清单，只有完成出库的辅具才能确认课程。
"""
from __future__ import annotations

import pytest


class TestBatchMoveLifecycle:
    """三台辅具（编号 3/4/6）批量移库的完整生命周期。"""

    def _create_batch(self, client):
        resp = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 4, 6],
            "target_location": "辅具二库",
            "keeper": "库管-王",
            "remark": "下午批量移库",
        })
        assert resp.status_code == 200
        return resp.json()

    def test_create_batch_only_lists_named_devices(self, client, seed_store):
        data = self._create_batch(client)
        assert data["ok"] is True
        batch_id = data["batch_id"]
        assert data["entry"]["设备总数"] == 3
        assert data["entry"]["未交割数"] == 3
        # 同型号编号 7 不在清单上，库位保持不变
        device7 = client.get("/api/device_mgr/7").json()
        assert device7["库位"] == "辅具二库"
        assert device7["移库清单ID"] == 0
        # 清单上的设备挂接了批次
        for device_id in (3, 4, 6):
            row = client.get(f"/api/device_mgr/{device_id}").json()
            assert row["移库清单ID"] == batch_id

    def test_cannot_create_batch_with_duplicate_or_cross_location(self, client, seed_store):
        # 重复设备
        resp = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 3], "target_location": "辅具二库", "keeper": "库管-王"})
        assert resp.json()["ok"] is False
        # 编号 7 在辅具二库，与编号 3 不同库位，禁止同批
        resp = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 7], "target_location": "辅具三库", "keeper": "库管-王"})
        data = resp.json()
        assert data["ok"] is False
        assert "同一原库位" in data["message"]

    def test_dispatch_non_listed_device_rejected(self, client, seed_store):
        batch = self._create_batch(client)
        resp = client.post(f"/api/business/device-move/batches/{batch['batch_id']}/dispatch",
                           json={"device_id": 7, "handler": "库管-王"})
        data = resp.json()
        assert data["ok"] is False
        assert "不在清单" in data["message"]
        # 编号 7 库位纹丝不动
        assert client.get("/api/device_mgr/7").json()["库位"] == "辅具二库"

    def test_dispatch_is_idempotent_and_ledger_not_duplicated(self, client, seed_store):
        batch = self._create_batch(client)
        bid = batch["batch_id"]
        before = client.get("/api/business/device-ledger?device_id=4").json()["total"]
        first = client.post(f"/api/business/device-move/batches/{bid}/dispatch",
                            json={"device_id": 4, "handler": "库管-王"}).json()
        assert first["ok"] is True
        # 重复办理同一台：幂等成功但不新增流水
        second = client.post(f"/api/business/device-move/batches/{bid}/dispatch",
                             json={"device_id": 4, "handler": "库管-王"}).json()
        assert second["ok"] is True
        assert second.get("idempotent") is True
        after = client.get("/api/business/device-ledger?device_id=4").json()["total"]
        assert after == before + 1
        device4 = client.get("/api/device_mgr/4").json()
        assert device4["库位"] == "在途"
        assert device4["租借状态"] == "移库在途"

    def test_retry_dispatch_skips_done_and_keeps_responsibility(self, client, seed_store):
        batch = self._create_batch(client)
        bid = batch["batch_id"]
        # 先出库编号 4
        client.post(f"/api/business/device-move/batches/{bid}/dispatch",
                    json={"device_id": 4, "handler": "库管-王"})
        # 批量重试：编号 3、6 补办，编号 4 跳过
        retry = client.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
                            json={"device_id": 0, "handler": "库管-王"}).json()
        assert retry["ok"] is True
        assert retry["batch"]["已出库数"] == 3
        assert retry["batch"]["未交割数"] == 0
        # 再次重试全部幂等跳过，台账不新增
        ledger_before = client.get("/api/business/device-ledger").json()["total"]
        client.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
                    json={"device_id": 0, "handler": "库管-王"})
        assert client.get("/api/business/device-ledger").json()["total"] == ledger_before
        # 明细保留了原领用责任备注
        items = client.get(f"/api/business/device-move/batches/{bid}").json()["items"]
        assert all("保留原领用责任" in item["备注说明"] for item in items)

    def test_full_receive_moves_devices_to_new_location(self, client, seed_store):
        batch = self._create_batch(client)
        bid = batch["batch_id"]
        client.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
                    json={"device_id": 0, "handler": "库管-王"})
        receive = client.post(f"/api/business/device-move/batches/{bid}/receive-all",
                              json={"device_id": 0, "handler": "库管-赵"}).json()
        assert receive["ok"] is True
        assert receive["batch"]["状态"] == "已完成"
        for device_id in (3, 4, 6):
            row = client.get(f"/api/device_mgr/{device_id}").json()
            assert row["库位"] == "辅具二库"
            assert row["移库清单ID"] == 0
        # 编号 7 自始至终留在原库位
        assert client.get("/api/device_mgr/7").json()["库位"] == "辅具二库"

    def test_receive_before_dispatch_blocked(self, client, seed_store):
        batch = self._create_batch(client)
        bid = batch["batch_id"]
        resp = client.post(f"/api/business/device-move/batches/{bid}/receive",
                           json={"device_id": 3, "handler": "库管-赵"})
        assert resp.json()["ok"] is False


class TestSuspendAndSupplement:
    """编号 3 暂扣出库确认、领用补报与补交。"""

    def test_suspend_blocks_dispatch_and_supplement_keeps_item_open(self, client, seed_store):
        batch = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 4, 6], "target_location": "辅具二库",
            "keeper": "库管-王"}).json()
        bid = batch["batch_id"]
        # 暂扣编号 3 的出库确认
        suspended = client.post(f"/api/business/device-move/batches/{bid}/suspend", json={
            "device_id": 3, "reason": "老师是否已取走设备尚未核实"}).json()
        assert suspended["ok"] is True
        # 暂扣期间出库被拒绝
        blocked = client.post(f"/api/business/device-move/batches/{bid}/dispatch",
                              json={"device_id": 3, "handler": "库管-王"}).json()
        assert blocked["ok"] is False
        # 原老师确认取走，补交领用结果
        supplement = client.post(
            f"/api/business/device-move/batches/{bid}/supplement-pickup",
            json={"device_id": 3, "handler": "护理员-李",
                  "note": "原老师上午已取走编号3"}).json()
        assert supplement["ok"] is True
        assert supplement["entry"]["状态"] == "已暂扣(已补交)"
        # 补交不自动出库，仍是未办交割
        overview = client.get("/api/business/rehab-courses/dispatch").json()
        open_codes = [item["device_code"] for item in overview["open_move_items"]]
        assert "DEVI-0003" in open_codes
        # 台账新增一条领用补交流水，原领用流水仍在
        ledger = client.get("/api/business/device-ledger?device_id=3").json()["items"]
        types = [row["流水类型"] for row in ledger]
        assert "领用" in types and "领用补交" in types

    def test_original_ledger_records_preserved(self, client, seed_store):
        """已报领用和已归还的原记录保留原编号、经手人及盘点处理结果。"""
        ledger = client.get("/api/business/device-ledger").json()["items"]
        issue3 = next(row for row in ledger if row["业务键"] == "issue:3:202511250920")
        assert issue3["设备编号"] == "DEVI-0003"
        assert issue3["经手人"] == "护理员-李"
        assert "待确认" in issue3["盘点处理结果"]
        return4 = next(row for row in ledger
                       if row["业务键"] == "return:4:202511251110")
        assert return4["经手人"] == "护理员-张"
        assert "经检查可用" in return4["盘点处理结果"]

    def test_supplement_requires_suspended_state(self, client, seed_store):
        batch = client.post("/api/business/device-move/batches", json={
            "device_ids": [4], "target_location": "辅具二库",
            "keeper": "库管-王"}).json()
        resp = client.post(
            f"/api/business/device-move/batches/{batch['batch_id']}/supplement-pickup",
            json={"device_id": 4, "handler": "护理员-李", "note": "x"})
        assert resp.json()["ok"] is False

    def test_dispatch_allowed_after_supplement_and_batch_completes(self, client, seed_store):
        """原老师取走设备补交后，库管核实可补办出库，批次最终完成。"""
        batch = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 4], "target_location": "辅具二库",
            "keeper": "库管-王"}).json()
        bid = batch["batch_id"]
        client.post(f"/api/business/device-move/batches/{bid}/suspend",
                    json={"device_id": 3, "reason": "领用结果待核实"})
        client.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
                    json={"device_id": 0, "handler": "库管-王"})
        client.post(f"/api/business/device-move/batches/{bid}/supplement-pickup",
                    json={"device_id": 3, "handler": "护理员-李", "note": "已取走"})
        # 批量重试此时应覆盖已补交的编号3
        retry = client.post(f"/api/business/device-move/batches/{bid}/retry-dispatch",
                            json={"device_id": 0, "handler": "库管-王"}).json()
        assert retry["batch"]["已出库数"] == 2
        done = client.post(f"/api/business/device-move/batches/{bid}/receive-all",
                           json={"device_id": 0, "handler": "库管-赵"}).json()
        assert done["ok"] is True
        assert done["batch"]["状态"] == "已完成"


class TestCourseConfirmation:
    """康复训练课程与移库交割联动。"""

    def _batch_with_partial_dispatch(self, client):
        batch = client.post("/api/business/device-move/batches", json={
            "device_ids": [3, 4, 6], "target_location": "辅具二库",
            "keeper": "库管-王"}).json()
        bid = batch["batch_id"]
        # 编号 3 暂扣；编号 4、6 出库
        client.post(f"/api/business/device-move/batches/{bid}/suspend",
                    json={"device_id": 3, "reason": "领用结果待核实"})
        for device_id in (4, 6):
            client.post(f"/api/business/device-move/batches/{bid}/dispatch",
                        json={"device_id": device_id, "handler": "库管-王"})
        return bid

    def test_apply_and_confirm_course_requires_dispatched_device(self, client, seed_store):
        bid = self._batch_with_partial_dispatch(client)
        # 排课员给下午课（课程6）申请编号 4，并关联移库清单
        applied = client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 6, "device_id": 4, "move_list_id": bid}).json()
        assert applied["ok"] is True
        assert applied["entry"]["关联移库清单ID"] == f"MOVE-{bid:04d}"
        # 编号 4 已出库 → 课程可确认
        confirmed = client.post("/api/business/rehab-courses/6/confirm").json()
        assert confirmed["ok"] is True
        assert confirmed["entry"]["课程状态"] == "已确认"

    def test_course_blocked_when_device_not_dispatched(self, client, seed_store):
        bid = self._batch_with_partial_dispatch(client)
        # 课程 7 申请编号 3（暂扣、未出库）
        client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 7, "device_id": 3, "move_list_id": bid})
        blocked = client.post("/api/business/rehab-courses/7/confirm").json()
        assert blocked["ok"] is False
        assert blocked["blocked_device"]["device_code"] == "DEVI-0003"
        assert blocked["blocked_device"]["move_state"] == "已暂扣"

    def test_one_device_only_one_issuing_location(self, client, seed_store):
        """同一台辅具不能发给两节已确认课程。"""
        bid = self._batch_with_partial_dispatch(client)
        client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 6, "device_id": 4, "move_list_id": bid})
        client.post("/api/business/rehab-courses/6/confirm")
        # 另一节课再申请同一台编号 4
        client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 7, "device_id": 4, "move_list_id": bid})
        rejected = client.post("/api/business/rehab-courses/7/confirm").json()
        assert rejected["ok"] is False
        assert "一个库位" in rejected["message"]

    def test_apply_device_not_on_list_rejected(self, client, seed_store):
        bid = self._batch_with_partial_dispatch(client)
        resp = client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 6, "device_id": 7, "move_list_id": bid})
        assert resp.json()["ok"] is False

    def test_dispatch_overview_lists_confirmable_and_open_items(self, client, seed_store):
        bid = self._batch_with_partial_dispatch(client)
        client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 6, "device_id": 4, "move_list_id": bid})
        client.post("/api/business/rehab-courses/apply-device", json={
            "course_id": 7, "device_id": 3, "move_list_id": bid})
        overview = client.get("/api/business/rehab-courses/dispatch").json()
        confirmable_ids = [c["device_id"] for c in overview["confirmable_courses"]]
        blocked_ids = [c["device_id"] for c in overview["blocked_courses"]]
        assert 4 in confirmable_ids
        assert 3 in blocked_ids
        open_states = {item["device_code"]: item["state"]
                       for item in overview["open_move_items"]}
        assert open_states["DEVI-0003"] == "已暂扣"


class TestLedgerAppendOnly:
    """台账只追加不改写，补报领用/归还不影响历史流水。"""

    @pytest.mark.parametrize("module", ["device_move", "device_move_item", "device_ledger"])
    def test_generic_create_blocked_for_readonly_modules(self, client, seed_store, module):
        """移库三表只能走业务接口，通用登记入口必须关闭。"""
        resp = client.post(f"/api/{module}", json={"values": {"清单编号": "X"}})
        data = resp.json()
        assert data["ok"] is False
        assert resp.status_code == 200

    @pytest.mark.parametrize("module", ["device_move", "device_move_item", "device_ledger"])
    def test_generic_action_blocked_for_readonly_modules(self, client, seed_store, module):
        resp = client.post(f"/api/{module}/1/actions", json={"action": "提交确认"})
        assert resp.json()["ok"] is False

    def test_extra_issue_and_return_append_only(self, client, seed_store):
        before = client.get("/api/business/device-ledger?device_id=3").json()["total"]
        added = client.post("/api/business/device-ledger/issue", json={
            "device_id": 3, "handler": "护理员-李",
            "result": "领用结果补报：老师已取走", "elder_name": "刘建国"}).json()
        assert added["ok"] is True
        after = client.get("/api/business/device-ledger?device_id=3").json()
        assert after["total"] == before + 1
        # 原始流水内容未被改写
        original = next(row for row in after["items"]
                        if row["业务键"] == "issue:3:202511250920")
        assert original["盘点处理结果"] == "上午领用结果待确认：老师是否已取走设备尚未核实"

    def test_return_registration_marks_device_available(self, client, seed_store):
        resp = client.post("/api/business/device-ledger/return", json={
            "device_id": 4, "handler": "护理员-张",
            "result": "已归还，经检查可用"}).json()
        assert resp["ok"] is True
        device4 = client.get("/api/device_mgr/4").json()
        assert device4["租借状态"] == "在库"
        assert device4["使用对象"] == "空置"
