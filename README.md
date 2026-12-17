# Wild Rift Damage Lab

An accurate damage calculator, chronological combo simulator, and item build optimizer for **League of Legends: Wild Rift**, initially focused on **Yone** (Wild Rift **Patch 7.3h**).

## Architecture

The project separates game data, math formulas, champion logic, simulation, optimization, and UI into independent layers:

```text
data/                      Pure JSON game data (patch-versioned)
  ├── metadata.json        Global system constants & patch tracking (7.3h)
  ├── champions/           Champion base stats & linear level 1-15 growth
  ├── kits/                Champion ability & passive ratios/cooldowns
  ├── items/               Item catalog & exclusive groups
  └── runes/               Keystone & minor rune catalog
src/wr_damage_lab/
  ├── engine/              Phase 1: Pure mathematical damage engine
  ├── models/              Phase 2: Champion, item, and rune Pydantic models & stat aggregation
  ├── data_loader/         Phase 2: JSON database loader and patch metadata validation
  ├── champions/           Phase 3: Champion-specific abilities & passives (Yone)
  ├── simulator/           Phase 4: Chronological combo & DPS simulation engine
  ├── optimizer/           Phase 5: Automatic item build optimizer
  ├── cli.py               Terminal interface for combo simulation & build optimization
  └── ui/                  Phase 6: Streamlit web interface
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

### 2. Launch the Streamlit Web App

```powershell
uv run streamlit run streamlit_app.py
```

### 3. Deploy to Streamlit Community Cloud

1. Push this repository (including `data/`, `assets/`, `src/`, `streamlit_app.py`, `requirements.txt`, and `.streamlit/config.toml`) to GitHub.
2. Open [share.streamlit.io](https://share.streamlit.io/) → **Create app** → select your repository & branch.
3. Set **Main file path** to `streamlit_app.py` and click **Deploy**.

### 4. Run the CLI

```powershell
# Default Level 15 Yone combo simulation
uv run wr-lab

# Custom combo and target
uv run wr-lab --level 12 --items "berserkers_greaves,blade_of_the_ruined_king,infinity_edge,phantom_dancer" --combo "E, AA, Q, AA, W, R, AA, E2" --target-hp 3000 --target-armor 140

# Build optimizer (DPS, Total Damage, Gold Efficiency, or Burst TTK)
uv run wr-lab --optimize --objective total_damage --beam-width 10 --top-k 5
```

### 5. Run Tests

```powershell
uv run pytest
```
