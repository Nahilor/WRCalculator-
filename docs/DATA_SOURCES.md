# Data Sources

Rule: never fabricate statistics, mechanics, matchup rates or predictions. Unknown values are recorded as unknown, or clearly marked as placeholders, and are reported by the data-quality audit.

## Current sources (verified from the repository)

| Data | Source | How obtained | Provenance stored? |
|---|---|---|---|
| Champion base stats (142) | Tencent official Wild Rift lrlib API `game.gtimg.cn/images/lgamem/act/lrlib/js/hero/<id>.js` (version 7.3) | `scripts/import_wr_champions.py` | Yes: `sources` per champion file |
| Champion base attack speed, English names/titles | Riot Data Dragon 16.24.1 (**PC League**) | same importer | Yes, but this is PC data, not Wild Rift |
| Ability kits (142) | Same Tencent API: Chinese rank tooltips parsed clause by clause (`wr_damage_lab.importers.wr_tooltip`) | `import_wr_champions.py build` from the committed raw snapshot | `sources` per kit; `source_text` per component quotes the exact tooltip clause; open issues in KNOWN_ISSUES D1, D3, D5, D13 |
| Mana costs | Same Tencent API: `costtype` + per-rank `variType=MP` | same importer (since M2) | via kit `sources` |
| Raw API snapshot | `data/raw/tencent_lrlib/<version>/` (byte-for-byte responses + `manifest.json` with URL, UTC fetch time, sha256) | `import_wr_champions.py fetch` | Yes |
| Official item / rune lists (snapshot only) | Tencent lrlib `equip/equip.js` (186 entries: stats, price, build path, Chinese description) and `rune/rune.js` (55 entries: Chinese description with numbers) in the same snapshot | `import_wr_champions.py fetch` | Yes. **Not yet used:** `data/items` and `data/runes` are still hand-entered (D8) |
| English localization | `data/localization/en_us.json`, built offline by `scripts/build_localization.py` from `data/raw/wildrift_site/en-us/<date>/` (official Riot WR site: champion names/titles, ability names + descriptions) and the Tencent snapshot (Chinese originals, item/rune ids) | `scripts/fetch_wr_localization.py` (needs network), then `build_localization.py` | Per entry: status, source, source version, evidence. Coverage: `docs/LOCALIZATION_COVERAGE.md` |
| Champion classifications (M3) | `data/profiles/champion_classifications.json`: manual tags (heavy healing/shielding, combat style, AP auto-attacker, AD-itemized tank, crit conversion, …) with status, rationale, `last_reviewed_patch` and, where available, tooltip evidence quoted from the raw snapshot | hand-maintained (migrated from code in M3) | Per assignment. All `assumed`; none `verified` yet |
| Manual kit corrections | `data/kit_overrides.json` (field-level; `reason` + `source` required) | applied by the importer | Yes, copied into the kit's `unverified_notes` |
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

## Patch state of the sources (checked 2026-12-19)

