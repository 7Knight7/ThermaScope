import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, artifactUrl, COLORIZATION_VERSION, DEMO_MODE, previewUrl, type RunManifest } from '@/lib/api'
import { Link } from 'react-router-dom'
import { useScenes } from '@/hooks/useScenes'
import { patchNumber, runDate, sceneName } from '@/lib/format'
import { useSelection } from '@/context/SelectionContext'
import { ImageViewer } from '@/components/thermascope/ImageViewer'
import { FrozenDisclaimer } from '@/components/thermascope/FrozenDisclaimer'
import { JobProgressPanel } from '@/components/thermascope/JobProgressPanel'
import { Loader2, Play } from 'lucide-react'

const METHODS = [
  {
    key: 'A_standard_colormap',
    label: 'A — Standard colormap',
    note: 'Colour = predicted surface temperature on a fixed 295–320 K scale.',
  },
  {
    key: 'B_rgb_guided',
    label: 'B — RGB boundaries',
    note: 'Same colours as A. Cyan lines mark land-cover boundaries found in the RGB image; they are not temperature information.',
  },
  {
    key: 'C_rgb_overlay',
    label: 'C — RGB overlay',
    note: '55% thermal colours blended with 45% true-colour RGB for geographic context; blending lowers thermal contrast.',
  },
] as const

type RunPatch = NonNullable<RunManifest['patches']>[number]

function runPatchIds(r: RunManifest): string[] {
  return r.patches?.map((p) => p.patch_id) ?? r.patch_ids ?? (r.patch_id ? [r.patch_id] : [])
}

function runScene(r: RunManifest): string | undefined {
  return r.scene_id ?? r.patches?.[0]?.scene_id
}

/** Runs that produced colorizations for this scene/patch: current colorization first, then newest. */
function runsForPatch(runs: RunManifest[], sceneId: string, patchId: string): RunManifest[] {
  const mine = runs.filter((r) => r.status === 'completed' && runScene(r) === sceneId && runPatchIds(r).includes(patchId))
  return [
    ...mine.filter((r) => r.colorization_version === COLORIZATION_VERSION),
    ...mine.filter((r) => r.colorization_version !== COLORIZATION_VERSION),
  ]
}

