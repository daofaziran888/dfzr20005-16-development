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


class CoopDispatchPayload(BaseModel):
    """客服按来源分派供应商协办。"""
    values: dict[str, Any] = Field(default_factory=dict)


class CoopReassignPayload(BaseModel):
    """来源更正后改派：新授权来源、新协办人、新授权时段与更正原因。"""
    新授权来源: int
    新协办人: str
    授权开始: str
    授权结束: str
    改派原因: str
    负责人: str | None = None
    备注说明: str | None = None


class CoopEvidencePayload(BaseModel):
    """协办人通过受控入口交回采收凭据。"""
    关联调配批次: int
    桶号: str
    协办人: str
    附件名称: str
    凭据类型: str | None = None
    来源说明: str | None = None
    备注说明: str | None = None


class CoopReviewPayload(BaseModel):
    """客服安排现场复核。"""
    values: dict[str, Any] = Field(default_factory=dict)


class CoopConclusionPayload(BaseModel):
    """客服出具复核结论：引用可核对的桶号凭据，且必须含实际来源补证。"""
    结论: str
    引用凭据: list[int] = Field(default_factory=list)
    备注说明: str | None = None
