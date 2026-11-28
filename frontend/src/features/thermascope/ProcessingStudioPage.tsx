import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { api, artifactUrl, DEMO_MODE, previewUrl, type RunManifest } from '@/lib/api'
import { PatchPicker } from '@/components/thermascope/PatchPicker'
import { useScenes } from '@/hooks/useScenes'
import { fmtDuration, patchNumber, sceneName, splitLabel } from '@/lib/format'
import { useSelection } from '@/context/SelectionContext'
import { FrozenDisclaimer } from '@/components/thermascope/FrozenDisclaimer'
import { ImageViewer } from '@/components/thermascope/ImageViewer'
import { CompareSlider } from '@/components/thermascope/CompareSlider'
import { JobProgressPanel } from '@/components/thermascope/JobProgressPanel'
import { SceneOverview } from '@/components/thermascope/SceneOverview'
import { Play, Lock } from 'lucide-react'

const TABS = [
  { id: 'preview_thermal', label: 'Reference thermal' },
  { id: 'preview_rgb', label: 'Reference RGB' },
  { id: 'input_lr', label: 'LR input' },
  { id: 'bicubic', label: 'Bicubic' },
  { id: 'swinir', label: 'SwinIR' },
  { id: 'refined', label: 'Refined' },
  { id: 'color_a', label: 'Colormap A' },
  { id: 'compare', label: 'Compare' },
  { id: 'error_maps', label: 'Error maps' },
  { id: 'overview', label: 'Scene overview' },
] as const

