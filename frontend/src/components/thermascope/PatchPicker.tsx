import { useEffect, useMemo, useRef, useState } from 'react'
import { Search } from 'lucide-react'
import { api, DEMO_MODE } from '@/lib/api'
import { fmtInt, patchNumber, toPatchId } from '@/lib/format'
import { cn } from '@/lib/utils'

const PAGE = 200

type Props = {
  sceneId: string
  patchId: string
  /** Total QA-accepted patches in the full scene (shown when the list is a demo subset). */
  sceneTotal?: number
  onSelect: (patchId: string) => void
}

/**
 * Patch list for one scene with number search. Typing "12" matches patches 12, 112, 120…;
 * Enter picks the exact patch if it exists, otherwise the first match.
 */
export function PatchPicker({ sceneId, patchId, sceneTotal, onSelect }: Props) {
  const [ids, setIds] = useState<string[]>([])
  const [total, setTotal] = useState(0)
  const [query, setQuery] = useState('')
  const [error, setError] = useState<string | null>(null)
  // Latest selection/callback without re-fetching when they change.
  const current = useRef({ patchId, onSelect })
  current.current = { patchId, onSelect }

  useEffect(() => {
    if (!sceneId) return
    let alive = true
    setError(null)
    setQuery('')
    api
      .patches(sceneId, 5000, 0)
      .then((r) => {
        if (!alive) return
        setIds(r.patch_ids)
        setTotal(r.total ?? r.patch_ids.length)
        // Keep the selection valid: a new scene (or a demo subset) may not contain the old patch.
        const { patchId: cur, onSelect: select } = current.current
        if (r.patch_ids.length && !r.patch_ids.includes(cur)) select(r.patch_ids[0])
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [sceneId])

  const digits = query.replace(/\D/g, '').replace(/^0+(?=\d)/, '')
  const matches = useMemo(
    () => (digits ? ids.filter((p) => patchNumber(p).includes(digits)) : ids),
    [ids, digits],
  )
  const shown = matches.slice(0, PAGE)

  function submit() {
    const exact = toPatchId(query)
    if (exact && ids.includes(exact)) onSelect(exact)
    else if (matches[0]) onSelect(matches[0])
  }

  const subset = DEMO_MODE && sceneTotal && sceneTotal > total

  return (
    <div className="space-y-2">
      <label className="relative block">
        <span className="sr-only">Find a patch by number</span>
        <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-dim" />
        <input
          inputMode="numeric"
          className="w-full rounded-lg border border-border-slate bg-midnight py-2 pl-9 pr-3 text-sm text-text placeholder:text-muted-dim"
          placeholder="Find patch number, e.g. 12"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
        />
      </label>

      {error ? (
        <p className="text-xs text-error">Couldn't load patches for this scene. {error}</p>
      ) : (
        <div
          role="listbox"
          aria-label="Patches"
          className="grid max-h-44 grid-cols-4 gap-1 overflow-y-auto rounded-lg border border-border-slate bg-midnight p-1.5 sm:grid-cols-5 xl:grid-cols-4"
        >
          {shown.map((p) => (
            <button
              key={p}
              type="button"
              role="option"
              aria-selected={p === patchId}
              title={`Patch ${p}`}
              onClick={() => onSelect(p)}
              className={cn(
                'rounded-md py-1.5 text-center font-mono text-xs transition-colors',
                p === patchId ? 'bg-accent text-midnight font-medium' : 'text-muted hover:bg-surface-elevated hover:text-text',
              )}
            >
              {patchNumber(p)}
            </button>
          ))}
          {!shown.length && ids.length > 0 && (
            <p className="col-span-full px-2 py-3 text-xs text-muted">No patch number contains “{digits}”.</p>
          )}
        </div>
      )}

      <p className="text-[11px] leading-snug text-muted-dim">
        {digits
          ? `${fmtInt(matches.length)} match${matches.length === 1 ? '' : 'es'}${matches.length > PAGE ? `, first ${PAGE} shown` : ''}`
          : subset
            ? `${fmtInt(total)} of ${fmtInt(sceneTotal)} patches included in this demo`
            : `${fmtInt(total)} patches${total > PAGE ? `, first ${PAGE} shown; search to find others` : ''}`}
      </p>
    </div>
  )
}
