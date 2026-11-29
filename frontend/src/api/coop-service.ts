import { request } from './client'

/** 供应商协办受控入口的接口封装，对应后端 /api/coop/*。 */

export type ActionResult<T = Record<string, unknown>> = {
  ok: boolean
  message: string
  entry?: T
}

async function postJson<T>(path: string, body: unknown): Promise<ActionResult<T>> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const payload = (await response.json()) as ActionResult<T> & { detail?: string }
  if (!response.ok) {
    throw new Error(payload.detail ?? payload.message ?? '操作未被受理')
  }
  return payload
}

/** 客服按来源分派供应商协办。 */
export function dispatchAssignment(values: Record<string, string | number | null>) {
  return postJson('/api/coop/assignments', { values })
}

/** 来源更正后改派给新来源协办人。 */
export function reassignAssignment(
  assignmentId: number,
  payload: {
    新授权来源: number
    新协办人: string
    授权开始: string
    授权结束: string
    改派原因: string
  },
) {
  return postJson(`/api/coop/assignments/${assignmentId}/reassign`, payload)
}

/** 协办人受控入口交回采收凭据。 */
export function submitEvidence(payload: {
  关联调配批次: number
  桶号: string
  协办人: string
  附件名称: string
  凭据类型?: string
  来源说明?: string
}) {
  return postJson('/api/coop/evidence', payload)
}

/** 客服领取凭据。 */
export function collectEvidence(evidenceId: number) {
  return postJson(`/api/coop/evidence/${evidenceId}/collect`, {})
}

/** 客服安排现场复核。 */
export function scheduleReview(values: Record<string, string | number>) {
  return postJson('/api/coop/reviews', { values })
}

/** 客服出具复核结论。 */
export function concludeReview(
  reviewId: number,
  payload: { 结论: string; 引用凭据: number[] },
) {
  return postJson(`/api/coop/reviews/${reviewId}/conclude`, payload)
}

/** 协办人视图：当前授权来源、授权桶号与本人提交。 */
export async function loadPortal(assistant: string) {
  const response = await request(`/api/coop/portal?assistant=${encodeURIComponent(assistant)}`)
  if (!response.ok) throw new Error('协办入口读取失败')
  return await response.json()
}

/** 客服案件卷宗：按调配批次 + 桶号对照全部授权、凭据与复核。 */
export async function loadCaseFile(blend: number, bucket: string) {
  const query = new URLSearchParams({ blend: String(blend), bucket })
  const response = await request(`/api/coop/case-file?${query.toString()}`)
  if (!response.ok) throw new Error('案件卷宗读取失败')
  return await response.json()
}
