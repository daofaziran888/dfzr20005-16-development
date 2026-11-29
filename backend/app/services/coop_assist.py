"""供应商协办领域服务。

客服受理批次客诉后，按来源（真实蜂场归属）向供应商协办人分派授权查证；
协办人只能在受控入口、授权时段内、针对被授权的桶号交回采收凭据。

三张内存表（均在 app.seed 中初始化为空，由客服在受控入口办理）：

- coop_assignment：协办授权分派。一条分派对应「调配批次 + 桶号 + 来源蜂场 + 协办人」
  与授权时段；来源更正时旧分派改派留痕，新分派承接当前实际来源。
- coop_evidence：协办人交回的采收凭据（如称重附件）。签发瞬间固化实际来源与提交者，
  授权变更不回写历史材料；客服领取后进入案件卷宗。
- coop_review：客服安排的现场复核与结论。同一桶号只允许形成一份有效结论。

关键不变量：
1. 协办人只能查看当前授权来源的分派，并核对自己的提交；其他来源、买家联系方式、
   无关投诉一律不对外共享（见 portal 视图的字段白名单）。
2. 授权变更前已办成的核验材料保留实际来源与提交者，仍可由客服对照案件。
3. 改派后旧协办人不能再以其名义办理新的查证（其分派已非生效）。
4. 现场复核必须有实际依据：引用凭据须确属该桶，且至少一份来自当前实际来源。
5. 同一桶号只形成一份有效（已结案）结论。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.store import store

# 三张表的登记编号前缀
ASSIGN_PREFIX = "COOP-A"
EVIDENCE_PREFIX = "COOP-E"
REVIEW_PREFIX = "COOP-R"

# 分派/凭据/复核的状态集合
ASSIGN_ACTIVE = "生效中"
ASSIGN_REASSIGNED = "已改派"
ASSIGN_EXPIRED = "已到期"

EVIDENCE_ISSUED = "已签发"
EVIDENCE_COLLECTED = "已领取"

REVIEW_OPEN_STATES = ("待复核", "复核中")
REVIEW_CLOSED = "已结案"


class CoopAssistService:
    """供应商协办受控办理逻辑，不经过通用资源路由的任意登记入口。"""

    MODULE = "coop_assignment"

    # ------------------------------------------------------------------
    # 基础工具
    # ------------------------------------------------------------------
    @staticmethod
    def _next_id(table: str) -> int:
        rows = store.rows(table)
        return max((int(row.get("id", 0)) for row in rows), default=0) + 1

    @staticmethod
    def _next_seq(prefix: str) -> str:
        """按三张表中同前缀登记编号的最大序号生成新编号。"""
        seq = 0
        for table in ("coop_assignment", "coop_evidence", "coop_review"):
            for row in store.rows(table):
                code = str(row.get("登记编号", ""))
                if code.startswith(prefix):
                    tail = code[len(prefix):].split("-")[0]
                    if tail.isdigit():
                        seq = max(seq, int(tail))
        return f"{prefix}{seq + 1:03d}"

    @staticmethod
    def _parse_date(value: Any) -> date | None:
        if value is None:
            return None
        try:
            return datetime.strptime(str(value), "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return None

    def _apiary_name(self, apiary_id: int) -> str:
        apiary = store.find("apiary_site", apiary_id)
        if apiary is None:
            return f"蜂场{apiary_id}"
        return f"{apiary_id}号蜂场（{apiary.get('地理位置', '')}）"

    def _find_active_assignment(
        self, blend_id: int, bucket_no: str, apiary_id: int | None = None,
        assistant: str | None = None,
    ) -> dict[str, Any] | None:
        for row in store.rows("coop_assignment"):
            if row.get("状态") != ASSIGN_ACTIVE:
                continue
            if int(row.get("关联调配批次", 0)) != blend_id or str(row.get("桶号")) != str(bucket_no):
                continue
            if apiary_id is not None and int(row.get("授权来源", 0)) != apiary_id:
                continue
            if assistant is not None and str(row.get("协办人")) != str(assistant):
                continue
            return row
        return None

    def _is_within_window(self, assignment: dict[str, Any]) -> bool:
        today = date.today()
        start = self._parse_date(assignment.get("授权开始"))
        end = self._parse_date(assignment.get("授权结束"))
        if start is not None and today < start:
            return False
        if end is not None and today > end:
            return False
        return True

    # ------------------------------------------------------------------
    # 1. 客服按来源分派供应商协办
    # ------------------------------------------------------------------
    def dispatch(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        blend_id = values.get("关联调配批次")
        bucket_no = str(values.get("桶号") or "").strip()
        apiary_id = values.get("授权来源")
        assistant = str(values.get("协办人") or "").strip()
        start = values.get("授权开始")
        end = values.get("授权结束")

        if not bucket_no or not assistant:
            return None, "分派失败：桶号与协办人为必填项"
        try:
            blend_id = int(blend_id)
            apiary_id = int(apiary_id)
        except (ValueError, TypeError):
            return None, "分派失败：调配批次或授权来源 ID 无效"
        if not store.exists("blending_honey", blend_id):
            return None, f"分派失败：调配批次 {blend_id} 不存在或已撤回"
        if not store.exists("apiary_site", apiary_id):
            return None, f"分派失败：授权来源蜂场 {apiary_id} 不存在或已撤回"
        if self._parse_date(start) is None or self._parse_date(end) is None:
            return None, "分派失败：授权开始/结束日期应为 YYYY-MM-DD"
        if self._parse_date(end) < self._parse_date(start):
            return None, "分派失败：授权结束日期不能早于开始日期"

        complaint_id = values.get("关联客诉")
        if complaint_id not in (None, ""):
            try:
                complaint_id = int(complaint_id)
            except (ValueError, TypeError):
                return None, f"分派失败：关联客诉 ID 无效：{complaint_id}"
            if not store.exists("customer_fb", complaint_id):
                return None, f"分派失败：客诉记录 {complaint_id} 不存在或已撤回"
        else:
            complaint_id = None

        # 同一桶同一来源只能有一条生效分派；同一协办人对同一桶也不能重复授权
        if self._find_active_assignment(blend_id, bucket_no, apiary_id=apiary_id):
            return None, f"分派失败：桶 {bucket_no} 来源 {apiary_id} 已有生效授权，请勿重复分派"
        if self._find_active_assignment(blend_id, bucket_no, assistant=assistant):
            return None, f"分派失败：协办人 {assistant} 对桶 {bucket_no} 已有生效授权"

        entry = {
            "id": self._next_id("coop_assignment"),
            "登记编号": self._next_seq(ASSIGN_PREFIX),
            "关联调配批次": blend_id,
            "桶号": bucket_no,
            "授权来源": apiary_id,
            "来源名称": self._apiary_name(apiary_id),
            "协办人": assistant,
            "授权开始": str(start),
            "授权结束": str(end),
            "关联客诉": complaint_id,
            "状态": ASSIGN_ACTIVE,
            "前序分派": None,
            "改派原因": "",
            "负责人": str(values.get("负责人") or "客服-林主管"),
            "生效版本": "V1.0",
            "备注说明": str(values.get("备注说明") or ""),
            # 与通用模块保持一致的状态字段
            "status": ASSIGN_ACTIVE,
            "pending": True,
            "abnormal": False,
        }
        store.rows("coop_assignment").append(entry)
        return entry, ""

    # ------------------------------------------------------------------
    # 2. 来源更正：改派给新来源的协办人，历史分派留痕
    # ------------------------------------------------------------------
    def reassign(self, assignment_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        old = store.find("coop_assignment", assignment_id)
        if old is None:
            return None, f"改派失败：授权分派 {assignment_id} 不存在"
        if old.get("状态") != ASSIGN_ACTIVE:
            return None, f"改派失败：分派 {assignment_id} 当前状态为「{old.get('状态')}」，仅生效中的分派可改派"

        new_apiary = values.get("新授权来源")
        new_assistant = str(values.get("新协办人") or "").strip()
        start = values.get("授权开始")
        end = values.get("授权结束")
        reason = str(values.get("改派原因") or "").strip()
        if not new_assistant or not reason:
            return None, "改派失败：新协办人与改派原因（来源更正说明）为必填项"
        try:
            new_apiary = int(new_apiary)
        except (ValueError, TypeError):
            return None, f"改派失败：新授权来源 ID 无效：{new_apiary}"
        if not store.exists("apiary_site", new_apiary):
            return None, f"改派失败：新授权来源蜂场 {new_apiary} 不存在或已撤回"
        if self._parse_date(start) is None or self._parse_date(end) is None:
            return None, "改派失败：授权开始/结束日期应为 YYYY-MM-DD"
        if self._parse_date(end) < self._parse_date(start):
            return None, "改派失败：授权结束日期不能早于开始日期"

        blend_id = int(old["关联调配批次"])
        bucket_no = str(old["桶号"])
        if self._find_active_assignment(blend_id, bucket_no, apiary_id=new_apiary):
            return None, f"改派失败：桶 {bucket_no} 来源 {new_apiary} 已有生效授权"
        if self._find_active_assignment(blend_id, bucket_no, assistant=new_assistant):
            return None, f"改派失败：协办人 {new_assistant} 对桶 {bucket_no} 已有生效授权"

        # 旧分派改派留痕：已经签发的材料不回写、不删除
        old["状态"] = ASSIGN_REASSIGNED
        old["status"] = ASSIGN_REASSIGNED
        old["pending"] = False
        old["abnormal"] = True
        old["改派原因"] = reason

        entry = {
            "id": self._next_id("coop_assignment"),
            "登记编号": self._next_seq(ASSIGN_PREFIX),
            "关联调配批次": blend_id,
            "桶号": bucket_no,
            "授权来源": new_apiary,
            "来源名称": self._apiary_name(new_apiary),
            "协办人": new_assistant,
            "授权开始": str(start),
            "授权结束": str(end),
            "关联客诉": old.get("关联客诉"),
            "状态": ASSIGN_ACTIVE,
            "前序分派": old["id"],
            "改派原因": "",
            "负责人": str(values.get("负责人") or old.get("负责人") or "客服-林主管"),
            "生效版本": "V1.0",
            "备注说明": str(values.get("备注说明") or f"由分派 {old['登记编号']} 改派承接"),
            "status": ASSIGN_ACTIVE,
            "pending": True,
            "abnormal": False,
        }
        store.rows("coop_assignment").append(entry)
        return entry, ""

    # ------------------------------------------------------------------
    # 3. 协办人受控入口：交回关联采收凭据
    # ------------------------------------------------------------------
    def submit_evidence(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        blend_id = values.get("关联调配批次")
        bucket_no = str(values.get("桶号") or "").strip()
        assistant = str(values.get("协办人") or "").strip()
        attach_name = str(values.get("附件名称") or "").strip()
        if not bucket_no or not assistant or not attach_name:
            return None, "交回凭据失败：桶号、协办人、附件名称为必填项"
        try:
            blend_id = int(blend_id)
        except (ValueError, TypeError):
            return None, f"交回凭据失败：调配批次 ID 无效：{blend_id}"

        assignment = self._find_active_assignment(blend_id, bucket_no, assistant=assistant)
        if assignment is None:
            # 明确区分：改派后旧协办人再办理会落到这里
            return None, (
                f"交回凭据失败：协办人 {assistant} 当前没有桶 {bucket_no} 的生效授权，"
                "授权已更正或未分派，不能以该名义办理新的查证"
            )
        if not self._is_within_window(assignment):
            return None, (
                f"交回凭据失败：授权时段为 {assignment['授权开始']} 至 {assignment['授权结束']}，"
                "当前不在授权时段内"
            )

        # 签发瞬间固化实际来源与提交者；后续授权变更不回写本材料
        source_id = int(assignment["授权来源"])
        entry = {
            "id": self._next_id("coop_evidence"),
            "登记编号": self._next_seq(EVIDENCE_PREFIX),
            "关联调配批次": blend_id,
            "桶号": bucket_no,
            "凭据类型": str(values.get("凭据类型") or "采收凭据"),
            "附件名称": attach_name,
            "来源说明": str(values.get("来源说明") or ""),
            "关联授权": assignment["id"],
            "签发来源": source_id,
            "签发来源名称": assignment["来源名称"],
            "协办人": assistant,
            "签发时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "领取状态": EVIDENCE_ISSUED,
            "领取时间": "",
            "状态": EVIDENCE_ISSUED,
            "负责人": assistant,
            "生效版本": "V1.0",
            "备注说明": str(values.get("备注说明") or ""),
            "status": EVIDENCE_ISSUED,
            "pending": True,
            "abnormal": False,
        }
        store.rows("coop_evidence").append(entry)
        return entry, ""

    # ------------------------------------------------------------------
    # 4. 客服领取协办人交回的凭据
    # ------------------------------------------------------------------
    def collect_evidence(self, evidence_id: int) -> tuple[dict[str, Any] | None, str]:
        entry = store.find("coop_evidence", evidence_id)
        if entry is None:
            return None, f"领取失败：凭据 {evidence_id} 不存在"
        if entry.get("领取状态") == EVIDENCE_COLLECTED:
            return None, f"领取失败：凭据 {evidence_id} 已由客服领取，请勿重复领取"
        entry["领取状态"] = EVIDENCE_COLLECTED
        entry["状态"] = EVIDENCE_COLLECTED
        entry["status"] = EVIDENCE_COLLECTED
        entry["pending"] = False
        entry["领取时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        return entry, ""

    # ------------------------------------------------------------------
    # 5. 客服安排现场复核（同一桶只允许一条进行中的复核）
    # ------------------------------------------------------------------
    def schedule_review(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        blend_id = values.get("关联调配批次")
        bucket_no = str(values.get("桶号") or "").strip()
        if not bucket_no:
            return None, "安排复核失败：桶号为必填项"
        try:
            blend_id = int(blend_id)
        except (ValueError, TypeError):
            return None, f"安排复核失败：调配批次 ID 无效：{blend_id}"
        if not store.exists("blending_honey", blend_id):
            return None, f"安排复核失败：调配批次 {blend_id} 不存在或已撤回"

        for review in store.rows("coop_review"):
            if int(review.get("关联调配批次", 0)) == blend_id and str(review.get("桶号")) == bucket_no:
                if review.get("状态") in REVIEW_OPEN_STATES:
                    return None, f"安排复核失败：桶 {bucket_no} 已有进行中的现场复核（{review['登记编号']}）"
                if review.get("状态") == REVIEW_CLOSED:
                    return None, f"安排复核失败：桶 {bucket_no} 已形成有效结论（{review['登记编号']}），同一桶只保留一份结论"

        # 当前处理必须有实际依据：桶上须存在生效授权（当前实际来源）
        current = self._find_active_assignment(blend_id, bucket_no)
        if current is None:
            return None, f"安排复核失败：桶 {bucket_no} 暂无生效授权来源，请先按实际蜂场归属完成分派"

        entry = {
            "id": self._next_id("coop_review"),
            "登记编号": self._next_seq(REVIEW_PREFIX),
            "关联调配批次": blend_id,
            "桶号": bucket_no,
            "复核类型": "现场复核",
            "安排时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "复核依据桶号": bucket_no,
            "关联客诉": current.get("关联客诉"),
            "当前实际来源": int(current["授权来源"]),
            "当前实际来源名称": current["来源名称"],
            "结论": "",
            "引用凭据": [],
            "结案时间": "",
            "状态": "待复核",
            "负责人": str(values.get("负责人") or "客服-林主管"),
            "生效版本": "V1.0",
            "备注说明": str(values.get("备注说明") or ""),
            "status": "待复核",
            "pending": True,
            "abnormal": False,
        }
        store.rows("coop_review").append(entry)
        return entry, ""

    # ------------------------------------------------------------------
    # 6. 客服出具复核结论：同一桶一份有效结论，且必须有实际依据
    # ------------------------------------------------------------------
    def conclude_review(self, review_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        review = store.find("coop_review", review_id)
        if review is None:
            return None, f"结案失败：复核单 {review_id} 不存在"
        if review.get("状态") == REVIEW_CLOSED:
            return None, f"结案失败：复核单 {review_id} 已结案，同一桶只形成一份有效结论"

        conclusion = str(values.get("结论") or "").strip()
        cited = values.get("引用凭据") or []
        if not conclusion:
            return None, "结案失败：复核结论为必填项"
        try:
            cited_ids = [int(item) for item in cited]
        except (ValueError, TypeError):
            return None, "结案失败：引用凭据 ID 列表无效"
        if not cited_ids:
            return None, "结案失败：当前处理必须有实际依据，请至少引用一份该桶的采收凭据"

        blend_id = int(review["关联调配批次"])
        bucket_no = str(review["桶号"])
        actual_source = int(review["当前实际来源"])

        actual_source_evidence = 0
        resolved: list[dict[str, Any]] = []
        for evidence_id in cited_ids:
            evidence = store.find("coop_evidence", evidence_id)
            if evidence is None:
                return None, f"结案失败：引用凭据 {evidence_id} 不存在"
            # 签发在先的材料可核对是否确属该桶：桶号不一致不得引用
            if int(evidence.get("关联调配批次", 0)) != blend_id or str(evidence.get("桶号")) != bucket_no:
                return None, (
                    f"结案失败：凭据 {evidence['登记编号']} 不属于调配批次 {blend_id} 的桶 {bucket_no}，"
                    "不能作为该桶复核依据"
                )
            if int(evidence.get("签发来源", 0)) == actual_source:
                actual_source_evidence += 1
            resolved.append({
                "凭据编号": evidence["登记编号"],
                "桶号": evidence["桶号"],
                "签发来源": evidence["签发来源"],
                "签发来源名称": evidence["签发来源名称"],
                "协办人": evidence["协办人"],
                "附件名称": evidence["附件名称"],
            })

        if actual_source_evidence < 1:
            return None, (
                f"结案失败：引用凭据均不来自当前实际来源（{review['当前实际来源名称']}），"
                "请先由实际来源协办人补证后再结案"
            )

        review["结论"] = conclusion
        review["引用凭据"] = resolved
        review["状态"] = REVIEW_CLOSED
        review["status"] = REVIEW_CLOSED
        review["pending"] = False
        review["结案时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        if values.get("备注说明"):
            review["备注说明"] = str(values["备注说明"])
        return review, ""

    # ------------------------------------------------------------------
    # 7. 协办人受控入口视图：只看当前授权来源 + 自己的提交
    # ------------------------------------------------------------------
    ASSIGNMENT_PORTAL_FIELDS = (
        "登记编号", "关联调配批次", "桶号", "授权来源", "来源名称",
        "协办人", "授权开始", "授权结束", "状态",
    )
    EVIDENCE_PORTAL_FIELDS = (
        "登记编号", "关联调配批次", "桶号", "凭据类型", "附件名称",
        "关联授权", "签发来源", "签发来源名称", "协办人", "签发时间",
        "领取状态",
    )

    def portal(self, assistant: str) -> dict[str, Any]:
        assistant = str(assistant or "").strip()
        today = date.today()

        # 仅当前授权来源：生效中且授权时段覆盖今天的分派
        active_assignments: list[dict[str, Any]] = []
        authorized_buckets: set[tuple[int, str]] = set()
        for row in store.rows("coop_assignment"):
            if row.get("状态") != ASSIGN_ACTIVE or str(row.get("协办人")) != assistant:
                continue
            if not self._is_within_window(row):
                continue
            active_assignments.append({field: row.get(field) for field in self.ASSIGNMENT_PORTAL_FIELDS})
            authorized_buckets.add((int(row["关联调配批次"]), str(row["桶号"])))

        # 能核对自己的提交：历史提交保留实际来源与提交者，但不暴露案件/买家信息
        own_evidence = [
            {field: row.get(field) for field in self.EVIDENCE_PORTAL_FIELDS}
            for row in store.rows("coop_evidence")
            if str(row.get("协办人")) == assistant
        ]

        # 桶级提示：仅告知该协办人当前被授权桶的实际来源名称，不含其他来源与客诉内容
        buckets = [
            {
                "关联调配批次": blend_id,
                "桶号": bucket_no,
                "当前授权来源": next(
                    item["来源名称"] for item in active_assignments
                    if int(item["关联调配批次"]) == blend_id and item["桶号"] == bucket_no
                ),
            }
            for blend_id, bucket_no in sorted(authorized_buckets)
        ]
        return {
            "协办人": assistant,
            "视图日期": today.strftime("%Y-%m-%d"),
            "当前授权分派": active_assignments,
            "授权桶号": buckets,
            "我的凭据提交": own_evidence,
        }

    # ------------------------------------------------------------------
    # 8. 客服案件卷宗：完整对照，含历史签发人与改派留痕
    # ------------------------------------------------------------------
    def case_file(self, blend_id: int, bucket_no: str) -> dict[str, Any]:
        try:
            blend_id = int(blend_id)
        except (ValueError, TypeError):
            return {"ok": False, "message": f"调配批次 ID 无效：{blend_id}"}
        bucket_no = str(bucket_no)

        assignments = [
            dict(row) for row in store.rows("coop_assignment")
            if int(row.get("关联调配批次", 0)) == blend_id and str(row.get("桶号")) == bucket_no
        ]
        evidence = [
            dict(row) for row in store.rows("coop_evidence")
            if int(row.get("关联调配批次", 0)) == blend_id and str(row.get("桶号")) == bucket_no
        ]
        reviews = [
            dict(row) for row in store.rows("coop_review")
            if int(row.get("关联调配批次", 0)) == blend_id and str(row.get("桶号")) == bucket_no
        ]
        valid_conclusions = [row for row in reviews if row.get("状态") == REVIEW_CLOSED]
        return {
            "ok": True,
            "关联调配批次": blend_id,
            "桶号": bucket_no,
            "授权分派": assignments,
            "采收凭据": evidence,
            "现场复核": reviews,
            "有效结论数": len(valid_conclusions),
            "有效结论": valid_conclusions[0] if valid_conclusions else None,
        }


coop_service = CoopAssistService()
