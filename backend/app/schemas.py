"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class MoveBatchPayload(BaseModel):
    device_ids: list[int] = Field(default_factory=list)
    target_location: str
    keeper: str
    remark: str | None = None


class MoveItemPayload(BaseModel):
    device_id: int
    handler: str = ""
    reason: str | None = None
    note: str | None = None


class CourseDevicePayload(BaseModel):
    course_id: int
    device_id: int
    move_list_id: int | None = None


class LedgerPayload(BaseModel):
    device_id: int
    handler: str
    result: str
    elder_name: str | None = None
