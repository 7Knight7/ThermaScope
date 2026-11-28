import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, DEMO_MODE, previewUrl } from '@/lib/api'
import { useSelection } from '@/context/SelectionContext'
import { useScenes } from '@/hooks/useScenes'
import { ImageViewer } from '@/components/thermascope/ImageViewer'
import { PatchPicker } from '@/components/thermascope/PatchPicker'
import { fmtInt, fmtNum, patchNumber, sceneName, splitLabel } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Info, Loader2 } from 'lucide-react'

type PatchMeta = {
  valid_pixels?: number
  valid_fraction?: number
  width?: number
  height?: number
  normalization?: { thermal?: { mean?: number } }
  preview_note?: string
}

export function SceneExplorerPage() {
  const { sceneId, patchId, setSelection } = useSelection()
  const scenes = useScenes()
  const [meta, setMeta] = useState<PatchMeta | null>(null)
  const [metaError, setMetaError] = useState<string | null>(null)
  const [sceneFilter, setSceneFilter] = useState('')

  useEffect(() => {
    if (!sceneId || !patchId) return
    let alive = true
    setMetaError(null)
    api
      .patchMeta(sceneId, patchId)
      .then((m) => alive && setMeta(m as PatchMeta))
      .catch((e) => alive && setMetaError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [sceneId, patchId])

  const scene = scenes.find((s) => s.scene_id === sceneId)
  const q = sceneFilter.trim().toLowerCase()
  const filteredScenes = scenes.filter(
    (s) => !q || s.scene_id.toLowerCase().includes(q) || (s.region ?? '').toLowerCase().includes(q),
  )

  if (!scenes.length) return <Loader2 className="mx-auto h-8 w-8 animate-spin text-accent" />

  return (
    <div className="space-y-6">
      <header className="max-w-2xl">
        <h1 className="text-3xl font-semibold text-text">Scene Explorer</h1>
        <p className="mt-1 text-sm text-muted">
          Browse the {scenes.length} Landsat scenes and their 256 × 256 px patches as they were prepared for the
          model, before any super-resolution.
        </p>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="space-y-4 rounded-xl border border-border-slate bg-surface p-4 shadow-glow">
          <div className="space-y-2">
            <h2 className="text-sm font-semibold text-text">Scene</h2>
            <input
              className="w-full rounded-lg border border-border-slate bg-midnight px-3 py-2 text-sm placeholder:text-muted-dim"
              placeholder="Filter by region or ID"
              value={sceneFilter}
              onChange={(e) => setSceneFilter(e.target.value)}
            />
            <div className="max-h-64 space-y-1 overflow-y-auto pr-1">
              {filteredScenes.map((s) => {
                const active = s.scene_id === sceneId
                return (
                  <button
                    key={s.scene_id}
                    type="button"
                    onClick={() => setSelection(s.scene_id, '')}
                    className={cn(
                      'w-full rounded-lg border px-3 py-2 text-left transition-colors',
                      active ? 'border-accent/40 bg-accent/10' : 'border-transparent hover:bg-surface-elevated',
                    )}
                  >
                    <span className={cn('block truncate text-sm', active ? 'text-accent' : 'text-text')}>
                      {sceneName(s)}
                    </span>
                    <span className="mt-0.5 block text-[11px] text-muted-dim">
                      {splitLabel(s.split_role)} · {fmtInt(s.patches_after_qa)} patches · {s.sensor ?? 'Landsat'}
                    </span>
                  </button>
                )
              })}
              {!filteredScenes.length && <p className="px-1 py-2 text-xs text-muted">No scene matches “{sceneFilter}”.</p>}
            </div>
          </div>

          <div className="space-y-2 border-t border-border-slate pt-4">
            <h2 className="text-sm font-semibold text-text">Patch</h2>
            <PatchPicker
              sceneId={sceneId}
              patchId={patchId}
              sceneTotal={scene?.patches_after_qa}
              onSelect={(p) => setSelection(sceneId, p)}
            />
          </div>

          <Link
            to={`/studio?scene=${encodeURIComponent(sceneId)}&patch=${encodeURIComponent(patchId)}`}
            className={cn(
              'block rounded-lg bg-accent py-2.5 text-center text-sm font-semibold text-midnight transition-colors hover:bg-accent-dim',
              !patchId && 'pointer-events-none opacity-50',
            )}
          >
            {DEMO_MODE ? 'Open this patch in the studio' : 'Process this patch'}
          </Link>
        </div>

        <div className="min-w-0 space-y-4">
          <div>
            <h2 className="text-xl font-semibold text-text">
              {sceneName(scene, sceneId)} <span className="text-muted">· Patch {patchNumber(patchId)}</span>
            </h2>
            <p className="mt-1 font-mono text-[11px] text-muted-dim break-all">
              {sceneId} / {patchId || '—'}
              {scene?.acquisition_date && ` · acquired ${formatAcq(scene.acquisition_date)}`}
            </p>
          </div>

          {metaError && <p className="text-sm text-error">Couldn't load this patch: {metaError}</p>}
          {meta && (
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Fact label="Valid pixels" value={fmtInt(meta.valid_pixels)} />
              <Fact
                label="Usable area"
                value={meta.valid_fraction != null ? `${fmtNum(meta.valid_fraction * 100, 1)} %` : '—'}
              />
              <Fact label="Size" value={meta.width ? `${meta.width} × ${meta.height} px` : '—'} />
              <Fact label="Scene mean temp." value={`${fmtNum(meta.normalization?.thermal?.mean, 1)} K`} />
            </dl>
          )}

          {patchId ? (
          <div className="grid gap-4 md:grid-cols-2">
            <figure className="space-y-2">
              <ImageViewer src={previewUrl(sceneId, patchId, 'thermal_colormap')} alt="Thermal reference (30 m)" />
              <figcaption className="text-xs text-muted">Thermal band at its native 30 m, 295–320 K scale.</figcaption>
            </figure>
            <figure className="space-y-2">
              <ImageViewer src={previewUrl(sceneId, patchId, 'rgb')} alt="True-colour RGB" />
              <figcaption className="text-xs text-muted">True-colour view of the same ground, for orientation.</figcaption>
            </figure>
          </div>
          ) : (
            <p className="py-16 text-center text-sm text-muted">Loading this scene's patches…</p>
          )}

          <p className="flex items-start gap-2 text-xs text-muted-dim">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            {meta?.preview_note ?? 'These are the input patches, not model output. Open the studio to see the pipeline result.'}
          </p>
        </div>
      </div>
    </div>
  )
}

function formatAcq(d: string) {
  const m = d.match(/^(\d{4})(\d{2})(\d{2})$/)
  if (!m) return d
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border-slate bg-surface px-3 py-2">
      <dt className="text-[11px] text-muted-dim">{label}</dt>
      <dd className="mt-0.5 font-mono text-sm text-text">{value}</dd>
    </div>
  )
}
