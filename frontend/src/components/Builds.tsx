import { useEffect, useState } from 'react'
import { api } from '../api'
import type { EvaluateResponse, Item, OptimizeRequest, PlayerBuilds } from '../api'
import { ItemSelect } from './ItemSelect'
import { Delta } from './Results'

type Draft = { label: string; items: string[] }

/** Builds players use (community guides) and a calculator: score any builds against the current fight (D-030). */
export function Builds({ req, items, itemsById }: { req: OptimizeRequest; items: Item[]; itemsById: Map<string, Item> }) {
  const [guide, setGuide] = useState<PlayerBuilds | null>(null)
  const [drafts, setDrafts] = useState<Draft[]>([])
  const [result, setResult] = useState<EvaluateResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.playerBuilds(req.champion_id).then(g => {
      setGuide(g)
      setDrafts(g.builds.map(b => ({ label: b.name, items: b.final })))
    }).catch(() => setGuide({ builds: [] }))
  }, [req.champion_id])

  const usable = drafts.filter(d => d.items.length > 0 && d.items.every(i => itemsById.has(i)))
  const compare = async () => {
    setBusy(true)
    setError(null)
    try {
      setResult(await api.evaluate(req, usable))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const setItems = (n: number, ids: string[]) => {
    setDrafts(ds => ds.map((d, i) => (i === n ? { ...d, items: ids.slice(0, 7) } : d)))
    setResult(null)
  }
  const pool = items.filter(i => i.is_boots || i.is_enchantment || i.cost >= 2000)

  return (
    <section className="panel builds">
      <header className="builds-head">
        <h2>Builds to compare</h2>
        <span className="muted">
          {guide?.builds.length
            ? <>From the <a href={guide.url} target="_blank" rel="noreferrer">WildRiftFire guide</a> by {guide.author}, patch {guide.patch} (saved {guide.fetched}). What a guide author recommends, not win rates.</>
            : 'No saved player builds for this champion yet. Add your own.'}
        </span>
      </header>
      {drafts.map((d, n) => (
        <div key={n} className="draft">
          <input className="draft-name" value={d.label} aria-label="Build name"
                 onChange={e => setDrafts(ds => ds.map((x, i) => (i === n ? { ...x, label: e.target.value } : x)))} />
          <ItemSelect label="" items={pool} value={d.items} onChange={ids => setItems(n, ids)} blocked={[]} />
          <button className="link" onClick={() => { setDrafts(ds => ds.filter((_, i) => i !== n)); setResult(null) }}>remove</button>
          {guide?.builds.find(b => b.name === d.label)?.situational.map(s => (
            <span key={s.when} className="muted situational">
              {s.when}: {itemsById.get(s.replace)?.name} → {itemsById.get(s.with)?.name}
            </span>
          ))}
        </div>
      ))}
      <div className="builds-actions">
        {drafts.length < 6 && <button onClick={() => setDrafts(ds => [...ds, { label: `My build ${ds.length + 1}`, items: [] }])}>+ Add a build</button>}
        <button className="primary" disabled={busy || usable.length === 0} onClick={compare}>
          {busy ? 'Scoring…' : `Score ${usable.length === 1 ? 'this build' : `these ${usable.length} builds`} against your fight`}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {result && result.champion_id === req.champion_id && (
        <div className="eval">
          <table>
            <thead><tr><th>Build</th><th>Damage</th><th>Toughness</th><th>Alive</th><th>vs best of these</th></tr></thead>
            <tbody>
              {result.builds.map(b => (
                <tr key={b.label}>
                  <td>{b.label}{b.items.some(i => !i.simulated) && <span className="badge" title={`Only stats count for: ${b.items.filter(i => !i.simulated).map(i => i.name).join(', ')}`}>passive not simulated</span>}</td>
                  <td>{b.damage.toLocaleString()}</td>
                  <td>{b.average_ehp.toLocaleString()}</td>
                  <td>{b.alive_fraction === null ? '—' : `${Math.round(100 * b.alive_fraction)}%`}</td>
                  <td>{b.score === Math.max(...result.builds.map(x => x.score))
                    ? <span className="muted">best of these</span>
                    : <Delta v={b.vs_best} utility={result.goal.id === 'enchanter_utility'} />}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {result.swaps && result.swaps.length > 0 && (
            <>
              <h3>Best single swap for each item of “{result.builds[0].label}”</h3>
              <ul className="swaps">
                {result.swaps.map(s => (
                  <li key={s.replace.id}>
                    {s.replace.name} → <b>{s.with.name}</b>{' '}
                    <span className={s.score_change_pct > 0 ? 'up' : 'down'}>{s.score_change_pct > 0 ? '+' : ''}{s.score_change_pct}% score</span>{' '}
                    <Delta v={s.vs_current} utility={result.goal.id === 'enchanter_utility'} />
                  </li>
                ))}
              </ul>
            </>
          )}
          <ul className="assumptions muted">{result.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
        </div>
      )}
    </section>
  )
}
