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


def load_game_database(
    data_dir: Path | None = None,
    *,
    strict_patch_match: bool = True,
) -> GameDatabase:
    """Load and validate champions, items, runes, and metadata from JSON files."""
    root = data_dir or default_data_dir()
    metadata = GameMetadata.model_validate(_read_json(root / "metadata.json"))
    expected_patch = metadata.patch_version

    champions: dict[str, ChampionDefinition] = {}
    champions_dir = root / "champions"
    if champions_dir.exists():
        for champ_file in sorted(champions_dir.glob("*.json")):
            champ = ChampionDefinition.model_validate(_read_json(champ_file))
            if strict_patch_match and champ.patch_version != expected_patch:
                raise ValueError(
                    f"Champion '{champ.id}' patch {champ.patch_version} != metadata {expected_patch}"
                )
            if champ.id in champions:
                raise ValueError(f"Duplicate champion id '{champ.id}'")
            champions[champ.id] = champ

    item_catalog = ItemCatalog.model_validate(_read_json(root / "items" / "items.json"))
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

    rune_catalog = RuneCatalog.model_validate(_read_json(root / "runes" / "runes.json"))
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
    )


def load_yone_kit(
    data_dir: Path | None = None,
    *,
    expected_patch: str | None = None,
) -> YoneKitDefinition:
    """Load and validate Yone's ability/passive kit JSON from `data/kits/yone.json`."""
    root = data_dir or default_data_dir()
    kit = YoneKitDefinition.model_validate(_read_json(root / "kits" / "yone.json"))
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
    kit = HweiKitDefinition.model_validate(_read_json(root / "kits" / "hwei.json"))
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
    kit = GenericChampionKitDefinition.model_validate(_read_json(root / "kits" / f"{champion_id}.json"))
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
