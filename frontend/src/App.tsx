import { useEffect, useMemo, useState } from 'react'
import { api } from './api'
import type { Champion, Item, OptimizeRequest, OptimizeResponse, Options } from './api'
import { ChampionPicker } from './components/ChampionPicker'
import { Builds } from './components/Builds'
import { Results } from './components/Results'
import { Settings } from './components/Settings'

const baseRequest = (championId: string): OptimizeRequest => ({
  champion_id: championId,
  level: 15,
  goal: null,
  target_preset: 'Practice Dummy',
  target: null,
  combo: null,
  fight_seconds: null,
  num_core_items: 5,
  include_boots: true,
  fixed_item_ids: [],
  excluded_item_ids: [],
  max_gold: null,
  top_k: 5,
  enemies: [],
  focus_count: 1,
})

export default function App() {
  const [champions, setChampions] = useState<Champion[]>([])
  const [items, setItems] = useState<Item[]>([])
  const [options, setOptions] = useState<Options | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [req, setReq] = useState<OptimizeRequest | null>(null)
  const [result, setResult] = useState<OptimizeResponse | null>(null)
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.champions(), api.items(), api.options()])
      .then(([c, i, o]) => { setChampions(c); setItems(i); setOptions(o) })
      .catch(e => setLoadError(String(e.message ?? e)))
  }, [])

  const itemsById = useMemo(() => new Map(items.map(i => [i.id, i])), [items])
  const champion = champions.find(c => c.id === req?.champion_id) ?? null

  const select = (id: string) => {
    setReq(prev => ({ ...baseRequest(id), target_preset: prev?.target_preset ?? 'Practice Dummy', target: prev?.target ?? null, level: prev?.level ?? 15, enemies: (prev?.enemies ?? []).filter(e => e !== id), focus_count: prev?.focus_count ?? 1 }))
    setResult(null)
    setRunError(null)
  }

  const run = async () => {
    if (!req) return
    setRunning(true)
    setRunError(null)
    try {
      setResult(await api.optimize(req))
    } catch (e) {
      setRunError(e instanceof Error ? e.message : String(e))
    } finally {
      setRunning(false)
    }
  }

  if (loadError) {
    return (
      <main className="center">
        <h1>Can't reach the optimizer</h1>
        <p className="muted">{loadError}</p>
        <p>Start the API with <code>uv run uvicorn wr_damage_lab.api:app --port 8000</code>, then reload.</p>
      </main>
    )
  }

  return (
    <div className="app">
      <header className="top">
        <h1>Wild Rift Build Optimizer</h1>
        {champion && (
          <div className="current">
            {champion.icon && <img src={champion.icon} alt="" />}
            <div><b>{champion.name}</b><span className="muted">{champion.archetype}</span></div>
          </div>
        )}
      </header>
      <div className="layout">
        <ChampionPicker champions={champions} selected={req?.champion_id ?? null} onSelect={select} />
        <div className="main">
          {!champion || !options || !req ? (
            <section className="panel empty">
              <h2>Pick a champion to start</h2>
              <p className="muted">The optimizer searches item combinations and shows the best builds, and why each item made the cut.</p>
            </section>
          ) : (
            <>
              <Settings champion={champion} champions={champions} options={options} items={items} req={req} setReq={setReq} onRun={run} running={running} />
              <Builds key={champion.id} req={req} items={items} itemsById={itemsById} />
              {runError && <section className="panel error">{runError}</section>}
              {running && !result && <section className="panel loading">Searching thousands of builds…</section>}
              {result && result.champion_id === champion.id && <Results res={result} itemsById={itemsById} champions={champions} />}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
