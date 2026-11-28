import { Link, useLocation } from 'react-router-dom'
import { HelpCircle, Menu } from 'lucide-react'
import { useHealth } from '@/hooks/useHealth'
import { useScenes } from '@/hooks/useScenes'
import { COLORIZATION_VERSION, DEMO_MODE } from '@/lib/api'
import { useSelection } from '@/context/SelectionContext'
import { useShell } from '@/components/layout/AppLayout'
import { BrandMark } from '@/components/layout/Sidebar'
import { patchNumber, sceneName } from '@/lib/format'

const TITLES: Record<string, string> = {
  '/': 'Command Center',
  '/explorer': 'Scene Explorer',
  '/studio': 'Processing Studio',
  '/run': 'Processing Studio',
  '/results': 'Results Lab',
  '/colorization': 'Colorization Studio',
  '/history': 'Experiment History',
  '/about': 'Research & About',
}

export function TopBar() {
  const { pathname } = useLocation()
  const title = TITLES[pathname] ?? 'ThermaScope'
  const { health, connected, error } = useHealth()
  const { sceneId, patchId } = useSelection()
  const { setDrawerOpen } = useShell()
  const scenes = useScenes()
  const scene = scenes.find((s) => s.scene_id === sceneId)

  const status = DEMO_MODE
    ? { dot: 'bg-thermal', label: 'Precomputed demo', title: health?.data_source_note }
    : connected
      ? {
          dot: 'bg-success',
          label: health?.data_source === 'stream' ? 'Live · streamed data' : 'Live · local data',
          title: health?.data_source_note,
        }
      : { dot: 'bg-error', label: 'Backend offline', title: error ?? 'Start it with: py -m backend' }

  return (
    <header className="sticky top-0 z-30 border-b border-border-slate bg-charcoal/95 backdrop-blur-md">
      <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
        <button
          type="button"
          onClick={() => setDrawerOpen(true)}
          className="-ml-1 rounded-md p-2 text-muted hover:bg-surface-elevated hover:text-text lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <BrandMark className="h-7 w-7 shrink-0 lg:hidden" />
        <h1 className="min-w-0 flex-1 truncate text-base font-semibold text-text">{title}</h1>

        {sceneId && patchId && (
          <p
            className="hidden min-w-0 truncate text-xs text-muted md:block"
            title={`${sceneId} · patch ${patchId}`}
          >
            <span className="text-text">{sceneName(scene, sceneId)}</span>
            <span className="text-muted-dim"> · </span>
            Patch <span className="font-mono text-text">{patchNumber(patchId)}</span>
          </p>
        )}

        <div className="flex shrink-0 items-center gap-3 text-xs">
          <span className="flex items-center gap-2 text-muted" title={status.title}>
            <span className={`h-2 w-2 rounded-full ${status.dot}`} />
            <span className="hidden sm:inline">{status.label}</span>
          </span>
          {!DEMO_MODE && health && health.colorization_version !== COLORIZATION_VERSION && (
            <span
              className="rounded-md bg-warning/15 px-2 py-0.5 text-[11px] font-medium text-warning"
              title="The backend is running older code than this page. Stop it and start it again (py -m backend)."
            >
              Restart backend
            </span>
          )}
          {health?.inference_busy && (
            <span className="rounded-md bg-accent/10 px-2 py-0.5 text-[11px] font-medium text-accent">Running a job</span>
          )}
          <Link to="/about" className="text-muted transition-colors hover:text-accent" aria-label="About ThermaScope">
            <HelpCircle className="h-4 w-4" />
          </Link>
        </div>
      </div>
      {/* Kelvin scale: the colormap every temperature image on this site uses. */}
      <div className="bg-kelvin h-[3px] w-full" title="Inferno colormap, 295 K → 320 K" aria-hidden />
    </header>
  )
}
