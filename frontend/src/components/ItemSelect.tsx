import { useState } from 'react'
import type { Item } from '../api'

/** Pick items for a list (locked or excluded). */
export function ItemSelect({ label, items, value, onChange, blocked }: {
  label: string
  items: Item[]
  value: string[]
  onChange: (ids: string[]) => void
  blocked: string[]
}) {
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const matches = q
    ? items.filter(i => i.name.toLowerCase().includes(q) && !value.includes(i.id) && !blocked.includes(i.id)).slice(0, 8)
    : []
  const byId = new Map(items.map(i => [i.id, i]))

  return (
    <div className="item-select">
      <label>{label}</label>
      <div className="tags">
        {value.map(id => (
          <span key={id} className="tag">
            {byId.get(id)?.icon && <img src={byId.get(id)!.icon!} alt="" />}
            {byId.get(id)?.name ?? id}
            <button aria-label={`Remove ${byId.get(id)?.name ?? id}`} onClick={() => onChange(value.filter(v => v !== id))}>×</button>
          </span>
        ))}
      </div>
      <input placeholder="Type an item name…" value={query} onChange={e => setQuery(e.target.value)} />
      {matches.length > 0 && (
        <ul className="suggest">
          {matches.map(i => (
            <li key={i.id}>
              <button onClick={() => { onChange([...value, i.id]); setQuery('') }}>
                {i.icon && <img src={i.icon} alt="" />} {i.name} <span className="muted">{i.cost}g</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
