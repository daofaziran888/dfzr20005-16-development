<template>
  <section class="page coop-page">
    <header class="page-head">
      <div>
        <h2>供应商协办</h2>
        <p class="page-desc">
          客服按真实蜂场归属分派授权查证；协办人在受控入口、授权时段内交回采收凭据。
          同一桶号只形成一份有效复核结论，历史签发材料保留实际来源与提交者。
        </p>
      </div>
    </header>

    <div class="role-switch">
      <button
        v-for="role in roles"
        :key="role.key"
        class="btn"
        :class="{ primary: activeRole === role.key }"
        type="button"
        @click="activeRole = role.key"
      >
        {{ role.label }}
      </button>
    </div>

    <!-- ===================== 客服工作区 ===================== -->
    <div v-if="activeRole === 'service'" class="coop-zone">
      <article class="coop-card">
        <h3>① 按来源分派协办授权</h3>
        <form class="coop-form" @submit.prevent="onDispatch">
          <label><span>调配批次ID</span><input v-model="dispatchForm.关联调配批次" required /></label>
          <label><span>桶号</span><input v-model="dispatchForm.桶号" placeholder="如 A-2026-001" required /></label>
          <label><span>授权来源（蜂场ID）</span><input v-model="dispatchForm.授权来源" required /></label>
          <label><span>协办人</span><input v-model="dispatchForm.协办人" required /></label>
          <label><span>授权开始</span><input v-model="dispatchForm.授权开始" type="date" required /></label>
          <label><span>授权结束</span><input type="date" v-model="dispatchForm.授权结束" required /></label>
          <label><span>关联客诉ID（可选）</span><input v-model="dispatchForm.关联客诉" /></label>
          <button class="btn primary" type="submit">分派授权</button>
        </form>
      </article>

      <article class="coop-card">
        <h3>② 授权分派与来源更正改派</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>登记编号</th><th>调配批</th><th>桶号</th><th>授权来源</th><th>协办人</th>
              <th>授权时段</th><th>状态</th><th>改派原因</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in assignments" :key="row.id" :data-status="row.状态">
              <td>{{ row.登记编号 }}</td>
              <td>{{ row.关联调配批次 }}</td>
              <td>{{ row.桶号 }}</td>
              <td>{{ row.来源名称 }}</td>
              <td>{{ row.协办人 }}</td>
              <td>{{ row.授权开始 }} 至 {{ row.授权结束 }}</td>
              <td>{{ row.状态 }}</td>
              <td>{{ row.改派原因 || '—' }}</td>
              <td>
                <button
                  v-if="row.状态 === '生效中'"
                  class="link"
                  type="button"
                  @click="openReassign(row)"
                >
                  来源更正改派
                </button>
                <span v-else>已留痕</span>
              </td>
            </tr>
            <tr v-if="!assignments.length">
              <td colspan="9" class="empty-state">暂未分派协办授权</td>
            </tr>
          </tbody>
        </table>
      </article>

      <article class="coop-card">
        <h3>③ 采收凭据领取与现场复核</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>登记编号</th><th>桶号</th><th>附件名称</th><th>签发来源（固化）</th>
              <th>提交者（固化）</th><th>签发时间</th><th>领取状态</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in evidences" :key="row.id">
              <td>{{ row.登记编号 }}</td>
              <td>{{ row.桶号 }}</td>
              <td>{{ row.附件名称 }}</td>
              <td>{{ row.签发来源名称 }}</td>
              <td>{{ row.协办人 }}</td>
              <td>{{ row.签发时间 }}</td>
              <td>{{ row.领取状态 }}</td>
              <td>
                <button
                  v-if="row.领取状态 === '已签发'"
                  class="link"
                  type="button"
                  @click="onCollect(row.id)"
                >
                  领取入卷
                </button>
                <span v-else>已入卷</span>
              </td>
            </tr>
            <tr v-if="!evidences.length">
              <td colspan="8" class="empty-state">暂无协办人交回的凭据</td>
            </tr>
          </tbody>
        </table>

        <form class="coop-form inline" @submit.prevent="onScheduleReview">
          <label><span>复核调配批ID</span><input v-model="reviewForm.关联调配批次" required /></label>
          <label><span>复核桶号</span><input v-model="reviewForm.桶号" required /></label>
          <button class="btn primary" type="submit">安排现场复核</button>
        </form>

        <table class="data-table">
          <thead>
            <tr>
              <th>复核单</th><th>桶号</th><th>当前实际来源</th><th>状态</th>
              <th>结论</th><th>引用依据</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in reviews" :key="row.id">
              <td>{{ row.登记编号 }}</td>
              <td>{{ row.桶号 }}</td>
              <td>{{ row.当前实际来源名称 }}</td>
              <td>{{ row.状态 }}</td>
              <td>{{ row.结论 || '—' }}</td>
              <td>
                <ul v-if="row.引用凭据 && row.引用凭据.length" class="cite-list">
                  <li v-for="cite in row.引用凭据" :key="cite.凭据编号">
                    {{ cite.凭据编号 }}｜{{ cite.签发来源名称 }}｜{{ cite.协办人 }}
                  </li>
                </ul>
                <span v-else>—</span>
              </td>
              <td>
                <button
                  v-if="row.状态 !== '已结案'"
                  class="link"
                  type="button"
                  @click="openConclude(row)"
                >
                  出具结论
                </button>
                <span v-else>唯一结论</span>
              </td>
            </tr>
          </tbody>
        </table>
      </article>

      <article class="coop-card">
        <h3>④ 案件卷宗对照（按可核对的桶号与来件凭据）</h3>
        <form class="coop-form inline" @submit.prevent="onLoadCase">
          <label><span>调配批ID</span><input v-model.number="caseQuery.blend" required /></label>
          <label><span>桶号</span><input v-model="caseQuery.bucket" required /></label>
          <button class="btn" type="submit">调取卷宗</button>
        </form>
        <div v-if="caseFile" class="case-summary">
          <p>
            桶 {{ caseFile.桶号 }}：授权分派 {{ caseFile.授权分派.length }} 条、
            采收凭据 {{ caseFile.采收凭据.length }} 份、有效结论
            <strong>{{ caseFile.有效结论数 }}</strong> 份
          </p>
          <p class="hint">历史签发材料保留实际来源与提交者，改派留痕可逐条对照。</p>
        </div>
      </article>
    </div>

    <!-- ===================== 协办人受控入口 ===================== -->
    <div v-else class="coop-zone">
      <article class="coop-card">
        <h3>协办人受控入口</h3>
        <form class="coop-form inline" @submit.prevent="onLoadPortal">
          <label><span>协办人身份</span><input v-model="portalName" required /></label>
          <button class="btn primary" type="submit">进入我的查证范围</button>
        </form>
        <p class="hint">仅展示当前授权来源与本人提交；其他来源、买家联系方式与无关投诉不对外共享。</p>

        <template v-if="portal">
          <h4>当前授权分派（{{ portal.当前授权分派.length }}）</h4>
          <table class="data-table">
            <thead>
              <tr><th>授权编号</th><th>调配批</th><th>桶号</th><th>授权来源</th><th>授权时段</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in portal.当前授权分派" :key="row.登记编号">
                <td>{{ row.登记编号 }}</td>
                <td>{{ row.关联调配批次 }}</td>
                <td>{{ row.桶号 }}</td>
                <td>{{ row.来源名称 }}</td>
                <td>{{ row.授权开始 }} 至 {{ row.授权结束 }}</td>
                <td>{{ row.状态 }}</td>
              </tr>
              <tr v-if="!portal.当前授权分派.length">
                <td colspan="6" class="empty-state">当前没有生效中的授权来源</td>
              </tr>
            </tbody>
          </table>

          <h4>交回采收凭据（仅限授权桶号与授权时段）</h4>
          <form class="coop-form" @submit.prevent="onSubmitEvidence">
            <label><span>调配批次ID</span><input v-model="evidenceForm.关联调配批次" required /></label>
            <label><span>桶号</span><input v-model="evidenceForm.桶号" required /></label>
            <label><span>附件名称</span><input v-model="evidenceForm.附件名称" placeholder="如 A桶-称重单.pdf" required /></label>
            <label><span>凭据类型</span><input v-model="evidenceForm.凭据类型" placeholder="称重附件" /></label>
            <button class="btn primary" type="submit">签发凭据</button>
          </form>

          <h4>我的凭据提交（{{ portal.我的凭据提交.length }}）</h4>
          <table class="data-table">
            <thead>
              <tr><th>凭据编号</th><th>桶号</th><th>附件名称</th><th>签发来源</th><th>签发时间</th><th>客服领取</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in portal.我的凭据提交" :key="row.登记编号">
                <td>{{ row.登记编号 }}</td>
                <td>{{ row.桶号 }}</td>
                <td>{{ row.附件名称 }}</td>
                <td>{{ row.签发来源名称 }}</td>
                <td>{{ row.签发时间 }}</td>
                <td>{{ row.领取状态 }}</td>
              </tr>
              <tr v-if="!portal.我的凭据提交.length">
                <td colspan="6" class="empty-state">暂无本人提交记录</td>
              </tr>
            </tbody>
          </table>
        </template>
      </article>
    </div>

    <!-- 改派弹窗 -->
    <div v-if="reassignTarget" class="modal-backdrop" data-testid="reassign-modal">
      <form class="modal" @submit.prevent="onReassign">
        <h3>来源更正改派 — 桶 {{ reassignTarget.桶号 }}</h3>
        <p class="hint">原授权 {{ reassignTarget.登记编号 }}（{{ reassignTarget.来源名称 }} / {{ reassignTarget.协办人 }}）将标记为已改派并留痕。</p>
        <label class="create-field"><span>新授权来源（蜂场ID）</span><input v-model="reassignForm.新授权来源" required /></label>
        <label class="create-field"><span>新协办人</span><input v-model="reassignForm.新协办人" required /></label>
        <label class="create-field"><span>授权开始</span><input v-model="reassignForm.授权开始" type="date" required /></label>
        <label class="create-field"><span>授权结束</span><input v-model="reassignForm.授权结束" type="date" required /></label>
        <label class="create-field"><span>改派原因</span><input v-model="reassignForm.改派原因" placeholder="蜂场核实后更正实际来源" required /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="reassignTarget = null">取消</button>
          <button class="btn primary" type="submit">确认改派</button>
        </div>
      </form>
    </div>

    <!-- 出具结论弹窗 -->
    <div v-if="concludeTarget" class="modal-backdrop" data-testid="conclude-modal">
      <form class="modal" @submit.prevent="onConclude">
        <h3>出具复核结论 — 桶 {{ concludeTarget.桶号 }}</h3>
        <p class="hint">引用凭据须确属该桶，且至少一份来自当前实际来源（{{ concludeTarget.当前实际来源名称 }}）；同一桶只形成一份有效结论。</p>
        <label class="create-field">
          <span>引用凭据ID（逗号分隔）</span>
          <input v-model="concludeForm.citeText" placeholder="如 1,2" required />
        </label>
        <label class="create-field"><span>复核结论</span><input v-model="concludeForm.结论" required /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="concludeTarget = null">取消</button>
          <button class="btn primary" type="submit">结案</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  collectEvidence,
  concludeReview,
  dispatchAssignment,
  loadCaseFile,
  loadPortal,
  reassignAssignment,
  scheduleReview,
  submitEvidence,
} from '@/api/coop-service'
import { listEntries } from '@/api/backend-service'

