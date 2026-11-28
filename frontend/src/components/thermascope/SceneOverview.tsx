import { useEffect, useState } from 'react'
import { api, overviewUrl, type PatchLocation } from '@/lib/api'
import { Loader2 } from 'lucide-react'

type Props = {
  sceneId: string
  patchId: string
}

/** Whole-scene thermal context image with the selected patch outlined. */
export function SceneOverview({ sceneId, patchId }: Props) {
  const [loc, setLoc] = useState<PatchLocation | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [imgLoaded, setImgLoaded] = useState(false)
  const [imgError, setImgError] = useState(false)

  useEffect(() => {
    setLoc(null)
    setError(null)
    api
      .patchLocation(sceneId, patchId)
      .then(setLoc)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [sceneId, patchId])

  useEffect(() => {
    setImgLoaded(false)
    setImgError(false)
  }, [sceneId])

  const pct = (v: number, total: number) => `${(100 * v) / total}%`
  const range = loc?.overview

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-border-slate bg-surface p-4 shadow-glow">
        <div className="relative mx-auto w-full max-w-[640px]">
          {!imgLoaded && !imgError && (
            <div className="flex h-64 items-center justify-center text-sm text-muted">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading scene overview (first time takes a few seconds)…
            </div>
          )}
          {imgError ? (
            <p className="py-12 text-center text-sm text-muted">
              Scene overview is not cached and could not be streamed. Connect to the internet and open this tab again.
            </p>
          ) : (
            <img
              src={overviewUrl(sceneId)}
              alt={`Thermal overview of ${sceneId}`}
              className={`block w-full ${imgLoaded ? '' : 'hidden'}`}
              onLoad={() => setImgLoaded(true)}
              onError={() => setImgError(true)}
            />
          )}
          {imgLoaded && loc && (
            <>
              <div
                className="pointer-events-none absolute border-2 border-cyan-300 shadow-[0_0_0_2px_rgba(0,0,0,0.6)]"
                style={{
                  left: pct(loc.col, loc.full_width),
                  top: pct(loc.row, loc.full_height),
                  width: `max(10px, ${pct(loc.size, loc.full_width)})`,
                  height: `max(10px, ${pct(loc.size, loc.full_height)})`,
                }}
              />
              <span
                className="pointer-events-none absolute rounded bg-black/70 px-1.5 py-0.5 font-mono text-[10px] text-cyan-200"
                style={{
                  left: pct(loc.col, loc.full_width),
                  top: `calc(${pct(loc.row, loc.full_height)} - 20px)`,
                }}
              >
                patch {loc.patch_id}
              </span>
            </>
          )}
        </div>
      </div>
      {error && <p className="text-sm text-error">{error}</p>}
      {loc && (
        <p className="text-xs text-muted">
          Cyan box: patch {loc.patch_id} (256 × 256 pixels ≈ 7.7 × 7.7 km) at row {loc.row}, column {loc.col} of the{' '}
          {loc.full_width} × {loc.full_height} pixel scene.
          {range &&
            ` Colours are stretched to this scene's ${range.vmin_kelvin.toFixed(1)}–${range.vmax_kelvin.toFixed(1)} K range (2–98 %), so they are not comparable with the fixed 295–320 K patch views.`}{' '}
          Context only: the overview is not used by the model or any metric; clouds appear cold.
        </p>
      )}
    </div>
  )
}
