import { Outlet, useLocation } from 'react-router-dom'
import { createContext, useContext, useEffect, useState } from 'react'
import { Sidebar } from '@/components/layout/Sidebar'
import { TopBar } from '@/components/layout/TopBar'
import { SelectionProvider } from '@/context/SelectionContext'
import { DEMO_MODE } from '@/lib/api'
import { cn } from '@/lib/utils'

type Shell = {
  collapsed: boolean
  toggleCollapsed: () => void
  drawerOpen: boolean
  setDrawerOpen: (open: boolean) => void
}

const ShellContext = createContext<Shell | null>(null)

// eslint-disable-next-line react-refresh/only-export-components
export function useShell() {
  const ctx = useContext(ShellContext)
  if (!ctx) throw new Error('useShell requires AppLayout')
  return ctx
}

function readCollapsed() {
  try {
    return localStorage.getItem('ts-sidebar') === 'collapsed'
  } catch {
    return false
  }
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    try {
      localStorage.setItem('ts-sidebar', collapsed ? 'collapsed' : 'expanded')
    } catch {
      /* storage unavailable: keep in-memory state */
    }
  }, [collapsed])

  // Close the mobile drawer after navigating.
  useEffect(() => setDrawerOpen(false), [pathname])

  // Escape closes the drawer.
  useEffect(() => {
    if (!drawerOpen) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setDrawerOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [drawerOpen])

  return (
    <ShellContext.Provider
      value={{ collapsed, toggleCollapsed: () => setCollapsed((c) => !c), drawerOpen, setDrawerOpen }}
    >
      <SelectionProvider>
        <div className="min-h-screen bg-midnight grid-scientific">
          <Sidebar />
          {drawerOpen && (
            <button
              type="button"
              aria-label="Close menu"
              className="fixed inset-0 z-40 bg-midnight/70 backdrop-blur-sm lg:hidden"
              onClick={() => setDrawerOpen(false)}
            />
          )}
          <div
            className={cn(
              'flex min-h-screen min-w-0 flex-col transition-[padding] duration-200',
              collapsed ? 'lg:pl-[72px]' : 'lg:pl-[248px]',
            )}
          >
            <TopBar />
            {DEMO_MODE && (
              <p className="border-b border-accent/15 bg-accent/5 px-4 py-2 text-xs leading-relaxed text-muted sm:px-6">
                <span className="font-semibold text-accent">Hosted demo.</span> Every image and number here came from
                the real ThermaScope pipeline, run ahead of time on the first 20 patches of each of the 7 scenes.
                Running a patch replays its saved result; no server is involved.
              </p>
            )}
            <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
              <Outlet />
            </main>
          </div>
        </div>
      </SelectionProvider>
    </ShellContext.Provider>
  )
}