type Row = {
  id: number
  status: string
  pending?: boolean
  abnormal?: boolean
  [field: string]: string | number | boolean | unknown[] | undefined
}

type Cite = {
  凭据编号: string
  桶号: string
  签发来源: number
  签发来源名称: string
  协办人: string
  附件名称: string
}

type ReviewRow = Row & { 引用凭据?: Cite[]; 结论?: string }

type CaseFile = {
  ok: boolean
  关联调配批次: number
  桶号: string
  授权分派: Row[]
  采收凭据: Row[]
  现场复核: ReviewRow[]
  有效结论数: number
  有效结论: ReviewRow | null
}

type PortalAssignment = {
  登记编号: string
  关联调配批次: number
  桶号: string
  授权来源: number
  来源名称: string
  协办人: string
  授权开始: string
  授权结束: string
  状态: string
}

type PortalEvidence = {
  登记编号: string
  关联调配批次: number
  桶号: string
  凭据类型: string
  附件名称: string
  关联授权: number
  签发来源: number
  签发来源名称: string
  协办人: string
  签发时间: string
  领取状态: string
}

type PortalView = {
  协办人: string
  视图日期: string
  当前授权分派: PortalAssignment[]
  授权桶号: { 关联调配批次: number; 桶号: string; 当前授权来源: string }[]
  我的凭据提交: PortalEvidence[]
}

