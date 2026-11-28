/** Shared display formatting so every page names scenes, patches, methods and numbers the same way. */

import type { SceneSummary } from '@/lib/api'

const intFmt = new Intl.NumberFormat('en-US')

/** 15985 -> "15,985"; null/undefined -> "—". */
export function fmtInt(n: number | string | null | undefined): string {
  const v = typeof n === 'string' ? Number(n) : n
  return v == null || !Number.isFinite(v) ? '—' : intFmt.format(v)
}

/** Fixed decimals, or "—" for missing / non-finite values. */
export function fmtNum(n: number | null | undefined, digits = 2): string {
  return n == null || !Number.isFinite(n) ? '—' : n.toFixed(digits)
}

/** Seconds -> "8.5 s" / "1 min 12 s". */
export function fmtDuration(sec: number | null | undefined): string {
  if (sec == null || !Number.isFinite(sec)) return '—'
  if (sec < 60) return `${sec.toFixed(1)} s`
  return `${Math.floor(sec / 60)} min ${Math.round(sec % 60)} s`
}

/** Run IDs look like 20261128T151641_61c3cdee -> "28 Nov 2026, 15:16". */
export function runDate(runId: string | undefined): string | null {
  const m = runId?.match(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/)
  if (!m) return null
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]))
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

/** "Kerala coast / Western Ghats" -> "Kerala coast"; falls back to the WRS path/row of the ID. */
export function sceneName(scene: Pick<SceneSummary, 'scene_id' | 'region'> | undefined, sceneId?: string): string {
  const region = scene?.region?.split(/[,/(]/)[0]?.trim()
  if (region) return region
  const id = scene?.scene_id ?? sceneId ?? ''
  const pr = id.split('_')[2]
  return pr ? `Path ${pr.slice(0, 3)} · Row ${pr.slice(3)}` : id
}

const SPLIT_LABEL: Record<string, string> = {
  train: 'Training',
  validation: 'Validation',
  test: 'Locked test',
  test_locked: 'Locked test',
}
export function splitLabel(role: string | undefined): string {
  return role ? (SPLIT_LABEL[role] ?? role) : ''
}

/** Patch IDs are zero-padded six-digit strings; show them as "Patch 96" in prose. */
export function patchNumber(patchId: string | undefined): string {
  if (!patchId) return '—'
  const n = Number(patchId)
  return Number.isFinite(n) ? String(n) : patchId
}

/** Digits typed by the user -> canonical padded patch ID ("96" -> "000096"). */
export function toPatchId(input: string): string | null {
  const d = input.replace(/\D/g, '')
  return d ? d.slice(-6).padStart(6, '0') : null
}

const METHOD_LABEL: Record<string, string> = {
  bicubic: 'Bicubic',
  swinir_pretrained: 'SwinIR ×2',
  swinir: 'SwinIR ×2',
  swinir_consistency_refined: 'SwinIR + refinement',
  refined: 'SwinIR + refinement',
}
export function methodLabel(key: string): string {
  return METHOD_LABEL[key] ?? key.replace(/_/g, ' ')
}
