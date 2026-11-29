"""供应商协办三张表的只读资源服务。

写入与状态流转全部走 app.services.coop_assist 的受控逻辑和 /api/coop/* 路由；
这里仅向通用资源路由开放列表/详情查询，供客服工作台刷新表格。
显式拒绝通用登记与动作入口，确保协办材料只能通过受控入口产生。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class _ReadOnlyCoopService(BaseModuleService):
    REQUIRED_FIELDS: list[str] = []
    ACTION_RULES: dict[str, str] = {}

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        return None, ["协办数据须通过 /api/coop 受控入口办理，通用登记已关闭"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        return None, "协办数据须通过 /api/coop 受控入口办理，通用动作已关闭"


class CoopAssignmentService(_ReadOnlyCoopService):
    MODULE = "coop_assignment"
    ENTITY = "协办授权分派"
    LIST_FIELDS = [
        "登记编号", "关联调配批次", "桶号", "授权来源", "来源名称", "协办人",
        "授权开始", "授权结束", "关联客诉", "状态", "前序分派", "改派原因",
        "负责人", "生效版本", "备注说明",
    ]
    STATUS_ORDER = ["生效中", "已改派", "已到期"]


class CoopEvidenceService(_ReadOnlyCoopService):
    MODULE = "coop_evidence"
    ENTITY = "采收凭据"
    LIST_FIELDS = [
        "登记编号", "关联调配批次", "桶号", "凭据类型", "附件名称", "来源说明",
        "关联授权", "签发来源", "签发来源名称", "协办人", "签发时间",
        "领取状态", "领取时间", "状态", "负责人", "生效版本", "备注说明",
    ]
    STATUS_ORDER = ["已签发", "已领取"]


class CoopReviewService(_ReadOnlyCoopService):
    MODULE = "coop_review"
    ENTITY = "现场复核"
    LIST_FIELDS = [
        "登记编号", "关联调配批次", "桶号", "复核类型", "安排时间",
        "复核依据桶号", "关联客诉", "当前实际来源", "当前实际来源名称",
        "结论", "引用凭据", "结案时间", "状态", "负责人", "生效版本", "备注说明",
    ]
    STATUS_ORDER = ["待复核", "复核中", "已结案"]
