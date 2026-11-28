import { useEffect, useState } from 'react'
import { api, DEMO_MODE, loadDemoIndex, type SceneSummary } from '@/lib/api'

let cache: Promise<SceneSummary[]> | null = null

/** In the hosted demo, a scene's patch count is the number of patches included in the demo. */
async function loadScenes(): Promise<SceneSummary[]> {
  const scenes = await api.scenes()
  if (!DEMO_MODE) return scenes
  const { runs } = await loadDemoIndex()
  const counts = new Map<string, number>()
  for (const key of Object.keys(runs)) {
    const sid = key.split('|')[0]
    counts.set(sid, (counts.get(sid) ?? 0) + 1)
  }
  return scenes.map((s) => ({ ...s, patches_after_qa: counts.get(s.scene_id) ?? 0 }))
}

/** Scene list, fetched once per page load and shared by every component that needs names. */
export function useScenes(): SceneSummary[] {
  const [scenes, setScenes] = useState<SceneSummary[]>([])
  useEffect(() => {
    let alive = true
    cache ??= loadScenes().catch((e) => {
      cache = null
      throw e
    })
    cache.then((s) => alive && setScenes(s)).catch(() => {})
    return () => {
      alive = false
    }
  }, [])
  return scenes
}
