import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, DEMO_MODE, type RunManifest } from '@/lib/api'
import { useAsyncData } from '@/hooks/useAsyncData'
import { useScenes } from '@/hooks/useScenes'
import { fmtDuration, patchNumber, runDate, sceneName } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Loader2 } from 'lucide-react'

type Run = RunManifest & { refinement_beta?: number }

function runPatch(r: Run) {
  return r.patch_id ?? r.patch_ids?.[0] ?? r.patches?.[0]?.patch_id
}
function runScene(r: Run) {
  return r.scene_id ?? r.patches?.[0]?.scene_id
}

export function HistoryPage() {
  const { data, loading, error } = useAsyncData(() => api.history(), [])
  const scenes = useScenes()
  const [sceneFilter, setSceneFilter] = useState('all')

  const runs = useMemo(() => (data ?? []) as Run[], [data])
  const single = runs.filter((r) => r.output_root_key === 'ui_runs' || !r.output_root_key)
  const batches = runs.filter((r) => r.output_root_key && r.output_root_key !== 'ui_runs')

  const groups = useMemo(() => {
    const by = new Map<string, Run[]>()
    for (const r of single) {
      const sid = runScene(r) ?? 'unknown'
      if (sceneFilter !== 'all' && sid !== sceneFilter) continue
      by.set(sid, [...(by.get(sid) ?? []), r])
    }
    for (const list of by.values()) list.sort((a, b) => Number(runPatch(a)) - Number(runPatch(b)))
    // Scene order follows the scene list.
    const order = scenes.map((s) => s.scene_id)
    const rank = (id: string) => (order.includes(id) ? order.indexOf(id) : order.length)
    return [...by.entries()].sort(([a], [b]) => rank(a) - rank(b))
  }, [single, sceneFilter, scenes])

  if (loading) return <Loader2 className="mx-auto h-8 w-8 animate-spin text-accent" />
  if (error) return <p className="text-sm text-error">Couldn't load the run history: {error}</p>

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <h1 className="text-3xl font-semibold text-text">Experiment History</h1>
          <p className="mt-1 text-sm text-muted">
            {single.length} patch run{single.length === 1 ? '' : 's'}
            {DEMO_MODE ? ' saved for this demo' : ' recorded on this machine'}, each with its full outputs and metrics.
          </p>
        </div>
        <label className="text-xs text-muted">
          <span className="mr-2">Scene</span>
          <select
            className="rounded-lg border border-border-slate bg-midnight px-3 py-2 text-sm text-text"
            value={sceneFilter}
            onChange={(e) => setSceneFilter(e.target.value)}
          >
            <option value="all">All scenes</option>
            {scenes.map((s) => (
              <option key={s.scene_id} value={s.scene_id}>
                {sceneName(s)}
              </option>
            ))}
          </select>
        </label>
      </header>

      {!single.length && (
        <div className="rounded-xl border border-dashed border-border-slate p-10 text-center">
          <p className="text-sm text-muted">No patch has been run yet.</p>
          <Link to="/studio" className="mt-3 inline-block text-sm font-medium text-accent hover:underline">
            Run your first patch in the Processing Studio
          </Link>
        </div>
      )}

      {groups.map(([sid, list]) => (
        <section key={sid} className="rounded-xl border border-border-slate bg-surface shadow-glow">
          <h2 className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border-slate px-4 py-3 text-base font-semibold text-text sm:px-5">
            {sid === 'unknown' ? 'Runs with no recorded patch' : sceneName(scenes.find((s) => s.scene_id === sid), sid)}
            <span className="font-sans text-xs font-normal text-muted-dim">
              {list.length} run{list.length === 1 ? '' : 's'}
            </span>
          </h2>
          <ul className="divide-y divide-border-slate/60">
            {list.map((r) => {
              const pid = runPatch(r)
              const failed = r.status === 'failed'
              const q = `scene=${encodeURIComponent(sid)}&patch=${encodeURIComponent(pid ?? '')}`
              return (
                <li key={r.run_id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-5">
                  <p className="w-24 text-sm text-text">
                    Patch <span className="font-mono">{patchNumber(pid)}</span>
                  </p>
                  <p className={cn('w-20 text-xs', failed ? 'text-error' : 'text-success')}>
                    {failed ? 'Failed' : r.status === 'completed' ? 'Completed' : r.status}
                  </p>
                  <p className="w-20 text-xs text-muted">{fmtDuration(r.runtime_s)}</p>
                  <p className="min-w-0 flex-1 truncate text-xs text-muted-dim" title={r.run_id}>
                    {runDate(r.run_id) ?? r.run_id}
                  </p>
                  {!failed && (
                    <nav className="flex gap-4 text-xs">
                      <Link to={`/studio?${q}`} className="text-accent hover:underline">Stages</Link>
                      <Link to={`/results?run=${encodeURIComponent(r.run_id)}`} className="text-accent hover:underline">Metrics</Link>
                      <Link to={`/colorization?run=${encodeURIComponent(r.run_id)}`} className="text-accent hover:underline">Colours</Link>
                    </nav>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      ))}

      {batches.length > 0 && sceneFilter === 'all' && (
        <section className="space-y-2">
          <h2 className="text-base font-semibold text-text">Earlier batch runs</h2>
          <p className="text-xs text-muted">Multi-patch runs from the original experiments.</p>
          <ul className="divide-y divide-border-slate/60 rounded-xl border border-border-slate bg-surface">
            {batches.map((r) => (
              <li key={r.run_id} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-4 py-3 text-xs sm:px-5">
                <span className="flex-1 font-mono text-sm text-text">{r.run_id}</span>
                <span className="text-muted">{r.patches?.length ?? r.patch_ids?.length ?? '—'} patches</span>
                <span className="text-muted">β = {r.refinement_beta ?? '—'}</span>
                <Link to={`/colorization?run=${encodeURIComponent(r.run_id)}`} className="text-accent hover:underline">Colours</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
