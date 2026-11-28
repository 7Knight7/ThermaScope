import { Link } from 'react-router-dom'
import { motion, useReducedMotion } from 'framer-motion'
import { api, artifactUrl, DEMO_MODE, loadDemoIndex, previewUrl, type Overview, type RunManifest } from '@/lib/api'
import { useEffect, useState } from 'react'
import { useAsyncData } from '@/hooks/useAsyncData'
import { DemoGuide } from '@/components/thermascope/DemoGuide'
import { FrozenDisclaimer } from '@/components/thermascope/FrozenDisclaimer'
import { KelvinScale } from '@/components/thermascope/KelvinScale'
import { fmtInt, patchNumber, sceneName } from '@/lib/format'
import { AlertCircle, BarChart3, Loader2, Play } from 'lucide-react'

const WORKFLOW = [
  { step: 'Mask clouds', detail: 'Landsat QA bits remove cloud, cirrus, shadow and snow' },
  { step: 'Degrade', detail: 'Blur and downsample to a coarse 60 m input' },
  { step: 'Super-resolve', detail: 'SwinIR-S rebuilds the 30 m detail (×2)' },
  { step: 'Correct', detail: 'Consistency refinement pulls it back to measured temperatures' },
  { step: 'Colour', detail: 'Kelvin colormap, with RGB boundaries for context' },
]

