import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard,
  Map,
  Cpu,
  Columns3,
  Palette,
  History,
  BookOpen,
  PanelLeftClose,
  PanelLeft,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useShell } from '@/components/layout/AppLayout'
import { DEMO_MODE } from '@/lib/api'

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Command Center', end: true },
  { to: '/explorer', icon: Map, label: 'Scene Explorer' },
  { to: '/studio', icon: Cpu, label: 'Processing Studio' },
  { to: '/results', icon: Columns3, label: 'Results Lab' },
  { to: '/colorization', icon: Palette, label: 'Colorization Studio' },
  { to: '/history', icon: History, label: 'Experiment History' },
  { to: '/about', icon: BookOpen, label: 'Research & About' },
]

/** Brand mark: a Landsat-style scan swath filled with the Kelvin ramp. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ts-kelvin" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#320a5e" />
          <stop offset="0.45" stopColor="#bc3754" />
          <stop offset="0.75" stopColor="#ed6925" />
          <stop offset="1" stopColor="#fcffa4" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="8" fill="#0f1623" stroke="#243044" />
      <path d="M7 24 L13 8 L25 8 L19 24 Z" fill="url(#ts-kelvin)" />
      <path d="M10 18h11M12 13h11" stroke="#070b14" strokeWidth="1.2" opacity="0.55" />
    </svg>
  )
}

export function Sidebar() {
  const { collapsed, toggleCollapsed, drawerOpen, setDrawerOpen } = useShell()
  // In the mobile drawer the sidebar is always shown expanded.
  const compact = collapsed && !drawerOpen

  return (
    <aside
      aria-label="Main navigation"
      className={cn(
        'fixed left-0 top-0 z-50 flex h-dvh w-[264px] flex-col border-r border-border-slate bg-charcoal',
        'transition-[transform,width] duration-200',
        drawerOpen ? 'translate-x-0' : '-translate-x-full',
        'lg:translate-x-0',
        collapsed ? 'lg:w-[72px]' : 'lg:w-[248px]',
      )}
    >
      <div className={cn('flex items-center gap-3 border-b border-border-slate px-4 py-4', compact && 'lg:justify-center lg:px-2')}>
        <BrandMark className="h-9 w-9 shrink-0" />
        <div className={cn('min-w-0 flex-1', compact && 'lg:hidden')}>
          <p className="font-[family-name:var(--font-display)] text-[15px] font-semibold leading-tight text-text">
            ThermaScope
          </p>
          <p className="text-[11px] leading-tight text-muted">Thermal super-resolution studio</p>
        </div>
        <button
          type="button"
          onClick={() => setDrawerOpen(false)}
          className="rounded-md p-1.5 text-muted hover:bg-surface-elevated hover:text-text lg:hidden"
          aria-label="Close menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {navItems.map(({ to, icon: Icon, label, end }) => (
          <NavLink key={to} to={to} end={end} title={compact ? label : undefined} className="block rounded-lg">
            {({ isActive }) => (
              <div
                className={cn(
                  'relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors',
                  compact && 'lg:justify-center lg:px-0',
                  isActive ? 'bg-accent/10 text-accent' : 'text-muted hover:bg-surface-elevated hover:text-text',
                )}
              >
                {isActive && <span className="bg-kelvin absolute left-0 top-2 bottom-2 w-[3px] rounded-full" aria-hidden />}
                <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                <span className={cn('truncate', compact && 'lg:hidden')}>{label}</span>
              </div>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-border-slate p-2">
        <button
          type="button"
          onClick={toggleCollapsed}
          className="hidden w-full items-center justify-center gap-2 rounded-lg py-2 text-xs text-muted hover:bg-surface-elevated hover:text-text lg:flex"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <PanelLeft className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          {!collapsed && 'Collapse'}
        </button>
        <p className={cn('px-2 pb-1 pt-1 text-[11px] text-muted-dim', compact && 'lg:hidden')}>
          {DEMO_MODE ? 'Hosted demo, precomputed on CPU' : 'Runs locally on CPU'}
        </p>
      </div>
    </aside>
  )
}