- **Tencent snapshot `data/raw/tencent_lrlib/7.3/`** (files generated 2026-12-03) = **global balance 7.3f**. It contains the checked 7.3b/7.3d/7.3f changes and none of 7.3g/7.3h (KNOWN_ISSUES D21). Its own version field only says "7.3".
- **Official global patch notes** (wildrift.leagueoflegends.com/en-us/news/game-updates/wild-rift-patch-notes-<x-y>/) are the authority for which sub-patch a value belongs to. They are not snapshotted; decisions cite them by URL and quote.
- **Official site champion pages:** ability descriptions are not maintained per patch (Corki's still describes his pre-6.0c kit). They are display text only, never a mechanics source.

## Draft engine data (M4)

| Data | File | Built by | Status |
|---|---|---|---|
| Positions, 1–3 damage/durability/utility/difficulty ratings | `data/draft/champion_traits.json` | `scripts/build_draft_data.py` from `data/raw/tencent_lrlib/7.3/hero_list.js` | official (Tencent champion-select data) |
| Per-ability hard CC / slow / mobility | same file | keyword match in official tooltips (`hero/<id>.js`) | derived (evidence: matched word) |
| Heuristic weights and targets | `data/draft/heuristics.json` | hand-maintained | assumed (not calibrated; M5) |

## Patch overlays (effective data)

Committed records in `data/champions`, `data/kits`, `data/items`, `data/runes` and `data/mechanics` are **baseline** data. The loader applies `data/patches/` to produce effective data at `target_patch`.

| Baseline | Records | Effective patch | Evidence |
|---|---|---|---|
| `tencent_lrlib_7.3` (raw snapshot `data/raw/tencent_lrlib/7.3`, release "7.3", generated 2026-12-03, collected 2026-12-19) | champions and kits except Hwei and Yone | 7.3f | 7.3b/d/f changes present, 7.3g/h absent (D21) |
| `project_records_7.3h` | items, runes, Hwei, Yone; BotRK, Shieldbow and Absolute Focus constants | 7.3h | hand-entered; every 7.3g/7.3h value verified against the overlays |
| `mechanic_parameters_7.3f` | Vayne and Garen mechanic constants | 7.3f | Tencent tooltip values |

- **Overlays:** each `data/patches/<patch>.json` holds every reviewed change of one official patch: field, old and new value, a quote from the notes, the official URL and a status. Only changes stated in official notes are applied. Changes with no data field are recorded as `not_represented`, and changes that cannot be mapped reliably as `unresolved`.
- **Coverage:** `docs/PATCH_COVERAGE.md` (generated) lists applied changes, verified hand-entered values, unapplied changes and the effective patch per entity.
- **Provenance:** `GameDatabase.patch_provenance` and `load_patch_provenance()` give field-level provenance for each record.
- **History:** `load_game_database(target_patch="7.3f")` reconstructs historical data.

**Adding a patch:**
1. Write `data/patches/<patch>.json` from the official notes.
2. Add it to the manifest's `overlays` and `patch_sequence`.
3. Set `target_patch` and `data/metadata.json` `patch_version`.
4. Run `scripts/build_patch_report.py` and the tests.

**Re-importing a newer Tencent snapshot:** add a baseline with its evidenced effective patch first; the importer reads the label from the manifest.

## Localization source hierarchy

English text is taken from the first available source. Nothing is machine-translated, and PC League of Legends text is never substituted.

1. **Official Riot Wild Rift English text** (`wildrift.leagueoflegends.com/en-us`): champion names and titles, ability names and short descriptions. Status `official`. The site shows names in upper case; casing is taken from the project record only when the letters are identical.
2. **Project records linked to an official Tencent id by a documented rule.** Status `matched_unverified`.
   - Items: an identical stat signature, unique on both sides.
   - Runes: the rune name appears in the official icon file name, unique on both sides.
   The English wording is the project's own (hand-entered, unsourced).
3. **Project records with no link to an official record.** Status `unverified`.
   Items: a second pass also requires an identical price; same-stat candidates that remain ambiguous are listed for review, never linked.
4. **Nothing found.** Status `missing`: the original Chinese is kept and shown, and the entry is listed in the coverage report.

### Updating translations for a new patch

1. `uv run python scripts/import_wr_champions.py fetch` creates a new Tencent snapshot folder.
2. `uv run python scripts/fetch_wr_localization.py` creates a new dated English snapshot. Existing folders are never overwritten.
3. Review `data/localization/reviews.json` (hand-maintained, evidence required): it flags official descriptions known to be outdated.
4. `uv run python scripts/build_localization.py` uses the newest snapshots and writes the layer and the coverage report.
5. Review the coverage diff (new `missing` entries, changed names, new EN/ZH notes), run the tests and commit. Internal ids never change, so calculations and saved builds are unaffected by a renamed display string.

## Snapshot policy

- Raw API responses are committed under `data/raw/tencent_lrlib/<version>/`. Every kit must be reproducible from the raw snapshot plus `data/kit_overrides.json` (test-enforced).
- The API can contradict itself: tooltip text vs the `基础伤害` field (KNOWN_ISSUES D13). Neither side is silently preferred. The tooltip is kept and the conflict is recorded.
- The importer copies any champion/kit file it is about to change to `data/history/<patch>/<UTC timestamp>/` (a local safety net, git-ignored; git holds the committed history).
- The importer never overwrites a kit whose `verification_status` is `verified`, so manual corrections win.
- Statistics ingestion (future) must be append-only by `(source, patch, collected_at)`.

## Candidate sources to evaluate (not yet used)

These must be checked for Wild Rift specificity, terms of use and sample sizes before use:

- The official Wild Rift patch notes (wildrift.leagueoflegends.com), for mechanics changes.
- Item/rune endpoints of the Tencent lrlib API were found (`equip/equip.js`, `rune/rune.js`, discovered 2026-12-19) and are snapshotted. Next step: an offline item/rune importer or cross-check against the hand-entered records. Stat fields use scaled integers (e.g. `magicAttack: "200000"` for +20 AP), which must be calibrated per field before use.
- Community Wild Rift statistics sites, for matchup and win rates. **Only if their terms permit automated collection.** Any figures must store sample size and be shrunk toward priors.

Do not substitute PC League of Legends statistics for Wild Rift statistics.
