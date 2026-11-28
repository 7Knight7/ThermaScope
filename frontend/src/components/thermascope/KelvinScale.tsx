/** Colorbar for the pipeline's fixed temperature scale (inferno, 295–320 K). */
export function KelvinScale({ min = 295, max = 320, step = 5 }: { min?: number; max?: number; step?: number }) {
  const ticks: number[] = []
  for (let t = min; t <= max; t += step) ticks.push(t)
  return (
    <figure className="w-full" aria-label={`Colour scale from ${min} to ${max} kelvin`}>
      <div className="bg-kelvin h-2.5 w-full rounded-full ring-1 ring-white/5" />
      <div className="relative mt-1.5 h-4 font-mono text-[11px] text-muted">
        {ticks.map((t) => (
          <span
            key={t}
            className="absolute -translate-x-1/2 first:translate-x-0 last:-translate-x-full"
            style={{ left: `${((t - min) / (max - min)) * 100}%` }}
          >
            {t}
          </span>
        ))}
      </div>
      <figcaption className="mt-1 text-[11px] text-muted-dim">
        Surface temperature, kelvin ({min - 273}–{max - 273} °C)
      </figcaption>
    </figure>
  )
}
