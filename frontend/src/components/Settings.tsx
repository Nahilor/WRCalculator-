import type { Champion, Item, OptimizeRequest, Options, Target } from '../api'
import { EnemyTeam } from './EnemyTeam'
import { ItemSelect } from './ItemSelect'

const ENEMY_LABELS: Record<string, string> = {
  'Squishy (ADC / Mage)': 'Squishy enemy',
  'Bruiser / Fighter': 'Bruiser enemy',
  'Frontline Tank': 'Tank enemy',
  'Practice Dummy': 'Practice dummy',
}

export function Settings({ champion, champions, options, items, req, setReq, onRun, running }: {
  champion: Champion
  champions: Champion[]
  options: Options
  items: Item[]
  req: OptimizeRequest
  setReq: (r: OptimizeRequest) => void
  onRun: () => void
  running: boolean
}) {
  const set = <K extends keyof OptimizeRequest>(k: K, v: OptimizeRequest[K]) => setReq({ ...req, [k]: v })
  const defaultGoal = options.goals.find(g => g.id === champion.defaults.goal)?.label ?? champion.defaults.goal
  const custom = req.target !== null
  const target: Target = req.target ?? options.target_presets[req.target_preset ?? 'Practice Dummy']
  const setTarget = (k: keyof Target, v: number) => set('target', { ...target, [k]: v })
  const mode = req.combo ? 'combo' : req.fight_seconds ? 'fight' : 'auto'
  const d = champion.defaults
  const recommended = d.fight_seconds ? `${d.fight_seconds}-second fight` : `combo ${d.combo}`

  return (
    <section className="panel settings">
      <div className="field">
        <label>Goal</label>
        <select value={req.goal ?? ''} onChange={e => set('goal', e.target.value || null)}>
          <option value="">Recommended for {champion.name}: {defaultGoal}</option>
          {options.goals.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
        </select>
        {req.goal === null && <p className="hint">{champion.defaults.reason}</p>}
      </div>

      <div className="field">
        <label>Enemy team <span className="muted">(recommended, up to 5)</span></label>
        <EnemyTeam champions={champions} self={champion.id} value={req.enemies} onChange={v => set('enemies', v)} />
        <p className="hint">
          {req.enemies.length
            ? 'Builds are tested against these champions, and you take their damage: armor, magic resist and toughness now count.'
            : 'Without a team, builds are tested on a single target that does not fight back.'}
        </p>
        {req.enemies.length > 0 && (
          <label className="mini focus">
            Enemies hitting you at once
            <select value={req.focus_count} onChange={e => set('focus_count', Number(e.target.value))}>
              {[1, 2, 3, 4, 5].slice(0, req.enemies.length).map(n => (
                <option key={n} value={n}>{n === 1 ? '1 (the hardest hitter, a duel)' : `${n} (the ${n} hardest hitters)`}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {req.enemies.length === 0 && <div className="field">
        <label>Test target</label>
        <div className="chips">
          {Object.keys(options.target_presets).map(name => (
            <button
              key={name}
              className={`chip ${!custom && req.target_preset === name ? 'on' : ''}`}
              onClick={() => setReq({ ...req, target_preset: name, target: null })}
            >
              {ENEMY_LABELS[name] ?? name}
            </button>
          ))}
          <button className={`chip ${custom ? 'on' : ''}`} onClick={() => set('target', { ...target })}>Custom</button>
        </div>
        <p className="hint">
          {Math.round(target.max_hp)} HP · {Math.round(target.armor)} armor · {Math.round(target.magic_resist)} magic resist
        </p>
        {custom && (
          <div className="grid4">
            {(['max_hp', 'bonus_hp', 'armor', 'magic_resist'] as const).map(k => (
              <label key={k} className="mini">
                {k.replace('_', ' ')}
                <input type="number" min={0} value={target[k]} onChange={e => setTarget(k, Number(e.target.value))} />
              </label>
            ))}
          </div>
        )}
      </div>}

      <div className="field">
        <label>Champion level: <b>{req.level}</b></label>
        <input type="range" min={1} max={15} value={req.level} onChange={e => set('level', Number(e.target.value))} />
      </div>

      <details className="advanced">
        <summary>Advanced options</summary>
        <div className="field">
          <label>How each build is tested</label>
          <div className="chips">
            <button className={`chip ${mode === 'auto' ? 'on' : ''}`} onClick={() => setReq({ ...req, combo: null, fight_seconds: null })}>
              Recommended ({recommended})
            </button>
            <button className={`chip ${mode === 'fight' ? 'on' : ''}`}
              onClick={() => setReq({ ...req, combo: null, fight_seconds: req.fight_seconds ?? 6 })}>
              Timed fight
            </button>
            <button className={`chip ${mode === 'combo' ? 'on' : ''}`}
              onClick={() => setReq({ ...req, fight_seconds: null, combo: req.combo ?? champion.defaults.combo ?? 'Q, W, E, R, AA' })}>
              Scripted combo
            </button>
          </div>
          {mode === 'fight' && (
            <label className="mini">
              Fight length (seconds)
              <input type="number" min={1} max={30} step={0.5} value={req.fight_seconds ?? 6}
                onChange={e => set('fight_seconds', Number(e.target.value) || null)} />
            </label>
          )}
          {mode === 'combo' && (
            <>
              <input value={req.combo ?? ''} onChange={e => set('combo', e.target.value || null)} />
              <p className="hint">Comma-separated, in cast order, e.g. “Q, AA, E, R”.</p>
            </>
          )}
          <p className="hint">A timed fight uses attack speed and cooldowns; a combo casts exactly what you list once.</p>
        </div>
        <div className="row">
          <label className="mini">
            Items
            <select value={req.num_core_items} onChange={e => set('num_core_items', Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="mini check">
            <input type="checkbox" checked={req.include_boots} onChange={e => set('include_boots', e.target.checked)} />
            Include boots
          </label>
          <label className="mini">
            Gold limit
            <input
              type="number"
              min={0}
              step={500}
              placeholder="none"
              value={req.max_gold ?? ''}
              onChange={e => set('max_gold', e.target.value ? Number(e.target.value) : null)}
            />
          </label>
        </div>
        <ItemSelect label="Always include" items={items} value={req.fixed_item_ids}
          onChange={v => set('fixed_item_ids', v)} blocked={req.excluded_item_ids} />
        <ItemSelect label="Never include" items={items} value={req.excluded_item_ids}
          onChange={v => set('excluded_item_ids', v)} blocked={req.fixed_item_ids} />
      </details>

      <button className="run" onClick={onRun} disabled={running}>
        {running ? 'Searching builds…' : `Find best builds for ${champion.name}`}
      </button>
    </section>
  )
}
