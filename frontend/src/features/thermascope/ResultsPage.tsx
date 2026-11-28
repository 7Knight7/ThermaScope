import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { api, artifactUrl, type FrozenResults, type RunManifest } from '@/lib/api'
import { FrozenDisclaimer } from '@/components/thermascope/FrozenDisclaimer'
import { Loader2 } from 'lucide-react'
import { fmtNum, methodLabel, patchNumber, sceneName } from '@/lib/format'
import type { SceneSummary } from '@/lib/api'

export function ResultsPage() {
  const [params] = useSearchParams()
  const [experiment, setExperiment] = useState<'multiscene' | 'physics'>('physics')
  const [role, setRole] = useState<'validation' | 'test_locked'>('test_locked')
  const [frozen, setFrozen] = useState<FrozenResults | null>(null)
  const [runs, setRuns] = useState<RunManifest[]>([])
  const [runId, setRunId] = useState(params.get('run') ?? '')
  const [run, setRun] = useState<RunManifest | null>(null)
  const [loading, setLoading] = useState(true)
  const [sceneList, setSceneList] = useState<SceneSummary[]>([])

  useEffect(() => {
    api.scenes().then(setSceneList)
  }, [])

  useEffect(() => {
    api.history().then((r) => {
      setRuns(r.filter((x) => x.output_root_key === 'ui_runs' || x.run_id?.includes('T')))
      if (!runId) {
        const ui = r.find((x) => x.output_root_key === 'ui_runs' && x.status === 'completed')
        if (ui?.run_id) setRunId(ui.run_id)
      }
    }).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    setLoading(true)
    api.frozenResults(experiment, role).then(setFrozen).finally(() => setLoading(false))
  }, [experiment, role])

  useEffect(() => {
    if (!runId) return
    api
      .run(runId)
      .then((r) => setRun(r.manifest ? { ...r, ...r.manifest } : r))
      .catch(() => setRun(null))
  }, [runId])

  if (loading) return <Loader2 className="mx-auto h-8 w-8 animate-spin text-accent" />

  const chartData =
    frozen?.per_scene.map((s) => ({
      scene: sceneName(sceneList.find((x) => x.scene_id === s.scene_id), s.scene_id),
      bicubic: s.metrics.bicubic?.rmse_kelvin,
      swinir: s.metrics.swinir_pretrained?.rmse_kelvin,
      refined: s.metrics.swinir_consistency_refined?.rmse_kelvin,
    })) ?? []

  const comparison = run?.sr_comparisons?.[0]
  const rootKey = run?.output_root_key ?? 'ui_runs'

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-semibold text-text">Results Lab</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          How far each method's output is from the measured 30 m temperatures. Lower error is better.
        </p>
      </div>

      <FrozenDisclaimer />

      <section className="min-w-0 space-y-4 rounded-xl border border-border-slate bg-surface p-4 shadow-glow sm:p-6">
        <div className="flex flex-wrap gap-3 items-center">
          <h2 className="flex-1 text-xl font-semibold text-text">Reported benchmark</h2>
          {frozen?.locked && (
            <span className="rounded-md bg-warning/10 px-2 py-1 text-[10px] font-semibold uppercase text-warning border border-warning/30">
              Held-out test scenes, never used for tuning
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            className="rounded-lg border border-border-slate bg-midnight px-3 py-1.5 text-xs"
            value={experiment}
            onChange={(e) => setExperiment(e.target.value as 'multiscene' | 'physics')}
          >
            <option value="multiscene">Multiscene baseline</option>
            <option value="physics">Physics refinement</option>
          </select>
          <select
            className="rounded-lg border border-border-slate bg-midnight px-3 py-1.5 text-xs"
            value={role}
            onChange={(e) => setRole(e.target.value as 'validation' | 'test_locked')}
          >
            <option value="validation">Validation (Kerala)</option>
            <option value="test_locked">Locked test (Deccan + Assam)</option>
          </select>
        </div>
        <p className="text-xs text-muted">{frozen?.disclaimer}</p>

        <div className="h-64 w-full sm:h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <XAxis dataKey="scene" tick={{ fill: '#8b9cb3', fontSize: 10 }} />
              <YAxis tick={{ fill: '#8b9cb3', fontSize: 10 }} label={{ value: 'RMSE (K)', angle: -90, position: 'insideLeft', fill: '#8b9cb3' }} />
              <Tooltip
                contentStyle={{ background: '#141c2b', border: '1px solid #243044', borderRadius: 8, fontSize: 12 }}
                formatter={(v) => `${Number(v).toFixed(4)} K`}
              />
              <Legend />
              <Bar dataKey="bicubic" fill="#64748b" name={methodLabel('bicubic')} radius={[3, 3, 0, 0]} />
              <Bar dataKey="swinir" fill="#22d3ee" name={methodLabel('swinir')} radius={[3, 3, 0, 0]} />
              {chartData.some((d) => d.refined != null) && (
                <Bar dataKey="refined" fill="#ed6925" name={methodLabel('refined')} radius={[3, 3, 0, 0]} />
              )}
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-xs">
            <caption className="pb-2 text-left text-muted-dim">Root-mean-square error per scene, in kelvin</caption>
            <thead>
              <tr className="text-left text-muted-dim border-b border-border-slate">
                <th className="py-2 pr-4 font-medium">Scene</th>
                {frozen?.methods.map((m) => (
                  <th key={m} className="py-2 pr-4 text-right font-medium">
                    {methodLabel(m)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {frozen?.per_scene.map((s) => (
                <tr key={s.scene_id} className="border-b border-border-slate/50">
                  <td className="py-2 pr-4 text-text" title={s.scene_id}>
                    {sceneName(sceneList.find((x) => x.scene_id === s.scene_id), s.scene_id)}
                  </td>
                  {frozen.methods.map((m) => (
                    <td key={m} className="py-2 pr-4 text-right font-mono">
                      {s.metrics[m]?.rmse_kelvin?.toFixed(4) ?? '—'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="min-w-0 space-y-4 rounded-xl border border-border-slate bg-surface p-4 shadow-glow sm:p-6">
        <h2 className="text-xl font-semibold text-text">Single patch</h2>
        <label className="block max-w-md text-xs text-muted">
          <span className="mb-1 block">Choose a patch run</span>
          <select
            className="w-full rounded-lg border border-border-slate bg-midnight px-3 py-2 text-sm text-text"
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
          >
            <option value="">Select a run…</option>
            {[...runs]
              .filter((r) => r.status === 'completed' && r.scene_id)
              .sort(
                (a, b) =>
                  (a.scene_id ?? '').localeCompare(b.scene_id ?? '') ||
                  Number(a.patch_id ?? a.patch_ids?.[0]) - Number(b.patch_id ?? b.patch_ids?.[0]),
              )
              .map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {sceneName(sceneList.find((x) => x.scene_id === r.scene_id), r.scene_id)} · Patch{' '}
                  {patchNumber(r.patch_id ?? r.patch_ids?.[0])}
                </option>
              ))}
          </select>
        </label>

        {!run && <p className="text-sm text-muted">Choose a run to see its errors against the 30 m reference.</p>}

        {run && !comparison && (
          <p className="text-sm text-warning">This run has no reference metrics: it was made without an evaluation reference.</p>
        )}

        {comparison && (
          <>
            <p className="text-xs text-muted">{comparison.metrics_note}</p>
            <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-xs">
              <thead>
                <tr className="text-muted-dim border-b border-border-slate">
                  <th className="py-2 text-left font-medium">Method</th>
                  <th className="py-2 text-right font-medium" title="Root-mean-square error, lower is better">RMSE (K)</th>
                  <th className="py-2 text-right font-medium" title="Mean absolute error, lower is better">MAE (K)</th>
                  <th className="py-2 text-right font-medium" title="Peak signal-to-noise ratio, higher is better">PSNR (dB)</th>
                  <th className="py-2 text-right font-medium" title="Structural similarity, higher is better">SSIM</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(comparison.metrics_vs_hr_reference).map(([method, m]) =>
                  m ? (
                    <tr key={method} className="border-b border-border-slate/40">
                      <td className="py-2 text-text">{methodLabel(method)}</td>
                      <td className="py-2 text-right font-mono">{fmtNum(m.rmse_kelvin, 4)}</td>
                      <td className="py-2 text-right font-mono">{fmtNum(m.mae_kelvin, 4)}</td>
                      <td className="py-2 text-right font-mono">{m.psnr === Infinity ? '∞' : fmtNum(m.psnr, 2)}</td>
                      <td className="py-2 text-right font-mono">{fmtNum(m.ssim, 4)}</td>
                    </tr>
                  ) : null
                )}
              </tbody>
            </table>
            </div>
          </>
        )}

        {run?.patches?.[0]?.colorization_outputs?.A_standard_colormap && run.run_id && (
          <img
            className="w-full max-w-sm rounded-lg border border-border-slate"
            src={artifactUrl(
              rootKey,
              rootKey === 'ui_runs'
                ? `${run.run_id}/${run.patches[0].colorization_outputs.A_standard_colormap.replace(/\\/g, '/')}`
                : run.patches[0].colorization_outputs.A_standard_colormap.replace(/\\/g, '/')
            )}
            alt="Run output"
          />
        )}
      </section>
    </div>
  )
}
