"""JSON game database loader and patch metadata validator."""

import json
from pathlib import Path

from pydantic import BaseModel, Field

from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
from wr_damage_lab.champions.hwei_kit import HweiKitDefinition
from wr_damage_lab.champions.yone_kit import YoneKitDefinition

ChampionKit = YoneKitDefinition | HweiKitDefinition | GenericChampionKitDefinition
from wr_damage_lab.models.champion import ChampionDefinition
from wr_damage_lab.models.item import ItemCatalog, ItemDefinition
from wr_damage_lab.models.rune import RuneCatalog, RuneDefinition
from wr_damage_lab.patching import EntityProvenance, patch_set_for


def default_data_dir() -> Path:
    """Resolve the repository's default `data/` directory relative to the package."""
    return Path(__file__).resolve().parents[3] / "data"


class SystemConstants(BaseModel):
    """Patch-versioned Wild Rift global engine constants."""

    base_crit_multiplier: float = 2.0
    base_crit_multiplier_notes: str = ""
    attack_speed_cap: float = 3.0
    attack_speed_cap_notes: str = ""
    flat_armor_pen_scales_with_level: bool = False
    flat_armor_pen_notes: str = ""


class GameMetadata(BaseModel):
    """Schema for `data/metadata.json`."""

    game: str
    patch_version: str
    verified_date: str
    system_constants: SystemConstants
    unverified_mechanics: list[str] = Field(default_factory=list)


class GameDatabase(BaseModel):
    """In-memory validated view of the JSON game database."""

    metadata: GameMetadata
    champions: dict[str, ChampionDefinition]
    items: dict[str, ItemDefinition]
    runes: dict[str, RuneDefinition]
    patch_provenance: dict[str, EntityProvenance] = Field(
        default_factory=dict,
        description="'<entity_type>:<id>' -> how the effective record was built from its baseline (data/patches).",
    )

    def get_champion(self, champion_id: str) -> ChampionDefinition:
        """Return champion definition by ID or raise KeyError."""
        if champion_id not in self.champions:
            raise KeyError(f"Unknown champion id '{champion_id}'")
        return self.champions[champion_id]

    def get_item(self, item_id: str) -> ItemDefinition:
        """Return item definition by ID or raise KeyError."""
        if item_id not in self.items:
            raise KeyError(f"Unknown item id '{item_id}'")
        return self.items[item_id]

    def get_items(self, item_ids: list[str]) -> list[ItemDefinition]:
        """Resolve a list of item IDs preserving order."""
        return [self.get_item(item_id) for item_id in item_ids]

    def get_rune(self, rune_id: str) -> RuneDefinition:
        """Return rune definition by ID or raise KeyError."""
        if rune_id not in self.runes:
            raise KeyError(f"Unknown rune id '{rune_id}'")
        return self.runes[rune_id]

    def get_runes(self, rune_ids: list[str]) -> list[RuneDefinition]:
        """Resolve a list of rune IDs preserving order."""
        return [self.get_rune(rune_id) for rune_id in rune_ids]


def _read_json(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)  # type: ignore[no-any-return]


def _effective(root: Path, entity_type: str, entity_id: str, record: dict[str, object], target: str | None,
               provenance: dict[str, EntityProvenance] | None = None) -> dict[str, object]:
    """Apply the data directory's patch overlays (data/patches) to one baseline record."""
    eff, prov = patch_set_for(root).apply(entity_type, entity_id, record, target=target)
    if prov is not None and provenance is not None:
        provenance[f"{entity_type}:{entity_id}"] = prov
    return eff


def load_game_database(
    data_dir: Path | None = None,
    *,
    strict_patch_match: bool = True,
    target_patch: str | None = None,
) -> GameDatabase:
    """Load and validate champions, items, runes, and metadata from JSON files.

    Records are baseline data; the patch overlays in ``data/patches`` are applied on load to
    produce effective data at ``target_patch`` (default: the manifest's target, which must
    equal ``metadata.patch_version``). Pass an earlier patch to reconstruct historical data.
    """
    root = data_dir or default_data_dir()
    metadata = GameMetadata.model_validate(_read_json(root / "metadata.json"))
    ps = patch_set_for(root)
    if ps.target_patch is not None and target_patch is None and ps.target_patch != metadata.patch_version:
        raise ValueError(f"patch manifest target {ps.target_patch} != metadata {metadata.patch_version}")
    expected_patch = target_patch or metadata.patch_version
    provenance: dict[str, EntityProvenance] = {}

    champions: dict[str, ChampionDefinition] = {}
    champions_dir = root / "champions"
    if champions_dir.exists():
        for champ_file in sorted(champions_dir.glob("*.json")):
            raw = _read_json(champ_file)
            champ = ChampionDefinition.model_validate(
                _effective(root, "champion", str(raw.get("id", champ_file.stem)), raw, target_patch, provenance)
            )
            if strict_patch_match and champ.patch_version != expected_patch:
                raise ValueError(
                    f"Champion '{champ.id}' patch {champ.patch_version} != metadata {expected_patch}"
                )
            if champ.id in champions:
                raise ValueError(f"Duplicate champion id '{champ.id}'")
            champions[champ.id] = champ

    item_raw = _read_json(root / "items" / "items.json")
    item_raw["items"] = [_effective(root, "item", str(i["id"]), i, target_patch, provenance) for i in item_raw["items"]]  # type: ignore[index,union-attr]
    if target_patch:
        item_raw["patch_version"] = target_patch
    item_catalog = ItemCatalog.model_validate(item_raw)
    if strict_patch_match and item_catalog.patch_version != expected_patch:
        raise ValueError(
            f"Items catalog patch {item_catalog.patch_version} != metadata {expected_patch}"
        )
    items: dict[str, ItemDefinition] = {}
    for item in item_catalog.items:
        if strict_patch_match and item.patch_version != expected_patch:
            raise ValueError(
                f"Item '{item.id}' patch {item.patch_version} != metadata {expected_patch}"
            )
        if item.id in items:
            raise ValueError(f"Duplicate item id '{item.id}'")
        items[item.id] = item

    rune_raw = _read_json(root / "runes" / "runes.json")
    rune_raw["runes"] = [_effective(root, "rune", str(r["id"]), r, target_patch, provenance) for r in rune_raw["runes"]]  # type: ignore[index,union-attr]
    if target_patch:
        rune_raw["patch_version"] = target_patch
    rune_catalog = RuneCatalog.model_validate(rune_raw)
    if strict_patch_match and rune_catalog.patch_version != expected_patch:
        raise ValueError(
            f"Runes catalog patch {rune_catalog.patch_version} != metadata {expected_patch}"
        )
    runes: dict[str, RuneDefinition] = {}
    for rune in rune_catalog.runes:
        if strict_patch_match and rune.patch_version != expected_patch:
            raise ValueError(
                f"Rune '{rune.id}' patch {rune.patch_version} != metadata {expected_patch}"
            )
        if rune.id in runes:
            raise ValueError(f"Duplicate rune id '{rune.id}'")
        runes[rune.id] = rune

    return GameDatabase(
        metadata=metadata,
        champions=champions,
        items=items,
        runes=runes,
        patch_provenance=provenance,
    )


