// Types and calls for the Python API (src/wr_damage_lab/api/app.py).

export type Champion = {
  id: string
  name: string
  title: string
  archetype: string
  icon: string | null
  defaults: { goal: string; combo: string | null; fight_seconds: number | null; reason: string }
}

export type Item = {
  id: string
  name: string
  cost: number
  category: string
  is_boots: boolean
  is_enchantment: boolean
  icon: string | null
}

export type Target = { max_hp: number; armor: number; magic_resist: number; bonus_hp: number }

export type Options = {
  goals: { id: string; label: string }[]
  target_presets: Record<string, Target>
}

export type OptimizeRequest = {
  champion_id: string
  level: number
  goal: string | null
  target_preset: string | null
  target: Target | null
  combo: string | null
  fight_seconds: number | null
  num_core_items: number
  include_boots: boolean
  fixed_item_ids: string[]
  excluded_item_ids: string[]
  max_gold: number | null
  top_k: number
  enemies: string[]
  focus_count: number
}

export type VsBest = { damage_pct: number; ehp_pct: number; utility_pct?: number; close_call: boolean }

export type BootOption = { id: string; name: string; cost: number; vs_best: VsBest }

export type EnemySummary = {
  champions: { id: string; name: string; archetype: string; damage: string; max_hp: number; armor: number; magic_resist: number; dps: number; focusing: boolean }[]
  focus: string[]
  physical_share: number
  incoming_dps: number
  healers: string[]
  shielders: string[]
}

export type Build = {
  rank: number
  items: { id: string; name: string; cost: number }[]
  enchantment: string | null
  total_cost: number
  score: number
  damage: number
  dps: number
  damage_split: { physical: number; magical: number; true: number }
  damage_by_action: Record<string, number>
  average_ehp: number
  ability_haste: number
  support_utility: number
  vs_best: VsBest
  alive_fraction: number | null
}

export type Why = {
  item_id: string
  item_name: string
  score_pct: number
  damage_pct: number
  ehp: number
  heal_shield: number
}

export type OptimizeResponse = {
  champion_id: string
  goal: { id: string; label: string }
  combo: string | null
  fight_seconds: number | null
  defaults_reason: string | null
  target: Target
  builds: Build[]
  why_top_build: Why[]
  boot_options: BootOption[]
  enemies: EnemySummary | null
  evaluated_builds: number
  elapsed_ms: number
  assumptions: string[]
  kit_notes: string[]
}

export type PlayerBuild = {
  name: string
  guide_tier: string
  final: string[]
  core: string[]
  boots: string[]
  situational: { when: string; replace: string; with: string }[]
}

export type PlayerBuilds = {
  builds: PlayerBuild[]
  author?: string | null
  patch?: string | null
  url?: string
  fetched?: string
  source?: string
  note?: string
}

export type EvaluatedBuild = Omit<Build, 'rank' | 'items'> & {
  label: string
  items: { id: string; name: string; cost: number; simulated: boolean }[]
}

export type Swap = {
  replace: { id: string; name: string }
  with: { id: string; name: string }
  score_change_pct: number
  vs_current: VsBest
}

export type EvaluateResponse = Omit<OptimizeResponse, 'builds' | 'why_top_build' | 'boot_options' | 'evaluated_builds' | 'elapsed_ms'> & {
  builds: EvaluatedBuild[]
  swaps?: Swap[]
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new Error(body?.detail ? String(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)) : `${res.status} ${res.statusText}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  champions: () => call<Champion[]>('/api/champions'),
  items: () => call<Item[]>('/api/items'),
  options: () => call<Options>('/api/options'),
  playerBuilds: (championId: string) => call<PlayerBuilds>(`/api/builds/${championId}`),
  evaluate: (req: OptimizeRequest, builds: { label: string; items: string[] }[]) =>
    call<EvaluateResponse>('/api/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        champion_id: req.champion_id, level: req.level, goal: req.goal, target_preset: req.target_preset,
        target: req.target, combo: req.combo, fight_seconds: req.fight_seconds, enemies: req.enemies,
        focus_count: req.focus_count, builds,
      }),
    }),
  optimize: (req: OptimizeRequest) =>
    call<OptimizeResponse>('/api/optimize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }),
}