export function ProcessingStudioPage() {
  const [params] = useSearchParams()
  const { sceneId, patchId, setSelection } = useSelection()
  const scenes = useScenes()
  const [frozen, setFrozen] = useState<Record<string, unknown> | null>(null)
  const [tab, setTab] = useState<(typeof TABS)[number]['id']>('preview_thermal')
  const [jobId, setJobId] = useState<string | null>(null)
  const [job, setJob] = useState<RunManifest | null>(null)
  const [activeRun, setActiveRun] = useState<RunManifest | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const [t0, setT0] = useState<number | null>(null)

  useEffect(() => {
    const s = params.get('scene')
    const p = params.get('patch')
    if (s && p) setSelection(s, p)
  }, [params, setSelection])

  useEffect(() => {
    api.overview().then((o) => setFrozen(o.frozen_config_summary))
  }, [])

  // Outputs live on the server, not in this page: on (re)entry or a new selection, show the latest
  // finished run for this scene/patch, or resume watching one that is still running.
  useEffect(() => {
    if (!sceneId || !patchId) return
    let cancelled = false
    setActiveRun((r) => (r && r.scene_id === sceneId && r.patch_id === patchId ? r : null))
    api
      .runs()
      .then((runs) => {
        if (cancelled) return
        const mine = runs.filter(
          (r) => r.mode === 'single' && r.scene_id === sceneId && (r.patch_id ?? r.patch_ids?.[0]) === patchId,
        )
        const live = mine.find((r) => r.status === 'running' || r.status === 'queued')
        if (live) {
          setJobId(live.run_id)
          return
        }
        const done = mine.find((r) => r.status === 'completed' && r.stage_artifacts)
        if (done) setActiveRun((cur) => cur ?? done)
      })
      .catch(() => {
        /* history is optional */
      })
    return () => {
      cancelled = true
    }
  }, [sceneId, patchId])

  useEffect(() => {
    if (!jobId) return
    setT0(Date.now())
    const poll = setInterval(async () => {
      try {
        const j = await api.job(jobId)
        setJob(j)
        if (j.status === 'completed' || j.status === 'failed') {
          clearInterval(poll)
          if (j.status === 'completed') setActiveRun(j)
        }
      } catch {
        /* retry */
      }
    }, 1200)
    return () => clearInterval(poll)
  }, [jobId])

  useEffect(() => {
    if (!t0 || !job || (job.status !== 'running' && job.status !== 'queued')) return
    const t = setInterval(() => setElapsed((Date.now() - t0) / 1000), 500)
    return () => clearInterval(t)
  }, [t0, job])

  async function runPipeline() {
    setSubmitting(true)
    setError(null)
    setJob(null)
    setActiveRun(null)
    setElapsed(0)
    try {
      const res = await api.submitJob({ mode: 'single', scene_id: sceneId, patch_id: patchId })
      setJobId(res.job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSubmitting(false)
    }
  }

  const run = activeRun
  const jobRunning = job?.status === 'running' || job?.status === 'queued'
  const pendingMessage = jobRunning
    ? 'Pipeline running — this output appears when the run finishes.'
    : 'Run pipeline to generate this stage output.'
  const rootKey = run?.output_root_key ?? 'ui_runs'
  const rid = run?.run_id ?? jobId ?? ''
  const stages = run?.stage_artifacts ?? {}
  const colorOut = run?.patches?.[0]?.colorization_outputs

  function stageUrl(key: string) {
    const rel = stages[key]
    if (!rel || !rid) return null
    return artifactUrl(rootKey, `${rid}/${rel}`)
  }

  function tabImageSrc(): string | null {
    switch (tab) {
      case 'preview_thermal':
        return patchId ? previewUrl(sceneId, patchId, 'thermal_colormap') : null
      case 'preview_rgb':
        return patchId ? previewUrl(sceneId, patchId, 'rgb') : null
      case 'input_lr':
        return stageUrl('input_lr')
      case 'bicubic':
        return stageUrl('bicubic')
      case 'swinir':
        return stageUrl('swinir')
      case 'refined':
        return stageUrl('refined')
      case 'color_a':
        if (colorOut?.A_standard_colormap && rid)
          return artifactUrl(rootKey, rootKey === 'ui_runs' ? `${rid}/${colorOut.A_standard_colormap.replace(/\\/g, '/')}` : colorOut.A_standard_colormap.replace(/\\/g, '/'))
        return stageUrl('refined')
      default:
        return null
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold text-text">Processing Studio</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          Pick a patch and run it through the pipeline: degrade to a coarse input, super-resolve ×2 with SwinIR,
          correct it against the measured temperatures, then colour it.
          {DEMO_MODE && ' In this demo the run replays its saved result.'}
        </p>
      </div>

      <FrozenDisclaimer />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <div className="rounded-xl border border-border-slate bg-surface p-4 shadow-glow space-y-3">
            <label htmlFor="studio-scene" className="block text-sm font-semibold text-text">Scene</label>
            <select
              id="studio-scene"
              className="w-full rounded-lg border border-border-slate bg-midnight px-3 py-2 text-sm text-text"
              value={sceneId}
              onChange={(e) => setSelection(e.target.value, patchId)}
            >
              {scenes.map((s) => (
                <option key={s.scene_id} value={s.scene_id}>
                  {sceneName(s)} ({splitLabel(s.split_role)})
                </option>
              ))}
            </select>
            <p className="pt-1 text-sm font-semibold text-text">Patch</p>
            <PatchPicker
              sceneId={sceneId}
              patchId={patchId}
              sceneTotal={scenes.find((x) => x.scene_id === sceneId)?.patches_after_qa}
              onSelect={(p) => setSelection(sceneId, p)}
            />
            <button
              type="button"
              disabled={submitting || job?.status === 'running'}
              onClick={runPipeline}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-accent py-3 text-sm font-semibold text-midnight hover:bg-accent-dim disabled:opacity-50 transition-colors"
            >
              <Play className="h-4 w-4" /> Run patch {patchNumber(patchId)}
            </button>
            {error && <p className="text-xs text-error">{error}</p>}
            {job && (job.status === 'running' || job.status === 'queued' || job.status === 'failed') && (
              <JobProgressPanel job={job} elapsedSec={elapsed} />
            )}
            {run?.status === 'completed' && (
              <div className="text-xs text-success">
                Finished in {fmtDuration(run.runtime_s)}{DEMO_MODE && ' (original CPU run)'}.{' '}
                <Link to={`/results?run=${run.run_id}`} className="text-accent underline">
                  See its metrics
                </Link>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-border-slate bg-surface p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-text">
              <Lock className="h-3.5 w-3.5 text-accent" /> Fixed settings
            </h3>
            <p className="mt-1 text-xs text-muted-dim">Locked for the reported experiments; not adjustable here.</p>
            <FrozenSettings frozen={frozen} />
          </div>
        </div>

        <div className="min-w-0 space-y-4">
          <div className="-mx-1 flex gap-1 overflow-x-auto border-b border-border-slate px-1 pb-2" role="tablist">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                role="tab"
                aria-selected={tab === t.id}
                className={`shrink-0 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  tab === t.id ? 'bg-accent/15 text-accent' : 'text-muted hover:text-text'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <AnimatePresence mode="wait">
            <motion.div key={tab} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>
              {tab === 'overview' ? (
                <SceneOverview sceneId={sceneId} patchId={patchId} />
              ) : tab === 'error_maps' ? (
                stageUrl('error_maps') ? (
                  <div className="space-y-2">
                    <ImageViewer src={stageUrl('error_maps')!} alt="Error maps" downloadName={`thermascope_error_maps_${patchId}.png`} />
                    <p className="text-xs text-muted">
                      Each map shows |prediction − 30 m Landsat reference| in Kelvin on the same 0–1 K scale: darker means
                      closer to the reference. The mean error under each map is the per-patch MAE for this run.
                    </p>
                  </div>
                ) : (
                  <p className="text-sm text-muted py-12 text-center">
                    {jobRunning
                      ? pendingMessage
                      : run
                        ? 'This run was made before error maps were added. Run the pipeline again for this patch.'
                        : 'Run pipeline to generate error maps.'}
                  </p>
                )
              ) : tab === 'compare' ? (
                stageUrl('bicubic') && stageUrl('refined') ? (
                  <CompareSlider beforeSrc={stageUrl('bicubic')!} afterSrc={stageUrl('refined')!} beforeLabel="Bicubic" afterLabel="Refined" />
                ) : (
                  <p className="text-sm text-muted py-12 text-center">
                    {jobRunning ? pendingMessage : 'Run pipeline to enable bicubic vs refined comparison.'}
                  </p>
                )
              ) : tabImageSrc() ? (
                <ImageViewer src={tabImageSrc()!} alt={tab} downloadName={`thermascope_${tab}.png`} />
              ) : (
                <p className="text-sm text-muted py-12 text-center">
                  {tab.startsWith('preview_') ? 'Loading reference preview…' : pendingMessage}
                </p>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </div>
  )
}

function FrozenSettings({ frozen }: { frozen: Record<string, unknown> | null }) {
  if (!frozen) return <p className="mt-3 text-xs text-muted">Loading…</p>
  const deg = (frozen.degradation ?? {}) as Record<string, unknown>
  const cmap = frozen.colormap_kelvin as [number, number] | undefined
  const rows: Array<[string, string]> = [
    ['Upscale factor', `×${deg.scale ?? 2}`],
    ['Input blur (σ)', `${deg.blur_sigma_hr_pixels ?? '—'} px`],
    ['Input noise', `${deg.noise_std_kelvin ?? '—'} K`],
    ['Downsampling', String(deg.downsample_method ?? '—')],
    ['Refinement strength (β)', String(frozen.refinement_beta ?? '—')],
    ['Colour scale', cmap ? `${cmap[0]}–${cmap[1]} K` : '—'],
    ['Random seed', String(frozen.eval_seed ?? '—')],
  ]
  return (
    <dl className="mt-3 divide-y divide-border-slate/60 text-xs">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3 py-1.5">
          <dt className="text-muted">{k}</dt>
          <dd className="font-mono text-text">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
