"""供应商协办端到端业务测试。

完整复现题述场景：
同一调配批（含两个来源蜂场）的 A 桶，客服先给甲协办员授权（仅 A 桶），
甲在授权时段内签发称重附件但客服尚未领取；随后蜂场更正 A 桶实际来源为乙，
客服改派给刚获授权的乙；同一天先安排 A 桶现场复核（凭可核对桶号与来件凭据），
再由乙补称重。校验：历史签发人与实际来源保留、甲无法再新增材料、
复核结论必须有实际来源依据、同一桶只有一份有效结论、协办入口信息隔离。
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services.coop_assist import (
    ASSIGN_ACTIVE,
    ASSIGN_REASSIGNED,
    EVIDENCE_COLLECTED,
    EVIDENCE_ISSUED,
    REVIEW_CLOSED,
    coop_service,
)
from app.store import store

BLEND_ID = 2          # 种子数据中的调配批次（长白山椴树蜜）
SOURCE_A = 1          # 甲最初被授权的来源：1号蜂场
SOURCE_B = 2          # 更正后 A 桶的实际来源：2号蜂场
JIA = "甲协办员"
YI = "乙协办员"
BUCKET = "A-2026-001"  # A 桶
OTHER_BUCKET = "A-2026-002"  # 同一调配批的另一只桶（第二个来源）


@pytest.fixture(autouse=True)
def clean_coop_tables():
    """每个用例前后清空协办三张表，避免内存仓库跨用例污染。"""
    for table in ("coop_assignment", "coop_evidence", "coop_review"):
        store.rows(table).clear()
    yield
    for table in ("coop_assignment", "coop_evidence", "coop_review"):
        store.rows(table).clear()


def _window(offset_start=0, offset_end=7):
    today = date.today()
    return (
        (today + timedelta(days=offset_start)).strftime("%Y-%m-%d"),
        (today + timedelta(days=offset_end)).strftime("%Y-%m-%d"),
    )


def _dispatch(assistant=JIA, source=SOURCE_A, bucket=BUCKET, **overrides):
    start, end = _window(**{k: v for k, v in overrides.pop("window", {}).items()})
    values = {
        "关联调配批次": BLEND_ID,
        "桶号": bucket,
        "授权来源": source,
        "协办人": assistant,
        "授权开始": start,
        "授权结束": end,
        "关联客诉": 2,
        "备注说明": "批次客诉协办查证",
    }
    values.update(overrides)
    entry, message = coop_service.dispatch(values)
    assert entry is not None, message
    return entry


class TestDispatchAndAuthorization:
    """客服按来源分派与授权范围控制。"""

    def test_dispatch_creates_scoped_authorization(self):
        assignment = _dispatch()
        assert assignment["状态"] == ASSIGN_ACTIVE
        assert assignment["桶号"] == BUCKET
        assert assignment["授权来源"] == SOURCE_A
        assert assignment["协办人"] == JIA
        assert assignment["前序分派"] is None

    def test_dispatch_rejects_unknown_blend_or_apiary(self):
        start, end = _window()
        entry, message = coop_service.dispatch({
            "关联调配批次": 99999, "桶号": BUCKET, "授权来源": SOURCE_A,
            "协办人": JIA, "授权开始": start, "授权结束": end,
        })
        assert entry is None and "调配批次" in message

        entry, message = coop_service.dispatch({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "授权来源": 99999,
            "协办人": JIA, "授权开始": start, "授权结束": end,
        })
        assert entry is None and "蜂场" in message

    def test_same_bucket_same_source_cannot_duplicate_dispatch(self):
        _dispatch()
        start, end = _window()
        entry, message = coop_service.dispatch({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "授权来源": SOURCE_A,
            "协办人": "丙协办员", "授权开始": start, "授权结束": end,
        })
        assert entry is None and "已有生效授权" in message

    def test_two_sources_of_same_blend_each_get_own_assignment(self):
        """同一调配批有两个来源：不同来源可分别分派，但协办人对同一桶只能持有一份。"""
        first = _dispatch(assistant=JIA, source=SOURCE_A, bucket=BUCKET)
        # 同一协办人不能对同一桶重复授权（即便换来源）
        start, end = _window()
        entry, message = coop_service.dispatch({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "授权来源": SOURCE_B,
            "协办人": JIA, "授权开始": start, "授权结束": end,
        })
        assert entry is None and "已有生效授权" in message
        # 另一桶（第二来源）可分派给另一位协办人
        second = _dispatch(assistant=YI, source=SOURCE_B, bucket=OTHER_BUCKET)
        assert second["id"] != first["id"]
        assert second["授权来源"] == SOURCE_B

    def test_expired_authorization_blocks_submission(self):
        _dispatch(window={"offset_start": -10, "offset_end": -1})
        entry, message = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "附件名称": "过期窗口的称重单.pdf",
        })
        assert entry is None and "授权时段" in message


class TestEvidenceLifecycleAndReassign:
    """凭据签发/领取与来源更正改派的留痕规则。"""

    def test_jia_issues_weighing_attachment_before_collection(self):
        _dispatch()
        evidence, message = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        assert evidence is not None, message
        # 签发瞬间固化实际来源与提交者
        assert evidence["签发来源"] == SOURCE_A
        assert evidence["协办人"] == JIA
        assert evidence["领取状态"] == EVIDENCE_ISSUED
        assert evidence["领取时间"] == ""

    def test_reassign_keeps_history_and_blocks_jia_new_submission(self):
        assignment = _dispatch()
        evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        start, end = _window()

        # 蜂场更正 A 桶实际来自乙 → 客服改派
        new_assignment, message = coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end,
            "改派原因": "蜂场核实后更正：A桶实际来自2号蜂场（乙）",
        })
        assert new_assignment is not None, message
        assert new_assignment["授权来源"] == SOURCE_B
        assert new_assignment["协办人"] == YI
        assert new_assignment["前序分派"] == assignment["id"]

        # 旧分派留痕，已不是生效授权
        old = store.find("coop_assignment", assignment["id"])
        assert old["状态"] == ASSIGN_REASSIGNED
        assert old["改派原因"]

        # 授权变更前已办成的材料保留实际来源与提交者，不回写
        kept = store.find("coop_evidence", evidence["id"])
        assert kept["签发来源"] == SOURCE_A
        assert kept["协办人"] == JIA
        assert kept["领取状态"] == EVIDENCE_ISSUED  # 客服还没收取

        # 更正后不能再以甲名义办理新的查证
        again, blocked_msg = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "附件名称": "甲试图补交的材料.pdf",
        })
        assert again is None
        assert "生效授权" in blocked_msg

        # 乙在新授权时段内可以为实际来源补证
        yi_evidence, yi_msg = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "凭据类型": "称重附件", "附件名称": "A桶-实际来源称重单-乙.pdf",
        })
        assert yi_evidence is not None, yi_msg
        assert yi_evidence["签发来源"] == SOURCE_B
        assert yi_evidence["协办人"] == YI

    def test_reassign_rejects_inactive_assignment(self):
        assignment = _dispatch()
        start, end = _window()
        coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end, "改派原因": "来源更正",
        })
        # 再次改派已改派的旧单应被拒绝
        again, message = coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_A, "新协办人": "丙协办员",
            "授权开始": start, "授权结束": end, "改派原因": "再次更正",
        })
        assert again is None and "仅生效中的分派可改派" in message

    def test_collect_evidence_once(self):
        _dispatch()
        evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "附件名称": "A桶-进场称重单-甲.pdf",
        })
        collected, _ = coop_service.collect_evidence(evidence["id"])
        assert collected["领取状态"] == EVIDENCE_COLLECTED
        assert collected["领取时间"]
        again, message = coop_service.collect_evidence(evidence["id"])
        assert again is None and "已由客服领取" in message

    def test_unauthorized_assistant_cannot_submit(self):
        _dispatch(assistant=JIA)
        entry, message = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": "陌生协办人",
            "附件名称": "无授权来件.pdf",
        })
        assert entry is None and "生效授权" in message


class TestFieldReviewAndConclusion:
    """现场复核安排、实际依据约束与同一桶唯一有效结论。"""

    def _setup_reassign(self):
        assignment = _dispatch()
        jia_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        start, end = _window()
        coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end,
            "改派原因": "蜂场核实后更正：A桶实际来自2号蜂场（乙）",
        })
        return assignment, jia_evidence

    def test_review_can_be_scheduled_with_active_source_before_yi_evidence(self):
        """同一天先尝试安排 A 桶现场复核：凭可核对桶号和来件凭据即可受理。"""
        self._setup_reassign()
        review, message = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
            "备注说明": "客服安排现场复核，待实际来源补证",
        })
        assert review is not None, message
        assert review["状态"] == "待复核"
        # 复核单记录的是当前实际来源（乙），而非甲的旧来源
        assert review["当前实际来源"] == SOURCE_B

    def test_only_one_open_review_per_bucket(self):
        self._setup_reassign()
        coop_service.schedule_review({"关联调配批次": BLEND_ID, "桶号": BUCKET})
        again, message = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        assert again is None and "已有进行中的现场复核" in message

    def test_review_requires_existing_authorization(self):
        entry, message = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": "从未分派的桶X",
        })
        assert entry is None and "生效授权来源" in message

    def test_conclusion_requires_actual_source_evidence(self):
        """当前处理必须有实际依据：只引用甲（旧来源）材料不能结案。"""
        _, jia_evidence = self._setup_reassign()
        review, _ = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        # 仅引用甲的在先材料：可核对确属该桶，但不来自当前实际来源 → 拒绝结案
        blocked, message = coop_service.conclude_review(review["id"], {
            "结论": "仅依据甲的称重单结案",
            "引用凭据": [jia_evidence["id"]],
        })
        assert blocked is None and "实际来源" in message

        # 乙补称重后，合并在先材料与实际来源补证方可结案
        yi_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "凭据类型": "称重附件", "附件名称": "A桶-实际来源称重单-乙.pdf",
        })
        closed, ok_msg = coop_service.conclude_review(review["id"], {
            "结论": "现场复核确认 A 桶实际来源为2号蜂场，两份称重附件桶号一致，结论有效",
            "引用凭据": [jia_evidence["id"], yi_evidence["id"]],
        })
        assert closed is not None, ok_msg
        assert closed["状态"] == REVIEW_CLOSED
        assert len(closed["引用凭据"]) == 2

    def test_conclusion_rejects_evidence_from_other_bucket(self):
        """签发在先的材料可核对是否确属该桶：别的桶的附件不能作为本桶依据。"""
        self._setup_reassign()
        # 乙在另一桶上的材料（桶号不一致）
        other, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": OTHER_BUCKET, "协办人": YI,
            "附件名称": "另一桶的称重单.pdf",
        }) if coop_service._find_active_assignment(BLEND_ID, OTHER_BUCKET, assistant=YI) else (None, "")
        if other is None:
            _dispatch(assistant=YI, source=SOURCE_B, bucket=OTHER_BUCKET)
            other, _ = coop_service.submit_evidence({
                "关联调配批次": BLEND_ID, "桶号": OTHER_BUCKET, "协办人": YI,
                "附件名称": "另一桶的称重单.pdf",
            })
        review, _ = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        blocked, message = coop_service.conclude_review(review["id"], {
            "结论": "试图引用别的桶的附件",
            "引用凭据": [other["id"]],
        })
        assert blocked is None and "不属于" in message

    def test_one_valid_conclusion_per_bucket(self):
        _, jia_evidence = self._setup_reassign()
        review, _ = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        yi_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "附件名称": "A桶-实际来源称重单-乙.pdf",
        })
        coop_service.conclude_review(review["id"], {
            "结论": "首份有效结论",
            "引用凭据": [jia_evidence["id"], yi_evidence["id"]],
        })
        # 同一复核单不能重复结案
        again, message = coop_service.conclude_review(review["id"], {
            "结论": "重复结论",
            "引用凭据": [yi_evidence["id"]],
        })
        assert again is None and "只形成一份有效结论" in message

        # 已结案的桶不能再安排新的复核
        new_review, review_msg = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        assert new_review is None and "只保留一份结论" in review_msg


class TestPortalIsolation:
    """协办人受控入口：只能查看当前授权来源、核对自己的提交。"""

    def test_portal_only_shows_current_source_and_own_submissions(self):
        assignment = _dispatch(assistant=JIA, source=SOURCE_A)
        jia_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        start, end = _window()
        coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end,
            "改派原因": "来源更正为2号蜂场",
        })
        yi_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "附件名称": "A桶-实际来源称重单-乙.pdf",
        })

        jia_view = coop_service.portal(JIA)
        # 甲已无当前授权（改派后生效授权为空），但仍能核对自己的历史提交
        assert jia_view["当前授权分派"] == []
        assert [item["登记编号"] for item in jia_view["我的凭据提交"]] == [jia_evidence["登记编号"]]
        assert all(item["协办人"] == JIA for item in jia_view["我的凭据提交"])

        yi_view = coop_service.portal(YI)
        assert len(yi_view["当前授权分派"]) == 1
        assert yi_view["当前授权分派"][0]["授权来源"] == SOURCE_B
        # 乙只能看到自己的提交，看不到甲的称重附件
        yi_codes = [item["登记编号"] for item in yi_view["我的凭据提交"]]
        assert yi_evidence["登记编号"] in yi_codes
        assert jia_evidence["登记编号"] not in yi_codes

    def test_portal_never_exposes_complaint_or_buyer_fields(self):
        """其他来源、买家联系方式和无关投诉均不对外共享。"""
        _dispatch(assistant=JIA)
        view = coop_service.portal(JIA)
        serialized = repr(view)
        for forbidden in ("收货客户", "客诉内容", "答复结果", "关联客诉", "买家", "联系"):
            assert forbidden not in serialized
        # 白名单字段中不含案件隐私键
        for item in view["当前授权分派"]:
            assert "关联客诉" not in item
            assert "改派原因" not in item

    def test_unknown_assistant_sees_empty_portal(self):
        _dispatch(assistant=JIA)
        view = coop_service.portal("未授权人员")
        assert view["当前授权分派"] == []
        assert view["我的凭据提交"] == []
        assert view["授权桶号"] == []


class TestCaseFileAndScenarioAnswers:
    """客服案件卷宗与题述三个核查问题的最终答案。"""

    def test_case_file_preserves_full_history_for_customer_service(self):
        assignment = _dispatch()
        jia_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        start, end = _window()
        new_assignment, _ = coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end,
            "改派原因": "蜂场核实后更正：A桶实际来自2号蜂场（乙）",
        })
        yi_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "凭据类型": "称重附件", "附件名称": "A桶-实际来源称重单-乙.pdf",
        })
        review, _ = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        coop_service.conclude_review(review["id"], {
            "结论": "现场复核确认 A 桶实际来源为2号蜂场",
            "引用凭据": [jia_evidence["id"], yi_evidence["id"]],
        })

        case = coop_service.case_file(BLEND_ID, BUCKET)
        assert case["ok"] is True
        # 客服可对照改派前后两条授权
        assert {row["状态"] for row in case["授权分派"]} == {ASSIGN_REASSIGNED, ASSIGN_ACTIVE}
        # 两份凭据均保留各自的实际来源与提交者
        issuers = {(row["协办人"], row["签发来源"]) for row in case["采收凭据"]}
        assert (JIA, SOURCE_A) in issuers and (YI, SOURCE_B) in issuers
        # 同一桶只形成一份有效结论
        assert case["有效结论数"] == 1
        assert case["有效结论"]["id"] == review["id"]

    def test_scenario_final_answers(self):
        """题述三问：
        1. 查哪个附件可支持本轮复核；2. 历史签发人是否保留；3. 甲是否还能新增材料。
        """
        assignment = _dispatch()
        jia_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "凭据类型": "称重附件", "附件名称": "A桶-进场称重单-甲.pdf",
        })
        start, end = _window()
        coop_service.reassign(assignment["id"], {
            "新授权来源": SOURCE_B, "新协办人": YI,
            "授权开始": start, "授权结束": end,
            "改派原因": "蜂场核实后更正：A桶实际来自2号蜂场（乙）",
        })

        # 问1：本轮现场复核可由甲签发在先、桶号可核对的称重附件支持受理，
        # 但结案还须乙按实际来源补证。
        review, _ = coop_service.schedule_review({
            "关联调配批次": BLEND_ID, "桶号": BUCKET,
        })
        assert review is not None
        jia_kept = store.find("coop_evidence", jia_evidence["id"])
        assert jia_kept["桶号"] == BUCKET and jia_kept["领取状态"] == EVIDENCE_ISSUED

        # 问2：历史签发人保留——甲与来源1固化在原附件上
        assert jia_kept["协办人"] == JIA and jia_kept["签发来源"] == SOURCE_A

        # 问3：甲不能再新增材料
        blocked, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": JIA,
            "附件名称": "甲再办一次.pdf",
        })
        assert blocked is None

        # 乙补证后形成本桶唯一有效结论
        yi_evidence, _ = coop_service.submit_evidence({
            "关联调配批次": BLEND_ID, "桶号": BUCKET, "协办人": YI,
            "凭据类型": "称重附件", "附件名称": "A桶-实际来源称重单-乙.pdf",
        })
        closed, _ = coop_service.conclude_review(review["id"], {
            "结论": "确认 A 桶实际来源为2号蜂场，甲乙附件桶号一致，互为印证",
            "引用凭据": [jia_evidence["id"], yi_evidence["id"]],
        })
        assert closed is not None and closed["状态"] == REVIEW_CLOSED