def load_yone_kit(
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> YoneKitDefinition:
    """Load and validate Yone's ability/passive kit JSON from `data/kits/yone.json`."""
    root = data_dir or default_data_dir()
    kit = YoneKitDefinition.model_validate(
        _effective(root, "kit", "yone", _read_json(root / "kits" / "yone.json"), expected_patch)
    )
    if expected_patch is not None and kit.patch_version != expected_patch:
        raise ValueError(
            f"Yone kit patch {kit.patch_version} != expected {expected_patch}"
        )
    return kit


def load_hwei_kit(
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> HweiKitDefinition:
    """Load and validate Hwei's ability/passive kit JSON from `data/kits/hwei.json`."""
    root = data_dir or default_data_dir()
    kit = HweiKitDefinition.model_validate(
        _effective(root, "kit", "hwei", _read_json(root / "kits" / "hwei.json"), expected_patch)
    )
    if expected_patch is not None and kit.patch_version != expected_patch:
        raise ValueError(
            f"Hwei kit patch {kit.patch_version} != expected {expected_patch}"
        )
    return kit


def load_generic_kit(
    champion_id: str,
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> GenericChampionKitDefinition:
    """Load and validate a data-driven champion kit JSON from `data/kits/<champion_id>.json`."""
    root = data_dir or default_data_dir()
    kit = GenericChampionKitDefinition.model_validate(
        _effective(root, "kit", champion_id, _read_json(root / "kits" / f"{champion_id}.json"), expected_patch)
    )
    if expected_patch is not None and kit.patch_version != expected_patch:
        raise ValueError(
            f"Kit '{champion_id}' patch {kit.patch_version} != expected {expected_patch}"
        )
    return kit


def load_champion_kit(
    champion_id: str,
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> ChampionKit:
    """Load specialized (`yone`/`hwei`) or generic data-driven kit by champion ID."""
    if champion_id == "yone":
        return load_yone_kit(data_dir, expected_patch=expected_patch)
    if champion_id == "hwei":
        return load_hwei_kit(data_dir, expected_patch=expected_patch)
    return load_generic_kit(champion_id, data_dir, expected_patch=expected_patch)


def load_all_kits(
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> dict[str, ChampionKit]:
    """Load every champion kit available in `data/kits/`."""
    root = data_dir or default_data_dir()
    kits_dir = root / "kits"
    kits: dict[str, ChampionKit] = {}
    if not kits_dir.exists():
        return kits
    for kit_file in sorted(kits_dir.glob("*.json")):
        cid = kit_file.stem
        kits[cid] = load_champion_kit(cid, root, expected_patch=expected_patch)
    return kits


def load_patch_provenance(data_dir: Path | None = None, *, target_patch: str | None = None) -> dict[str, EntityProvenance]:
    """Provenance of every effective record (champions, kits, items, runes, mechanic constants)."""
    root = data_dir or default_data_dir()
    ps = patch_set_for(root)
    out: dict[str, EntityProvenance] = {}
    for etype, folder in (("champion", "champions"), ("kit", "kits")):
        for f in sorted((root / folder).glob("*.json")):
            _effective(root, etype, f.stem, _read_json(f), target_patch, out)
    for etype, rel, key in (("item", "items/items.json", "items"), ("rune", "runes/runes.json", "runes")):
        for rec in _read_json(root / rel)[key]:  # type: ignore[union-attr]
            _effective(root, etype, str(rec["id"]), rec, target_patch, out)  # type: ignore[index]
    params = root / "mechanics" / "parameters.json"
    if params.exists():
        for eid, rec in _read_json(params).items():
            if isinstance(rec, dict) and "values" in rec:
                _effective(root, "mechanic", eid, rec, target_patch, out)
    if ps.manifest is None:
        return {}
    return out
