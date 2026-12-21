import type { Champion, Item, OptimizeRequest, Options, Target } from '../api'
import { ItemSelect } from './ItemSelect'

const ENEMY_LABELS: Record<string, string> = {
  'Squishy (ADC / Mage)': 'Squishy enemy',
  'Bruiser / Fighter': 'Bruiser enemy',
  'Frontline Tank': 'Tank enemy',
  'Practice Dummy': 'Practice dummy',
}

export function Settings({ champion, options, items, req, setReq, onRun, running }: {
  champion: Champion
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
        <label>Enemy you are building against</label>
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
      </div>

      <div className="field">
        <label>Champion level: <b>{req.level}</b></label>
        <input type="range" min={1} max={15} value={req.level} onChange={e => set('level', Number(e.target.value))} />
      </div>

      <details className="advanced">
        <summary>Advanced options</summary>
        <div className="field">
          <label>Ability combo</label>
          <input
            value={req.combo ?? ''}
            placeholder={`Recommended: ${champion.defaults.combo}`}
            onChange={e => set('combo', e.target.value || null)}
          />
          <p className="hint">Comma-separated, e.g. “Q, AA, E, R”. Leave empty for the recommended combo.</p>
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
