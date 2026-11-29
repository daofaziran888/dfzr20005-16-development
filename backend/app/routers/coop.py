"""供应商协办受控入口路由。

与通用资源路由不同，这里的每个动作都带有授权/来源校验，不开放任意登记：
- 客服侧：分派授权、改派（来源更正）、领取凭据、安排现场复核、出具结论、查卷宗。
- 协办人侧：受控入口仅返回当前授权来源的分派与本人提交，不含其他来源、
  买家联系方式或无关投诉。

注意：本路由须在通用资源路由 resource 之前注册，否则 /api/coop/... 会被
通用路由的 /api/{module} 动态段抢先匹配。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import (
    ActionResult,
    CoopConclusionPayload,
    CoopDispatchPayload,
    CoopEvidencePayload,
    CoopReassignPayload,
    CoopReviewPayload,
)
from app.services.coop_assist import coop_service

router = APIRouter(prefix="/api/coop", tags=["供应商协办"])


def _require(entry, message: str) -> dict:
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return entry


@router.post("/assignments", response_model=ActionResult)
def dispatch(payload: CoopDispatchPayload) -> ActionResult:
    """客服按来源分派供应商协办，按真实蜂场归属给出已授权查证范围。"""
    entry, message = coop_service.dispatch(payload.values)
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message="协办授权已分派", entry=entry)


@router.post("/assignments/{assignment_id}/reassign", response_model=ActionResult)
def reassign(assignment_id: int, payload: CoopReassignPayload) -> ActionResult:
    """蜂场更正桶实际来源后改派；旧分派留痕，历史签发材料不回写。"""
    entry, message = coop_service.reassign(assignment_id, payload.model_dump())
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message="来源更正，授权已改派给新来源协办人", entry=entry)


@router.post("/evidence", response_model=ActionResult)
def submit_evidence(payload: CoopEvidencePayload) -> ActionResult:
    """协办人受控入口：校验生效授权与授权时段后签发采收凭据。"""
    entry, message = coop_service.submit_evidence(payload.model_dump())
    if entry is None:
        raise HTTPException(status_code=403, detail=message)
    return ActionResult(ok=True, message="采收凭据已签发，等待客服领取", entry=entry)


@router.post("/evidence/{evidence_id}/collect", response_model=ActionResult)
def collect_evidence(evidence_id: int) -> ActionResult:
    """客服领取协办人交回的凭据，进入案件卷宗。"""
    entry, message = coop_service.collect_evidence(evidence_id)
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message="凭据已由客服领取", entry=entry)


@router.post("/reviews", response_model=ActionResult)
def schedule_review(payload: CoopReviewPayload) -> ActionResult:
    """客服安排现场复核；同一桶只允许一条进行中的复核。"""
    entry, message = coop_service.schedule_review(payload.values)
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message="现场复核已安排", entry=entry)


@router.post("/reviews/{review_id}/conclude", response_model=ActionResult)
def conclude_review(review_id: int, payload: CoopConclusionPayload) -> ActionResult:
    """出具复核结论：凭据须确属该桶且至少一份来自当前实际来源；同一桶一份结论。"""
    entry, message = coop_service.conclude_review(review_id, payload.model_dump())
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return ActionResult(ok=True, message="现场复核已结案，同一桶形成唯一有效结论", entry=entry)


@router.get("/portal")
def portal(assistant: str = Query(..., description="协办人姓名（受控入口身份）")) -> dict:
    """协办人视图：当前授权来源、授权桶号与本人提交；不共享其他来源与案件隐私。"""
    return coop_service.portal(assistant)


@router.get("/case-file")
def case_file(
    blend: int = Query(..., description="调配批次 ID"),
    bucket: str = Query(..., description="桶号"),
) -> dict:
    """客服案件卷宗：授权分派（含改派留痕）、全部凭据与复核结论对照。"""
    result = coop_service.case_file(blend, bucket)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result["message"])
    return result
