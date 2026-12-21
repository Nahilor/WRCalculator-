import type { Build, Champion, Item, OptimizeResponse, VsBest } from '../api'

const signed = (n: number, unit = '') => `${n > 0 ? '+' : ''}${n}${unit}`

/** Real differences from the best build; the score itself is only for ranking. */
export function Delta({ v, utility }: { v: VsBest; utility: boolean }) {
  const parts: [string, number][] = [['damage', v.damage_pct], ['toughness', v.ehp_pct]]
  if (utility && v.utility_pct !== undefined) parts.unshift(['heal/shield', v.utility_pct])
  const shown = parts.filter(([, n]) => Math.abs(n) >= 0.5)
  return (
    <span className="delta">
      {v.close_call && <span className="badge tie" title="Within 3% of the best: small model errors can swap the order">close call</span>}
      {shown.length === 0 ? <span className="muted">same as best</span> : shown.map(([k, n]) => (
        <span key={k} className={n > 0 ? 'up' : 'down'}>{signed(n, '%')} {k}</span>
      ))}
    </span>
  )
}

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

export function Results({ res, itemsById, champions }: { res: OptimizeResponse; itemsById: Map<string, Item>; champions: Champion[] }) {
  const [top, ...rest] = res.builds
  if (!top) return <section className="panel"><p>No build satisfied the constraints. Try removing a lock or the gold limit.</p></section>
  const maxWhy = Math.max(1, ...res.why_top_build.map(w => Math.abs(w.score_pct)))
  const actions = Object.entries(top.damage_by_action).sort((a, b) => b[1] - a[1])
  const actionTotal = actions.reduce((s, [, v]) => s + v, 0) || 1
  const utility = res.goal.id === 'enchanter_utility'
  const champIcon = new Map(champions.map(c => [c.id, c.icon]))
  const bestBoot = top.items.find(i => itemsById.get(i.id)?.is_boots)?.id
  const boots = res.boot_options.filter(b => b.id !== bestBoot)
  const closeBoots = boots.filter(b => b.vs_best.close_call)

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
          <div><b>{top.damage.toLocaleString()}</b><span>{res.fight_seconds ? `damage in ${res.fight_seconds}s` : 'combo damage'}</span></div>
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
        {top.alive_fraction !== null && top.alive_fraction < 1 && (
          <p className="hint">This build survives about {Math.round(top.alive_fraction * 100)}% of the fight against the enemy team's damage.</p>
        )}
      </section>

      {res.enemies && (
        <section className="panel">
          <h3>Enemy team</h3>
          <div className="enemy-row">
            {res.enemies.champions.map(e => (
              <figure key={e.id} className={e.focusing ? 'focusing' : ''}
                title={`${e.max_hp} HP · ${e.armor} armor · ${e.magic_resist} MR · ~${e.dps} damage/s (estimated)${e.focusing ? ' · hitting you' : ''}`}>
                {champIcon.get(e.id) ? <img src={champIcon.get(e.id)!} alt="" /> : <span className="noicon" />}
                <figcaption>{e.name}<small>{e.damage}</small></figcaption>
              </figure>
            ))}
          </div>
          <p className="hint">
            {res.enemies.focus.join(' and ')} {res.enemies.focus.length > 1 ? 'hit' : 'hits'} you: about {res.enemies.incoming_dps.toLocaleString()} damage per second,{' '}
            {Math.round(res.enemies.physical_share * 100)}% physical / {100 - Math.round(res.enemies.physical_share * 100)}% magic.
            {res.enemies.healers.length > 0 && ` Healing: ${res.enemies.healers.join(', ')}.`}
            {res.enemies.shielders.length > 0 && ` Shields: ${res.enemies.shielders.join(', ')}.`}
          </p>
        </section>
      )}

      {boots.length > 0 && (
        <section className="panel">
          <h3>Boots</h3>
          <p className="hint">
            {itemsById.get(bestBoot ?? '')?.name ?? 'The chosen boots'} came out on top with the rest of the build unchanged.
            {closeBoots.length > 0
              ? ` ${closeBoots.map(b => b.name).join(', ')} ${closeBoots.length > 1 ? 'are' : 'is'} a close call: pick by preference.`
              : ' No other boots came within 3%.'}
          </p>
          <ul className="alts">
            {boots.slice(0, 5).map(b => (
              <li key={b.id} className="boot">
                <span className="name">
                  {itemsById.get(b.id)?.icon ? <img src={itemsById.get(b.id)!.icon!} alt="" /> : <span className="noicon" />}
                  {b.name}
                </span>
                <Delta v={b.vs_best} utility={utility} />
              </li>
            ))}
          </ul>
          {boots.length > 5 && (
            <details>
              <summary className="muted">All {boots.length + 1} boots</summary>
              <ul className="alts">
                {boots.slice(5).map(b => (
                  <li key={b.id} className="boot">
                    <span className="name">{b.name}</span>
                    <Delta v={b.vs_best} utility={utility} />
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}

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
                <Delta v={b.vs_best} utility={utility} />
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
