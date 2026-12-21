import { useState } from 'react'
import type { Champion } from '../api'

/** Pick up to five enemy champions. */
export function EnemyTeam({ champions, self, value, onChange }: {
  champions: Champion[]
  self: string
  value: string[]
  onChange: (ids: string[]) => void
}) {
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const byId = new Map(champions.map(c => [c.id, c]))
  const matches = q && value.length < 5
    ? champions.filter(c => c.name.toLowerCase().includes(q) && c.id !== self && !value.includes(c.id)).slice(0, 8)
    : []

  return (
    <div className="item-select">
      <div className="tags">
        {value.map(id => (
          <span key={id} className="tag">
            {byId.get(id)?.icon && <img src={byId.get(id)!.icon!} alt="" />}
            {byId.get(id)?.name ?? id}
            <button aria-label={`Remove ${byId.get(id)?.name ?? id}`} onClick={() => onChange(value.filter(v => v !== id))}>×</button>
          </span>
        ))}
      </div>
      {value.length < 5 && (
        <input placeholder={value.length ? 'Add another enemy…' : 'Type an enemy champion…'} value={query}
          onChange={e => setQuery(e.target.value)} />
      )}
      {matches.length > 0 && (
        <ul className="suggest">
          {matches.map(c => (
            <li key={c.id}>
              <button onClick={() => { onChange([...value, c.id]); setQuery('') }}>
                {c.icon && <img src={c.icon} alt="" />} {c.name} <span className="muted">{c.archetype}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
