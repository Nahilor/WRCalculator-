# Wild Rift Damage Lab

An accurate damage calculator, chronological combo simulator, automatic build optimizer, and **Strongest Champion Leaderboard** covering all **144 League of Legends: Wild Rift** champions (targeted at **Patch 7.3h**).

## Architecture

The project separates game data, math formulas, champion logic, simulation, optimization, and UI into independent layers:

```text
data/                      Pure JSON game data (patch-versioned)
  ├── metadata.json        Global system constants & patch tracking (7.3h)
  ├── champions/           All 144 champion base stats & linear level 1-15 growth
  ├── kits/                Hand-verified (Yone, Hwei) & imported (142) ability/passive kits
  ├── items/               Item catalog (103: 81 core, 14 Tier 2/3 boots, 8 enchants) & exclusive groups
  └── runes/               53 Keystone & minor runes
src/wr_damage_lab/
  ├── engine/              Phase 1: Pure mathematical damage engine
  ├── models/              Phase 2: Champion, item, and rune Pydantic models & stat aggregation
  ├── data_loader/         Phase 2: JSON database loader and patch metadata validation
  ├── data_quality/        Kit data-quality audit (import defects, placeholders) feeding confidence reports
  ├── champions/           Phase 3: Yone, Hwei, and GenericChampionCalculator (all 144 kits)
  ├── simulator/           Phase 4: Chronological combo & timed AS/CD fight simulators
  ├── optimizer/           Phase 5: Build optimizer (beam + 1-swap) & 144-champ Leaderboard
  ├── cli.py               Terminal interface for simulation, optimization & leaderboard
  └── ui/                  Phase 6: Streamlit web interface with Strongest Champion tab
```

### Design Principles

1. **Zero game-data coupling in `engine/`**: All mathematical formulas accept explicit numeric inputs and Pydantic configs.
2. **Wild Rift–first accuracy**: Tracks Wild Rift differences from PC League of Legends (Patch `7.3+` 200% base critical strike damage, 3.0 attack speed cap, linear level `1–15` champion growth, direct flat armor penetration without level-scaled Lethality, Yone Patch `7.3` `0.5` excess crit-to-AD ratio and `90%` crit damage modifier).
3. **Patch tracking**: All game data records its Wild Rift patch version (`7.3h`).
4. **Verified vs. unverified tracking**: Unverified in-game edge cases are explicitly documented in [docs/formulas.md](docs/formulas.md), `data/metadata.json`, and the Streamlit **Resistance Curves & Accuracy** tab.

## Quickstart

### 1. Install Dependencies

```powershell
uv sync
```

### 2. Launch the Build Optimizer (React + FastAPI)

```powershell
cd frontend; npm install; npm run build; cd ..
uv run uvicorn wr_damage_lab.api:app --port 8000
```

Open http://127.0.0.1:8000. The API serves the built frontend from `frontend/dist`.

For frontend development, run the API as above and `npm run dev` in `frontend/` (Vite on http://localhost:5173, proxying `/api` and `/icons` to port 8000).

### 3. Legacy Streamlit app

The previous Streamlit app (all tabs, including the Draft / lane / next-pick optimizer) was moved, unchanged, to `legacy/streamlit_app/`:

```powershell
uv run streamlit run legacy/streamlit_app/app.py
```

For Streamlit Community Cloud, the main file path is `legacy/streamlit_app/streamlit_app.py`. The draft engine itself stays in `src/wr_damage_lab/draft/` and is still tested.

### 4. Run the CLI

```powershell
# Default Level 15 Yone combo simulation
uv run wr-lab

# Any Wild Rift champion in a timed AS & CD-aware fight
uv run wr-lab --champion aatrox --timed 5.0
uv run wr-lab --champion jinx --optimize --objective dps --top-k 3

# Enemy-team & 1v1 matchup optimization with 1->5 buy path
uv run wr-lab --champion yone --optimize --timed 5.0 --enemy-team "aatrox,lee_sin,zed,jinx,soraka" --objective balanced_bruiser --pool bruiser --buy-order
uv run wr-lab --champion hwei --optimize --timed 5.0 --enemy-champ aatrox --objective ability_haste

# Strongest Champion Leaderboard across all 144 champions (TTK, Total Damage, or DPS)
uv run wr-lab --leaderboard --objective burst_ttk --top-k 15
uv run wr-lab --leaderboard --role mage --objective total_damage --top-k 10
```

### 5. Run Tests

```powershell
uv run pytest
uv run python scripts/audit_kit_data.py --check   # kit data-quality ratchet
```

### 6. Check Data Quality

```powershell
uv run wr-lab --audit-data
```

> **Accuracy notice.** Yone and Hwei are hand-built. The other 142 kits were auto-imported, and **33 of them have error-level data defects**, such as collapsed multi-part spells and wrong damage types. Every simulation reports this as LOW confidence, and so does the leaderboard. See [docs/KIT_DATA_QUALITY.md](docs/KIT_DATA_QUALITY.md) and [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).

## Project Documentation

- [Project takeover audit](docs/PROJECT_TAKEOVER_AUDIT.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md)
- [Decisions](docs/DECISIONS.md) · [Data sources](docs/DATA_SOURCES.md) · [Testing](docs/TESTING.md) · [Known issues](docs/KNOWN_ISSUES.md)
- [Formulas](docs/formulas.md) · [Kit data quality](docs/KIT_DATA_QUALITY.md)