const roles = [
  { key: 'service', label: '客服工作区' },
  { key: 'assistant', label: '协办人受控入口' },
] as const
const activeRole = ref<(typeof roles)[number]['key']>('service')

const assignments = ref<Row[]>([])
const evidences = ref<Row[]>([])
const reviews = ref<ReviewRow[]>([])
const message = ref('')
const messageOk = ref(true)

function notify(text: string, ok = true) {
  message.value = text
  messageOk.value = ok
}

function blankForm(fields: string[]) {
  return Object.fromEntries(fields.map((field) => [field, '']))
}

const dispatchForm = ref<Record<string, string>>(
  blankForm(['关联调配批次', '桶号', '授权来源', '协办人', '授权开始', '授权结束', '关联客诉']),
)
const reviewForm = ref<Record<string, string>>(blankForm(['关联调配批次', '桶号']))
const caseQuery = ref<{ blend: number | null; bucket: string }>({ blend: null, bucket: '' })
const caseFile = ref<CaseFile | null>(null)

async function refreshServiceTables() {
  const [assignResult, evidenceResult, reviewResult] = await Promise.all([
    listEntries('coop_assignment'),
    listEntries('coop_evidence'),
    listEntries('coop_review'),
  ])
  assignments.value = assignResult.items as Row[]
  evidences.value = evidenceResult.items as Row[]
  reviews.value = reviewResult.items as ReviewRow[]
}

