"""跨模块业务接口：真实数据流、角色看板、业务规则查询。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.business import (
    agency_referral_to_care_plan,
    assign_device_to_elder,
    assign_volunteer,
    check_care_level_escalation,
    community_manager_dashboard,
    determine_care_level,
    emergency_rescue_with_notify,
    evaluate_rehab_progress,
    health_manager_dashboard,
    link_health_file_to_elder,
    nurse_dashboard,
    plan_meal_from_care,
    rate_clean_service,
    rate_meal_service,
    record_fund_with_eval,
    record_mental_care_with_health,
    return_device,
    schedule_cleaning_from_care,
    schedule_health_check_from_file,
    schedule_home_visit_from_care_plan,
    schedule_medicine_from_health,
    schedule_rehab_from_care,
    update_health_from_check,
    verify_medication_adherence,
    visit_feedback_to_health,
)
from app.schemas import (
    CourseDevicePayload,
    LedgerPayload,
    MoveBatchPayload,
    MoveItemPayload,
)
from app.services import device_move, rehab_course

router = APIRouter(prefix="/api/business", tags=["跨模块业务"])


# ============================================================================
# 链 1：老人档案 → 健康档案 → 照护计划
# ============================================================================

@router.post("/link-health-to-elder")
def api_link_health_to_elder(elder_id: int, health_file_id: int) -> dict[str, Any]:
    """将健康档案关联到老人并推荐照护等级。"""
    return link_health_file_to_elder(elder_id, health_file_id)


@router.post("/determine-care-level")
def api_determine_care_level(
    elder_id: int,
    health_file_id: int,
) -> dict[str, Any]:
    """自动判定照护等级。"""
    return determine_care_level(auto=True, elder_id=elder_id, health_file_id=health_file_id)


# ============================================================================
# 链 2：照护计划 → 上门探访 → 健康档案
# ============================================================================

@router.post("/schedule-home-visit")
def api_schedule_home_visit(
    care_plan_id: int,
    visit_date: str = Query(description="探访日期"),
    visitor: str = Query(description="探访人"),
) -> dict[str, Any]:
    """从照护计划生成上门探访。"""
    return schedule_home_visit_from_care_plan(care_plan_id, visit_date, visitor)


@router.post("/visit-feedback-to-health")
def api_visit_feedback(
    visit_id: int,
    health_file_id: int,
    mental_state: str = Query(description="精神状态"),
    self_care: str = Query(description="生活自理"),
    abnormal_signs: str = Query(default="", description="异常体征"),
) -> dict[str, Any]:
    """探访结果回写健康档案。"""
    return visit_feedback_to_health(visit_id, health_file_id, mental_state, self_care, abnormal_signs)


# ============================================================================
# 链 3：照护计划 → 助餐配送
# ============================================================================

@router.post("/plan-meal")
def api_plan_meal(
    care_plan_id: int,
    meal_type: str = Query(description="餐食类型"),
    delivery_addr: str = Query(description="配送地址"),
    delivery_time: str = Query(description="送达时间"),
    elder_id: int | None = Query(default=None, description="关联老人ID"),
) -> dict[str, Any]:
    """从照护计划创建助餐配送单。"""
    return plan_meal_from_care(care_plan_id, meal_type, delivery_addr, delivery_time, elder_id)


# ============================================================================
# 链 4：健康档案 → 用药提醒
# ============================================================================

@router.post("/schedule-medicine")
def api_schedule_medicine(
    health_file_id: int,
    elder_id: int = Query(description="关联老人ID"),
) -> dict[str, Any]:
    """从健康档案生成用药提醒。"""
    return schedule_medicine_from_health(health_file_id, elder_id)


@router.post("/verify-medication-adherence")
def api_verify_medication(
    visit_id: int,
    medicine_rem_ids: str = Query(description="用药提醒ID列表(逗号分隔)"),
    result: str = Query(description="核实结果"),
) -> dict[str, Any]:
    """核实用药依从性。"""
    ids = [int(x.strip()) for x in medicine_rem_ids.split(",") if x.strip()]
    return verify_medication_adherence(visit_id, ids, result)


# ============================================================================
# 链 5：照护计划 → 康复训练 → 健康检查
# ============================================================================

@router.post("/schedule-rehab")
def api_schedule_rehab(
    care_plan_id: int,
    elder_id: int,
    train_items: str = Query(description="训练项目"),
    frequency: str = Query(description="训练频次"),
) -> dict[str, Any]:
    """从照护计划生成康复训练。"""
    return schedule_rehab_from_care(care_plan_id, elder_id, train_items, frequency)


@router.post("/evaluate-rehab-progress")
def api_evaluate_rehab(rehab_id: int, progress: str = Query(description="进展评估")) -> dict[str, Any]:
    """评估康复训练进展。"""
    return evaluate_rehab_progress(rehab_id, progress)


# ============================================================================
# 链 6：健康档案 → 定期体检
# ============================================================================

@router.post("/schedule-health-check")
def api_schedule_health_check(
    health_file_id: int,
    elder_id: int,
    check_date: str = Query(description="体检日期"),
    agency: str = Query(description="体检机构"),
) -> dict[str, Any]:
    """基于健康档案安排体检。"""
    return schedule_health_check_from_file(health_file_id, elder_id, check_date, agency)


@router.post("/update-health-from-check")
def api_update_health_from_check(check_id: int) -> dict[str, Any]:
    """体检结果回写健康档案。"""
    return update_health_from_check(check_id)


# ============================================================================
# 链 7：紧急救助 → 家属通知 → 健康档案
# ============================================================================

@router.post("/emergency-rescue")
def api_emergency_rescue(
    elder_id: int,
    rescue_time: str = Query(description="求助时间"),
    rescue_method: str = Query(description="求助方式"),
    response_minutes: int = Query(description="响应时长(分钟)"),
    result: str = Query(description="处置结果"),
) -> dict[str, Any]:
    """紧急救助（含家属通知和健康档案更新）。"""
    return emergency_rescue_with_notify(elder_id, rescue_time, rescue_method, response_minutes, result)


# ============================================================================
# 链 8：照护计划 → 居家清洁 → 服务评价
# ============================================================================

@router.post("/schedule-cleaning")
def api_schedule_cleaning(
    care_plan_id: int,
    clean_items: str = Query(description="清洁项目"),
    duration: str = Query(description="服务时长"),
    supplies: str = Query(default="", description="清洁用品"),
) -> dict[str, Any]:
    """安排居家清洁。"""
    return schedule_cleaning_from_care(care_plan_id, clean_items, duration, supplies)


@router.post("/rate-meal")
def api_rate_meal(
    evaluator: str = Query(description="评价对象"),
    meal_id: int = Query(description="助餐配送ID"),
    score: int = Query(description="评分 1-5"),
    feedback: str = Query(default="", description="反馈建议"),
) -> dict[str, Any]:
    """评价助餐配送服务。"""
    return rate_meal_service(evaluator, meal_id, score, feedback)


@router.post("/rate-clean")
def api_rate_clean(
    evaluator: str = Query(description="评价对象"),
    clean_id: int = Query(description="清洁任务ID"),
    score: int = Query(description="评分 1-5"),
    feedback: str = Query(default="", description="反馈建议"),
) -> dict[str, Any]:
    """评价居家清洁服务。"""
    return rate_clean_service(evaluator, clean_id, score, feedback)


# ============================================================================
# 链 9：志愿者调配
# ============================================================================

@router.post("/assign-volunteer")
def api_assign_volunteer(
    volunteer_id: int,
    target_type: str = Query(description="目标类型: home_visit / activity_org"),
    target_id: int = Query(description="目标ID"),
    schedule: str = Query(default="2小时", description="排班时长"),
) -> dict[str, Any]:
    """分配志愿者到探访或活动。"""
    return assign_volunteer(volunteer_id, target_type, target_id, schedule)


# ============================================================================
# 链 10：辅具管理
# ============================================================================

@router.post("/assign-device")
def api_assign_device(
    device_id: int,
    elder_id: int,
    rental_days: int | None = Query(default=None, description="租借天数"),
) -> dict[str, Any]:
    """分配辅具给老人。"""
    return assign_device_to_elder(device_id, elder_id, rental_days)


@router.post("/return-device")
def api_return_device(device_id: int) -> dict[str, Any]:
    """归还辅具。"""
    return return_device(device_id)


# ============================================================================
# 链 11：心理关怀
# ============================================================================

@router.post("/record-mental-care")
def api_record_mental_care(
    elder_id: int,
    assessment_tool: str = Query(description="评估工具"),
    mood: str = Query(description="主要情绪"),
    intervention: str = Query(description="干预方式"),
) -> dict[str, Any]:
    """记录心理关怀并同步健康档案。"""
    return record_mental_care_with_health(elder_id, assessment_tool, mood, intervention)


# ============================================================================
# 链 12：机构对接 → 照护计划
# ============================================================================

@router.post("/agency-to-care-plan")
def api_agency_to_care_plan(agency_link_id: int) -> dict[str, Any]:
    """机构对接记录转为照护计划。"""
    return agency_referral_to_care_plan(agency_link_id)


# ============================================================================
# 链 13：经费使用 → 服务评价
# ============================================================================

@router.post("/record-fund")
def api_record_fund(
    project: str = Query(description="支出项目"),
    amount: float = Query(description="金额"),
    date: str = Query(description="支出日期"),
    related_service_type: str | None = Query(default=None, description="关联服务类型"),
    related_service_id: int | None = Query(default=None, description="关联服务ID"),
) -> dict[str, Any]:
    """登记支出并关联服务评价。"""
    return record_fund_with_eval(project, amount, date, related_service_type, related_service_id)


# ============================================================================
# 照护等级升级检测
# ============================================================================

@router.get("/care-level-escalation/{elder_id}")
def api_check_escalation(elder_id: int) -> dict[str, Any]:
    """综合评估是否需要升级照护等级。"""
    return check_care_level_escalation(elder_id)


# ============================================================================
# 角色看板
# ============================================================================

@router.get("/dashboard/community-manager")
def api_community_manager_dashboard() -> dict[str, Any]:
    """社区管家看板。"""
    return community_manager_dashboard()


@router.get("/dashboard/nurse")
def api_nurse_dashboard() -> dict[str, Any]:
    """护理员看板。"""
    return nurse_dashboard()


@router.get("/dashboard/health-manager")
def api_health_manager_dashboard() -> dict[str, Any]:
    """健康管理师看板。"""
    return health_manager_dashboard()


# ============================================================================
# 链 14：辅具批量移库 → 库存台账 → 康复训练课程确认
# ============================================================================

@router.post("/device-move/batches")
def api_create_move_batch(payload: MoveBatchPayload) -> dict[str, Any]:
    """库管按移库交接清单发起批量移库，只能移动清单上点名的辅具。"""
    return device_move.create_move_batch(
        payload.device_ids,
        target_location=payload.target_location,
        keeper=payload.keeper,
        remark=payload.remark or "",
    )


@router.get("/device-move/batches")
def api_list_move_batches() -> dict[str, Any]:
    """移库交接清单列表。"""
    batches = device_move.list_move_batches()
    return {"items": batches, "total": len(batches)}


@router.get("/device-move/batches/{batch_id}")
def api_get_move_batch(batch_id: int) -> dict[str, Any]:
    """清单详情：批次主信息 + 每台辅具的交割明细。"""
    batch = device_move.get_move_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail=f"移库交接清单 {batch_id} 不存在")
    return {"batch": batch, "items": device_move.list_move_items(batch_id)}


@router.post("/device-move/batches/{batch_id}/dispatch")
def api_dispatch_move_item(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """原库办理单台出库；重复调用幂等，不产生重复交割。"""
    return device_move.dispatch_move_item(
        batch_id, payload.device_id, handler=payload.handler
    )


@router.post("/device-move/batches/{batch_id}/retry-dispatch")
def api_retry_dispatch(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """批量重试出库：已交割的跳过，未出库的补办，全程幂等。"""
    return device_move.retry_dispatch_batch(batch_id, handler=payload.handler)


@router.post("/device-move/batches/{batch_id}/suspend")
def api_suspend_move_item(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """暂扣某台辅具的出库确认（领用结果未核实）。"""
    return device_move.suspend_move_item(
        batch_id, payload.device_id, reason=payload.reason or "领用结果待核实"
    )


@router.post("/device-move/batches/{batch_id}/supplement-pickup")
def api_supplement_pickup(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """原老师确认取走设备后补交领用结果，保留未办出库交割状态。"""
    return device_move.supplement_pickup(
        batch_id,
        payload.device_id,
        handler=payload.handler,
        note=payload.note or "原老师已取走设备",
    )


@router.post("/device-move/batches/{batch_id}/receive")
def api_receive_move_item(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """新库签收单台辅具。"""
    return device_move.receive_move_item(
        batch_id, payload.device_id, handler=payload.handler
    )


@router.post("/device-move/batches/{batch_id}/receive-all")
def api_receive_move_batch(batch_id: int, payload: MoveItemPayload) -> dict[str, Any]:
    """新库批量签收已出库的辅具。"""
    return device_move.receive_move_batch(batch_id, handler=payload.handler)


@router.get("/device-ledger")
def api_list_ledger(device_id: int | None = Query(default=None)) -> dict[str, Any]:
    """库存台账流水（只追加不改写），可按辅具筛选。"""
    items = device_move.list_ledger(device_id)
    return {"items": items, "total": len(items)}


@router.post("/device-ledger/issue")
def api_record_issue(payload: LedgerPayload) -> dict[str, Any]:
    """补报领用结果，原记录保留，只追加新流水。"""
    return device_move.record_ledger_issue(
        payload.device_id,
        handler=payload.handler,
        result=payload.result,
        elder_name=payload.elder_name or "",
    )


@router.post("/device-ledger/return")
def api_record_return(payload: LedgerPayload) -> dict[str, Any]:
    """登记归还检查结果。"""
    return device_move.record_ledger_return(
        payload.device_id, handler=payload.handler, result=payload.result
    )


@router.post("/rehab-courses/apply-device")
def api_apply_device_for_course(payload: CourseDevicePayload) -> dict[str, Any]:
    """排课员为课程申请辅具并关联移库交接清单。"""
    return rehab_course.apply_device_for_course(
        payload.course_id, payload.device_id, move_list_id=payload.move_list_id
    )


@router.post("/rehab-courses/{course_id}/confirm")
def api_confirm_rehab_course(course_id: int) -> dict[str, Any]:
    """确认课程：只有所需辅具完成出库才能确认。"""
    return rehab_course.confirm_rehab_course(course_id)


@router.get("/rehab-courses/dispatch")
def api_course_dispatch_overview() -> dict[str, Any]:
    """训练页核对：可确认的课程、被阻塞课程与未办交割设备。"""
    return rehab_course.pending_dispatch_overview()


@router.get("/rehab-courses")
def api_list_courses() -> dict[str, Any]:
    """课程与辅具交割状态对照。"""
    items = rehab_course.list_courses_with_dispatch()
    return {"items": items, "total": len(items)}