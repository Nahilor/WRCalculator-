# M4.2: Champion intelligence and lane counter-pick engine

## 1. Audit of the draft engine before M4.2 (as of commit 281b405)

**Where traits came from**

| Trait | Source | Status | Where |
|---|---|---|---|
| Positions | Tencent `hero_list.js` `lane` | official | `scripts/build_draft_data.py` → `data/draft/champion_traits.json` |
| Damage / durability / utility / difficulty (1-3) | Tencent `hero_list.js` | official (design ratings, not statistics) | same |
| Hard CC per active ability (Q-R) | **keyword regex** over the Chinese tooltip (`HARD_CC`), immunity clauses removed | derived | `build_draft_data.ability_traits` |
| Slow | keyword regex (`SLOW`) | derived | same |
| Self-mobility | keyword regex (`MOBILITY`) | derived | same |
| Engage | **rule**: one ability with both a hard-CC keyword and a mobility keyword | derived | `draft/traits.py` (`engage_tools`) |
| Utility / peel | official utility rating; peel = hard-CC abilities on utility- or durability-2+ champions | official + derived | `draft/composition.py` |
| Damage split | Champion Profile Service over patch-overlaid kits | derived | `profiles/service.py` |
| Combat style | Profile Service classification | assumed | `data/profiles/champion_classifications.json` |
| Heavy healing / shielding flags | Profile Service classification | assumed / unknown | same (used by the build optimizer only) |
| Melee / ranged | game database `range_type`, set by the importer from Data Dragon (PC) attack range | (unlabelled) | `scripts/import_wr_champions.py` |

**Where keyword matching decided behaviour**: `hard_cc`, `engage`, `peel_vs_engage` (via hard CC), and
the UI evidence column. Passives were ignored. Known misreads (D28): Aatrox R "fear" (minions only),
Camille E "pull" (moves Camille), Ahri W "charm" (a targeting priority). Missed: Malphite R's charge (D24).
No mobility, utility or defensive trait was used in scoring beyond the official ratings.

**Scoring** (`draft/composition.py`, weights in `data/draft/heuristics.json`): a weighted mean of
clipped linear dimensions (`min(1, value / target)`), so a team that reaches a target cannot be told
apart from one that exceeds it (D25 saturation), and every CC ability counts the same whatever its
reliability. Two enemy-response rules (peel against engage, sustained damage against frontline).

**Provenance**: the trait file header records the Tencent source and its 7.3f baseline; kits and the
damage split are 7.3h (patch overlays, D21). None of the 7.3g/7.3h kit changes alters a CC type or
adds or removes mobility (checked per ability: `docs/DRAFT_TRAIT_REVIEW.md`, "Patch overlay changes").

## 2. Ability-level trait database (Part 1)

```
raw Tencent tooltip (zh, 7.3f) ─┐                                   data/draft/ability_reviews/*.json
official Riot description (en) ─┴─ build_draft_data.py ─ derived ─┐     (reviewed, quoted evidence)
                                   (keyword rules, both languages)  ├─ draft/abilities.py: resolve per ability
                                                                    │   and per trait family
                                                                    └─ AbilityRecord (traits + statuses +
                                                                       discrepancies) ─ champion_ability_summary
                                                                       ─ draft/traits.py ChampionDraftTraits
```

* **Vocabulary** (`abilities.TRAITS`): hard CC (stun, root, knock-up, knock-back, pull, suppression,
  charm, fear, taunt, silence, sleep, polymorph), soft CC (slow, ground, blind), mobility (dash,
  blink), defense (shield, heal, damage reduction, untargetable, invulnerable, CC immunity, cleanse,
  stealth, speed boost) and role judgements (engage, gap closer, reposition, long-range initiation,
  area initiation, peel, disengage, ally protection).
* **Qualifiers**: CC and role traits are graded reliable / skillshot / conditional; mobility free /
  targeted / conditional. Grades are assumed judgements.
* **Statuses**: `verified` (presence stated in an official excerpt that a test finds verbatim),
  `assumed` (role judgements), `derived` (keyword only), `unknown`. A keyword "none found" is never a
  verified absence; only a review of that family is.
* **Resolution**: a review covers named families (`scope`); inside it the review wins and every
  derived trait it drops must be rejected with a reason (validator). Outside it the derived traits stay.
  Champion counts are computed from the records; there is no second champion table.
* **Review state (generated: `docs/DRAFT_TRAIT_REVIEW.md`)**: all 720 abilities (144 × passive, Q, W,
  E, R) reviewed for hard CC and mobility; defense and soft CC are keyword-derived only. The reviewer
  is an AI reading the official texts; **no record is human-confirmed yet**. Four abilities where the
  two official languages disagree are flagged (the patch-versioned Tencent text is kept).

## 3. Lane Counter-Pick Engine (Part 2)

Code is in `src/wr_damage_lab/draft/lane.py`, numbers in `data/draft/lane_heuristics.json` (all assumed), and the decision in D-020.

| Dimension | Input (status) | Baron | Mid | Dragon | Support | Jungle |
|---|---|---|---|---|---|---|
| Early trade (lvl 3, 3 s, no R) | simulator (derived) + snapshot (assumed) | 1.5 | 1.25 | 1.25 | 0.75 | 1.25 |
| All-in (lvl 9, 6 s, R) | same | 1.5 | 1.25 | 1.0 | 0.5 | 1.0 |
| Range and spacing | melee/ranged (assumed), gap closers (verified) | 1.0 | 1.0 | 1.25 | 0.75 | 0.25 |
| Sustain | durability (official), heal/shield/defensive (derived) | 1.0 | 0.75 | 0.75 | 0.5 | 0.75 |
| Kill threat | reviewed CC + engage + gap closers | 1.0 | 1.0 | 0.75 | 1.5 | 0.75 |
| Escape tools | reviewed reposition/disengage + mobility | 1.0 | 1.0 | 1.25 | 1.5 | 0.75 |
| Counter mechanics | named rules over ability records | 1.0 | 1.0 | 1.0 | 1.0 | 0.75 |
| Gank threat | own threat (absolute) | – | – | – | – | 1.5 |
| Wave management, late game | **unknown, never scored** | – | – | – | – | – |

The effective weights live in `lane_heuristics.json`, and the tests assert the engine uses exactly those. Preferences only multiply or add weights: aggressive, safe, early, late (kit level curve) and easy (official difficulty).

Each recommendation carries:
- the factor table, whose points sum to the score;
- why the pick is good;
- what it punishes, quoting ability names;
- which enemy mechanics threaten it;
- its vulnerabilities;
- execution conditions (skillshot or conditional CC, difficulty 3/3);
- confidence (Low or Medium, never High) and coverage;
- a team-value note kept out of the score.

In-pool picks and comparison-only picks are listed separately.