async function onDispatch() {
  try {
    const values: Record<string, string | number | null> = { ...dispatchForm.value }
    values.关联调配批次 = Number(values.关联调配批次)
    values.授权来源 = Number(values.授权来源)
    values.关联客诉 = values.关联客诉 ? Number(values.关联客诉) : null
    const result = await dispatchAssignment(values)
    notify(result.message)
    dispatchForm.value = blankForm(Object.keys(dispatchForm.value))
    await refreshServiceTables()
  } catch (error) {
    notify(error instanceof Error ? error.message : '分派失败', false)
  }
}

const reassignTarget = ref<Row | null>(null)
const reassignForm = ref(blankForm(['新授权来源', '新协办人', '授权开始', '授权结束', '改派原因']))

function openReassign(row: Row) {
  reassignTarget.value = row
  reassignForm.value = blankForm(['新授权来源', '新协办人', '授权开始', '授权结束', '改派原因'])
}

async function onReassign() {
  if (!reassignTarget.value) return
  try {
    await reassignAssignment(Number(reassignTarget.value.id), {
      新授权来源: Number(reassignForm.value.新授权来源),
      新协办人: reassignForm.value.新协办人,
      授权开始: reassignForm.value.授权开始,
      授权结束: reassignForm.value.授权结束,
      改派原因: reassignForm.value.改派原因,
    })
    notify('来源更正，授权已改派，旧分派已留痕')
    reassignTarget.value = null
    await refreshServiceTables()
  } catch (error) {
    notify(error instanceof Error ? error.message : '改派失败', false)
  }
}

async function onCollect(evidenceId: number) {
  try {
    await collectEvidence(evidenceId)
    notify('凭据已领取入卷')
    await refreshServiceTables()
  } catch (error) {
    notify(error instanceof Error ? error.message : '领取失败', false)
  }
}

async function onScheduleReview() {
  try {
    await scheduleReview({
      关联调配批次: Number(reviewForm.value.关联调配批次),
      桶号: reviewForm.value.桶号,
    })
    notify('现场复核已安排')
    await refreshServiceTables()
  } catch (error) {
    notify(error instanceof Error ? error.message : '安排复核失败', false)
  }
}

const concludeTarget = ref<ReviewRow | null>(null)
const concludeForm = ref({ citeText: '', 结论: '' })

function openConclude(row: Row) {
  concludeTarget.value = row
  concludeForm.value = { citeText: '', 结论: '' }
}

async function onConclude() {
  if (!concludeTarget.value) return
  try {
    const cited = concludeForm.value.citeText
      .split(',')
      .map((item) => Number(item.trim()))
      .filter((item) => Number.isInteger(item))
    await concludeReview(Number(concludeTarget.value.id), {
      结论: concludeForm.value.结论,
      引用凭据: cited,
    })
    notify('复核已结案，同一桶形成唯一有效结论')
    concludeTarget.value = null
    await refreshServiceTables()
  } catch (error) {
    notify(error instanceof Error ? error.message : '结案失败', false)
  }
}

async function onLoadCase() {
  if (caseQuery.value.blend === null) return
  try {
    caseFile.value = (await loadCaseFile(caseQuery.value.blend, caseQuery.value.bucket)) as CaseFile
    notify('卷宗已调取')
  } catch (error) {
    notify(error instanceof Error ? error.message : '卷宗调取失败', false)
  }
}

// ---------------- 协办人入口 ----------------
const portalName = ref('')
const portal = ref<PortalView | null>(null)
const evidenceForm = ref(blankForm(['关联调配批次', '桶号', '附件名称', '凭据类型']))

async function onLoadPortal() {
  try {
    portal.value = (await loadPortal(portalName.value)) as PortalView
  } catch (error) {
    notify(error instanceof Error ? error.message : '入口读取失败', false)
  }
}

async function onSubmitEvidence() {
  try {
    await submitEvidence({
      关联调配批次: Number(evidenceForm.value.关联调配批次),
      桶号: evidenceForm.value.桶号,
      协办人: portalName.value,
      附件名称: evidenceForm.value.附件名称,
      凭据类型: evidenceForm.value.凭据类型 || undefined,
    })
    notify('凭据已签发，等待客服领取')
    evidenceForm.value = blankForm(Object.keys(evidenceForm.value))
    await onLoadPortal()
  } catch (error) {
    notify(error instanceof Error ? error.message : '凭据签发被拒绝', false)
  }
}

onMounted(refreshServiceTables)
</script>
