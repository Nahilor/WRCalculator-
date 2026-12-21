import type { Build, Item, OptimizeResponse } from '../api'

const signed = (n: number, unit = '') => `${n > 0 ? '+' : ''}${n}${unit}`

const ACTION_LABELS: Record<string, string> = { aa: 'Basic attacks', passive: 'Passive', e_start: 'E' }

function ItemRow({ build, itemsById, big }: { build: Build; itemsById: Map<string, Item>; big?: boolean }) {
  return (
    <div className={`item-row ${big ? 'big' : ''}`}>
      {build.items.map(it => (
        <figure key={it.id} title={`${it.name} · ${it.cost}g`}>
          {itemsById.get(it.id)?.icon ? <img src={itemsById.get(it.id)!.icon!} alt="" /> : <span className="noicon" />}
          {big && <figcaption>{it.name}</figcaption>}
        </figure>
      ))}
    </div>
  )
}

function Split({ s }: { s: Build['damage_split'] }) {
  return (
    <div className="split" aria-label="Damage type split">
      <span className="phys" style={{ flexGrow: s.physical }} />
      <span className="mag" style={{ flexGrow: s.magical }} />
      <span className="true" style={{ flexGrow: s.true }} />
    </div>
  )
}

export function Results({ res, itemsById }: { res: OptimizeResponse; itemsById: Map<string, Item> }) {
  const [top, ...rest] = res.builds
  if (!top) return <section className="panel"><p>No build satisfied the constraints. Try removing a lock or the gold limit.</p></section>
  const maxWhy = Math.max(1, ...res.why_top_build.map(w => Math.abs(w.score_pct)))
  const actions = Object.entries(top.damage_by_action).sort((a, b) => b[1] - a[1])
  const actionTotal = actions.reduce((s, [, v]) => s + v, 0) || 1

  return (
    <div className="results">
      <section className="panel best">
        <header>
          <h2>Best build</h2>
          <span className="muted">{res.goal.label} · {top.total_cost.toLocaleString()} gold</span>
        </header>
        <ItemRow build={top} itemsById={itemsById} big />
        {top.enchantment && <p className="muted">Boots enchantment: {top.enchantment}</p>}
        <div className="stats">
          <div><b>{top.damage.toLocaleString()}</b><span>combo damage</span></div>
          <div><b>{top.dps.toLocaleString()}</b><span>damage / sec</span></div>
          <div><b>{top.average_ehp.toLocaleString()}</b><span>effective HP</span></div>
          <div><b>{top.ability_haste}</b><span>ability haste</span></div>
        </div>
        <Split s={top.damage_split} />
        <p className="legend">
          <i className="phys" /> Physical {Math.round(top.damage_split.physical * 100)}%
          <i className="mag" /> Magic {Math.round(top.damage_split.magical * 100)}%
          <i className="true" /> True {Math.round(top.damage_split.true * 100)}%
        </p>
      </section>

      <section className="panel">
        <h3>Why these items</h3>
        <p className="hint">How much the score drops if each item is removed from the best build.</p>
        <ul className="why">
          {res.why_top_build.map(w => (
            <li key={w.item_id}>
              <span className="name">
                {itemsById.get(w.item_id)?.icon && <img src={itemsById.get(w.item_id)!.icon!} alt="" />}
                {w.item_name}
              </span>
              <span className="bar"><span style={{ width: `${(Math.abs(w.score_pct) / maxWhy) * 100}%` }} /></span>
              <span className="val">
                {signed(w.score_pct, '%')}
                <small>
                  {w.damage_pct ? ` dmg ${signed(w.damage_pct, '%')}` : ''}
                  {w.ehp ? ` · EHP ${signed(w.ehp)}` : ''}
                  {Math.abs(w.heal_shield) >= 1 ? ` · heal/shield ${signed(w.heal_shield)}` : ''}
                </small>
              </span>
            </li>
          ))}
        </ul>
        <h3>Where the damage comes from</h3>
        <ul className="why">
          {actions.map(([k, v]) => (
            <li key={k}>
              <span className="name">{ACTION_LABELS[k] ?? k.toUpperCase()}</span>
              <span className="bar"><span style={{ width: `${(v / actionTotal) * 100}%` }} /></span>
              <span className="val">{Math.round((v / actionTotal) * 100)}%</span>
            </li>
          ))}
        </ul>
      </section>

      {rest.length > 0 && (
        <section className="panel">
          <h3>Alternatives</h3>
          <ul className="alts">
            {rest.map(b => (
              <li key={b.rank}>
                <ItemRow build={b} itemsById={itemsById} />
                <span className="muted">
                  {b.damage.toLocaleString()} dmg · {b.average_ehp.toLocaleString()} EHP · score {Math.round((b.score / top.score) * 100)}% of best
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel notes">
        <h3>Assumptions</h3>
        <ul>
          {res.assumptions.map(a => <li key={a}>{a}</li>)}
          {res.defaults_reason && <li>Why this goal: {res.defaults_reason}</li>}
          <li>Searched {res.evaluated_builds.toLocaleString()} builds in {(res.elapsed_ms / 1000).toFixed(1)} s.</li>
        </ul>
        {res.kit_notes.length > 0 && (
          <details>
            <summary>{res.kit_notes.length} unverified value{res.kit_notes.length > 1 ? 's' : ''} in this champion's data</summary>
            <ul>{res.kit_notes.map(n => <li key={n}>{n}</li>)}</ul>
          </details>
        )}
      </section>
    </div>
  )
}
