import { useMemo, useState } from 'react'
import type { Champion } from '../api'

const ROLES = ['all', 'marksman', 'mage', 'assassin', 'fighter', 'tank', 'support'] as const

export function ChampionPicker({ champions, selected, onSelect }: {
  champions: Champion[]
  selected: string | null
  onSelect: (id: string) => void
}) {
  const [query, setQuery] = useState('')
  const [role, setRole] = useState<(typeof ROLES)[number]>('all')

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    return champions.filter(c => (role === 'all' || c.archetype === role) && (!q || c.name.toLowerCase().includes(q)))
  }, [champions, query, role])

  return (
    <section className="panel picker">
      <input
        className="search"
        placeholder="Search champions…"
        value={query}
        onChange={e => setQuery(e.target.value)}
        autoFocus
      />
      <div className="chips">
        {ROLES.map(r => (
          <button key={r} className={`chip ${role === r ? 'on' : ''}`} onClick={() => setRole(r)}>
            {r === 'all' ? 'All' : r[0].toUpperCase() + r.slice(1)}
          </button>
        ))}
      </div>
      <div className="champ-grid">
        {shown.map(c => (
          <button
            key={c.id}
            className={`champ ${selected === c.id ? 'on' : ''}`}
            onClick={() => onSelect(c.id)}
            title={`${c.name}, ${c.title}`}
          >
            {c.icon ? <img src={c.icon} alt="" loading="lazy" /> : <span className="noicon">{c.name[0]}</span>}
            <span>{c.name}</span>
          </button>
        ))}
        {shown.length === 0 && <p className="muted">No champion matches “{query}”.</p>}
      </div>
    </section>
  )
}