export function ColorizationStudioPage() {
  const [params] = useSearchParams()
  const { sceneId, patchId, setSelection } = useSelection()
  const scenes = useScenes()
  const [matching, setMatching] = useState<RunManifest[]>([])
  const [runId, setRunId] = useState('')
  const [run, setRun] = useState<RunManifest | null>(null)
  const [loading, setLoading] = useState(true)
  const [job, setJob] = useState<RunManifest | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    const s = params.get('scene')
    const p = params.get('patch')
    if (s && p) setSelection(s, p)
  }, [params, setSelection])

  // An explicit ?run= link (e.g. from Experiment History) selects that run and its first patch.
  useEffect(() => {
    const id = params.get('run')
    if (!id) return
    api.run(id).then((r) => {
      const full = r.manifest ? { ...r, ...r.manifest } : r
      const first = full.patches?.[0]
      if (first) setSelection(first.scene_id, first.patch_id)
      setRunId(id)
    })
  }, [params, setSelection])

  const refresh = useCallback(async () => {
    const all = await api.history()
    const found = runsForPatch(all, sceneId, patchId)
    setMatching(found)
    setRunId((cur) => (cur && found.some((r) => r.run_id === cur) ? cur : (found[0]?.run_id ?? '')))
  }, [sceneId, patchId])

  useEffect(() => {
    setLoading(true)
    setRun(null)
    refresh().finally(() => setLoading(false))
  }, [refresh])

  useEffect(() => {
    if (!runId) {
      setRun(null)
      return
    }
    api.run(runId).then((r) => setRun(r.manifest ? { ...r, ...r.manifest } : r))
  }, [runId])

  async function runThisPatch() {
    setError(null)
    setElapsed(0)
    try {
      const { job_id } = await api.submitJob({ mode: 'single', scene_id: sceneId, patch_id: patchId })
      const t0 = Date.now()
      for (;;) {
        await new Promise((r) => setTimeout(r, 1200))
        const j = await api.job(job_id)
        setJob(j)
        setElapsed((Date.now() - t0) / 1000)
        if (j.status === 'completed' || j.status === 'failed') break
      }
      await refresh()
      setRunId(job_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setJob((j) => (j?.status === 'failed' ? j : null))
    }
  }

  const rootKey = run?.output_root_key ?? 'ui_runs'
  const patch: RunPatch | undefined = run?.patches?.find((p) => p.scene_id === sceneId && p.patch_id === patchId)
  const fileUrl = (rel?: string) => {
    const clean = rel?.replace(/\\/g, '/')
    if (!clean || !run?.run_id) return null
    return artifactUrl(rootKey, rootKey === 'ui_runs' ? `${run.run_id}/${clean}` : clean)
  }
  const running = job?.status === 'running' || job?.status === 'queued'
  const sceneLabel = sceneName(scenes.find((s) => s.scene_id === sceneId), sceneId)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold text-text">Colorization Studio</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          Three ways to read the same refined temperatures. The colours are for viewing; the temperatures themselves
          are kept as Kelvin values.
        </p>
      </div>
      <FrozenDisclaimer />

      <div className="flex flex-wrap items-center gap-3 text-xs">
        <span className="rounded-lg border border-border-slate bg-surface px-3 py-2 text-sm text-text" title={`${sceneId} / ${patchId}`}>
          {sceneLabel} · Patch <span className="font-mono">{patchNumber(patchId)}</span>
        </span>
        {matching.length > 1 && (
          <select
            className="rounded-lg border border-border-slate bg-surface px-3 py-2"
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
          >
            {matching.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {runDate(r.run_id) ?? r.run_id}
                {r.colorization_version === COLORIZATION_VERSION ? '' : ' (before colour fix)'}
              </option>
            ))}
          </select>
        )}
        <button
          type="button"
          onClick={runThisPatch}
          disabled={running}
          className="flex items-center gap-2 rounded-lg bg-accent px-3 py-2 font-semibold text-midnight hover:bg-accent-dim disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" /> {patch ? 'Run this patch again' : 'Run this patch'}
        </button>
        <span className="text-muted">
          To change patch, use the{' '}
          <Link to="/explorer" className="text-accent hover:underline">Scene Explorer</Link>.
        </span>
      </div>

      {job && <JobProgressPanel job={job} elapsedSec={elapsed} />}
      {error && <p className="text-sm text-error">{error}</p>}

      {loading ? (
        <Loader2 className="mx-auto h-8 w-8 animate-spin text-accent" />
      ) : !patch ? (
        !running && (
          <p className="text-sm text-muted">
            Patch {patchNumber(patchId)} hasn't been coloured yet. Use <strong>Run this patch</strong> to create all three views.
          </p>
        )
      ) : (
        <>
          {run && run.colorization_version !== COLORIZATION_VERSION && (
            <p className="text-xs text-warning">
              This run was made before the colour fix (RGB bands were swapped and too dark, and B was almost identical
              to A). Re-run the patch for corrected images; if the top bar shows RESTART API, restart the API first.
            </p>
          )}
          <div className="grid gap-4 lg:grid-cols-3">
            {METHODS.map((m) => {
              const src = fileUrl(patch.colorization_outputs?.[m.key])
              return (
                <div key={m.key} className="space-y-2">
                  <h3 className="text-sm font-semibold text-text">{m.label}</h3>
                  {src ? (
                    <ImageViewer src={src} alt={m.label} downloadName={`${m.key}_${patchId}.png`} />
                  ) : (
                    <p className="text-xs text-muted">Not produced by this run.</p>
                  )}
                  <p className="text-xs text-muted">{m.note}</p>
                </div>
              )
            })}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-text">True-colour RGB (input context)</h3>
              <ImageViewer src={previewUrl(sceneId, patchId, 'rgb')} alt="True-colour RGB" />
            </div>
            {fileUrl(patch.colorization_outputs?.A_standard_colormap?.replace('.png', '_legend.png')) && (
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-text">Kelvin legend</h3>
                <ImageViewer
                  src={fileUrl(patch.colorization_outputs?.A_standard_colormap?.replace('.png', '_legend.png'))!}
                  alt="Legend"
                />
              </div>
            )}
          </div>
          {!DEMO_MODE && fileUrl(patch.thermal_kelvin_file) && (
            <p className="text-xs text-muted">
              Kelvin array:{' '}
              <a href={fileUrl(patch.thermal_kelvin_file)!} className="text-accent underline" download>
                download .npy
              </a>{' '}
              (not embedded in PNG)
            </p>
          )}
        </>
      )}
    </div>
  )
}
