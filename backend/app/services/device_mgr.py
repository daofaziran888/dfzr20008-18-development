"""辅具管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

库位与移库相关字段随设备一起展示；真正的移库状态流转由
app/services/device_move.py 中的业务函数负责，路由层不做业务判断。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DeviceMgrService(BaseModuleService):
    MODULE = "device_mgr"
    ENTITY = "辅具设备"
    OPERATION_TERM = "登记辅具"
    LIST_FIELDS = [
        "设备名称", "设备型号", "使用对象", "租借状态", "库位",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["设备名称", "设备型号", "使用对象"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记辅具": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
