# Data Sources

Rule: never fabricate statistics, mechanics, matchup rates or predictions. Unknown values are recorded as unknown, or clearly marked as placeholders, and are reported by the data-quality audit.

## Current sources (verified from the repository)

| Data | Source | How obtained | Provenance stored? |
|---|---|---|---|
| Champion base stats (142) | Tencent official Wild Rift lrlib API `game.gtimg.cn/images/lgamem/act/lrlib/js/hero/<id>.js` (version 7.3) | `scripts/import_wr_champions.py` | Yes: `sources` per champion file |
| Champion base attack speed, English names/titles | Riot Data Dragon 16.24.1 (**PC League**) | same importer | Yes, but this is PC data, not Wild Rift |
| Ability kits (142) | Same Tencent API: Chinese rank tooltips parsed by regex | same importer | `sources` per kit; known parser defects (see KNOWN_ISSUES D1–D6) |
| Yone, Hwei kits | Hand-built | manual | Patch-stamped; notes in `docs/formulas.md` |
| Items (103), runes (53) | Hand-entered | manual | Patch stamp only; **no source URL or date per record** |
| System constants (crit 200%, AS cap 3.0, flat pen) | `data/metadata.json` | manual | Notes field; verified date 2026-12-17 |
| Benchmarks | Formula-derived expected values | manual | Status field; **not** in-game observations |
| Matchup / synergy / win-rate statistics | **None** | — | — |
| Historical match data | **None** | — | — |

## Required metadata for new data (policy)

Every new statistics record (matchups, synergies, champion win rates) must carry:

`source`, `source_url`, `collected_at` (UTC), `patch`, `region`, `rank_bracket`, `sample_size`, `data_version`, `validation_status`.

Game-mechanics records (items, runes, kits) must carry `sources` and `last_verified_date`, and must not use `verification_status: verified` unless a human checked them against the game or an official patch note.

## Snapshot policy

- The importer preserves any champion/kit file it is about to change under `data/history/<patch>/<UTC timestamp>/`.
- The importer never overwrites a kit whose `verification_status` is `verified`, so manual corrections win.
- Statistics ingestion (future) must be append-only by `(source, patch, collected_at)`.

## Candidate sources to evaluate (not yet used)

These must be checked for Wild Rift specificity, terms of use and sample sizes before use:

- The official Wild Rift patch notes (wildrift.leagueoflegends.com), for mechanics changes.
- The Tencent lrlib API (already used). Its item/rune endpoints, if any, should be investigated for item and rune provenance.
- Community Wild Rift statistics sites, for matchup and win rates. **Only if their terms permit automated collection.** Any figures must store sample size and be shrunk toward priors.

Do not substitute PC League of Legends statistics for Wild Rift statistics.