export function OverviewPage() {
  const { data, loading, error } = useAsyncData(() => api.overview(), [])
  const reduce = useReducedMotion()
  const [demoPatches, setDemoPatches] = useState<number | null>(null)
  useEffect(() => {
    if (DEMO_MODE) loadDemoIndex().then((i) => setDemoPatches(Object.keys(i.runs).length))
  }, [])

  if (loading) {
    return (
      <div className="flex justify-center py-24">
        <Loader2 className="h-10 w-10 animate-spin text-accent" />
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="flex gap-3 rounded-xl border border-error/40 bg-error/10 p-6 text-error">
        <AlertCircle className="shrink-0" />
        <div>
          <p className="font-medium">The backend isn't reachable</p>
          <p className="mt-1 text-sm opacity-90">Start it from the project folder with “py -m backend”, then reload.</p>
        </div>
      </div>
    )
  }

  const o = data as Overview
  const studioHref =
    o.demo_patch_available && o.demo_scene_id && o.demo_patch_id
      ? `/studio?scene=${encodeURIComponent(o.demo_scene_id)}&patch=${encodeURIComponent(o.demo_patch_id)}`
      : '/studio'

  // Before/after of one real patch: the latest run's coarse input and refined output.
  const latest = o.latest_run as (RunManifest & { stage_artifacts?: Record<string, string> }) | null
  const stage = (key: string) =>
    latest?.run_id && latest.stage_artifacts?.[key] && (latest.output_root_key ?? 'ui_runs') === 'ui_runs'
      ? artifactUrl('ui_runs', `${latest.run_id}/${latest.stage_artifacts[key]}`)
      : null
  const fromRun = Boolean(stage('input_lr') && stage('refined'))
  const before =
    stage('input_lr') ??
    (o.demo_patch_available ? previewUrl(o.demo_scene_id!, o.demo_patch_id!, 'thermal_colormap') : null)
  const after =
    stage('refined') ??
    artifactUrl('integrated_pipeline_v1', 'patches/LC08_L2SP_144053_20250225_02_T1/patch_000096/A_standard_colormap.png')
  const heroScene = o.scenes.find((s) => s.scene_id === (latest?.scene_id ?? o.demo_scene_id))
  const heroPatch = latest?.patch_id ?? latest?.patch_ids?.[0] ?? o.demo_patch_id

  const reveal = (delay: number) =>
    reduce ? {} : { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.5, delay } }

  return (
    <div className="space-y-10">
      <section className="overflow-hidden rounded-2xl border border-border-slate bg-surface shadow-glow">
        <div className="grid gap-8 p-5 sm:p-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:gap-10 lg:p-10">
          <div className="flex flex-col justify-center">
            <h1 className="text-[2.5rem] font-semibold leading-[1.02] text-text sm:text-5xl lg:text-[3.5rem]">
              Twice the detail from Landsat's thermal band.
            </h1>
            <p className="mt-5 max-w-[52ch] text-base leading-relaxed text-muted">
              ThermaScope sharpens 30 m surface-temperature imagery with a SwinIR network, then corrects the result so
              every pixel stays consistent with what the satellite measured.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to={studioHref}
                className="inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2.5 text-sm font-semibold text-midnight transition-colors hover:bg-accent-dim"
              >
                <Play className="h-4 w-4" /> Open the Processing Studio
              </Link>
              <Link
                to="/results"
                className="inline-flex items-center gap-2 rounded-lg border border-border-slate px-5 py-2.5 text-sm font-medium text-text hover:bg-surface-elevated"
              >
                <BarChart3 className="h-4 w-4" /> See the benchmark
              </Link>
            </div>
          </div>

          <div className="min-w-0">
            <div className="grid grid-cols-2 gap-3">
              {[
                fromRun
                  ? { src: before, label: 'Coarse input', note: '60 m, synthetic' }
                  : { src: before, label: 'Landsat reference', note: '30 m, measured' },
                { src: after, label: 'ThermaScope output', note: '30 m, refined' },
              ].map((img, i) => (
                <motion.figure key={img.label} className="min-w-0" {...reveal(0.15 + i * 0.35)}>
                  <div className="aspect-square overflow-hidden rounded-lg border border-border-slate bg-midnight">
                    {img.src && (
                      <img
                        src={img.src}
                        alt={`${img.label}, ${img.note}`}
                        className="h-full w-full object-cover [image-rendering:pixelated]"
                        onError={(e) => ((e.target as HTMLImageElement).style.visibility = 'hidden')}
                      />
                    )}
                  </div>
                  <figcaption className="mt-2 text-sm text-text">
                    {img.label} <span className="text-muted-dim">· {img.note}</span>
                  </figcaption>
                </motion.figure>
              ))}
            </div>
            <div className="mt-5">
              <KelvinScale />
            </div>
            {heroPatch && (
              <p className="mt-2 text-xs text-muted-dim">
                {sceneName(heroScene, latest?.scene_id ?? o.demo_scene_id)}, patch {patchNumber(heroPatch)}.
              </p>
            )}
          </div>
        </div>
      </section>

      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Landsat 8/9 scenes" value={fmtInt(o.scenes_prepared)} />
        {DEMO_MODE ? (
          <Stat label="Patches in this demo" value={fmtInt(demoPatches)} />
        ) : (
          <Stat label="Cloud-free patches" value={fmtInt(o.total_patches)} />
        )}
        <Stat label="Refinement strength β" value={String(o.frozen_config_summary.refinement_beta ?? '—')} />
        <Stat
          label="SwinIR checkpoint"
          value={DEMO_MODE ? 'Precomputed' : o.checkpoint.available ? 'Loaded' : 'Downloads on first run'}
          warn={!DEMO_MODE && !o.checkpoint.available}
        />
      </dl>

      <section className="space-y-4">
        <h2 className="text-xl font-semibold text-text">How a patch is processed</h2>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {WORKFLOW.map((w, i) => (
            <li key={w.step} className="rounded-xl border border-border-slate bg-surface p-4">
              <p className="flex items-baseline gap-2 text-sm font-semibold text-text">
                <span className="font-mono text-xs text-accent">{i + 1}</span>
                {w.step}
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{w.detail}</p>
            </li>
          ))}
        </ol>
      </section>

      <FrozenDisclaimer />

      <DemoGuide demoScene={o.demo_scene_id} demoPatch={o.demo_patch_id} demoAvailable={o.demo_patch_available} />
    </div>
  )
}

function Stat({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className="rounded-xl border border-border-slate bg-surface p-4">
      <dd className={`font-[family-name:var(--font-display)] text-2xl font-semibold ${warn ? 'text-warning' : 'text-text'}`}>
        {value}
      </dd>
      <dt className="mt-0.5 text-xs text-muted">{label}</dt>
    </div>
  )
}
