"""Fetch official Riot Data Dragon icons and generate Hextech fallbacks for WR-exclusive assets."""

from pathlib import Path
import json
import re

from PIL import Image, ImageDraw, ImageFont
import requests

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "assets" / "icons"

ITEM_ALIASES: dict[str, str] = {
    "navoriquickblades": "navoriflickerblade",
    "staffofflowingwaters": "staffofflowingwater",
}

RUNE_ALIASES: dict[str, str] = {
    "hexflash": "hextechflashtraption",
    "empowerment": "presstheattack",
    "courageofthecolossus": "aftershock",
}

CATEGORY_COLORS: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "boots": ((28, 46, 74), (105, 190, 230)),
    "physical": ((68, 28, 28), (225, 110, 75)),
    "magical": ((32, 36, 78), (110, 175, 255)),
    "defense": ((28, 54, 42), (105, 210, 145)),
    "support": ((24, 58, 58), (95, 225, 195)),
    "keystone": ((64, 46, 18), (235, 190, 90)),
    "domination": ((68, 24, 32), (230, 85, 100)),
    "precision": ((60, 48, 20), (220, 185, 95)),
    "resolve": ((26, 56, 36), (110, 210, 125)),
    "sorcery": ((34, 34, 78), (135, 150, 255)),
    "inspiration": ((24, 54, 68), (95, 210, 230)),
}


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def make_hextech_badge(dest: Path, name: str, category: str) -> None:
    """Create a crisp 64x64 Hextech-styled fallback icon PNG."""
    bg, accent = CATEGORY_COLORS.get(category, ((24, 34, 56), (200, 155, 60)))
    img = Image.new("RGBA", (64, 64), (*bg, 255))
    draw = ImageDraw.Draw(img)

    # Outer gold/accent border + inner frame
    draw.rectangle([1, 1, 62, 62], outline=(*accent, 255), width=2)
    draw.rectangle([5, 5, 58, 58], outline=(200, 155, 60, 150), width=1)

    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    initials = "".join(w[0].upper() for w in words[:2]) or "?"
    font = ImageFont.load_default(size=22)
    bbox = draw.textbbox((0, 0), initials, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((64 - tw) / 2 - bbox[0], (64 - th) / 2 - bbox[1]), initials, fill=(245, 235, 205, 255), font=font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="PNG")


def download_file(url: str, dest: Path) -> bool:
    resp = requests.get(url, timeout=15)
    if resp.status_code != 200:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.content)
    return True


def main() -> None:
    versions = requests.get("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15).json()
    latest = versions[0]
    legacy = "14.24.1"

    item_lookup: dict[str, tuple[str, str]] = {}
    rune_lookup: dict[str, tuple[str, str]] = {}

    for ver in (latest, legacy):
        dd_items = requests.get(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/item.json", timeout=15).json()["data"]
        for iid, info in dd_items.items():
            if info.get("maps", {}).get("11", True):
                item_lookup.setdefault(norm(info["name"]), (ver, f"{iid}.png"))
        for iid, info in dd_items.items():
            item_lookup.setdefault(norm(info["name"]), (ver, f"{iid}.png"))

        dd_runes = requests.get(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/runesReforged.json", timeout=15).json()
        for tree in dd_runes:
            for slot in tree["slots"]:
                for rune in slot["runes"]:
                    rune_lookup.setdefault(norm(rune["name"]), (ver, rune["icon"]))

    # Champion & skill icons
    champ_dir = ASSETS_DIR / "champions"
    for slug, dd_name in (("yone", "Yone"), ("hwei", "Hwei")):
        champ_data = requests.get(
            f"https://ddragon.leagueoflegends.com/cdn/{latest}/data/en_US/champion/{dd_name}.json",
            timeout=15,
        ).json()["data"][dd_name]
        download_file(f"https://ddragon.leagueoflegends.com/cdn/{latest}/img/champion/{champ_data['image']['full']}", champ_dir / f"{slug}.png")
        download_file(f"https://ddragon.leagueoflegends.com/cdn/{latest}/img/passive/{champ_data['passive']['image']['full']}", champ_dir / f"{slug}_passive.png")
        for key, spell in zip(("q", "w", "e", "r"), champ_data["spells"], strict=True):
            download_file(f"https://ddragon.leagueoflegends.com/cdn/{latest}/img/spell/{spell['image']['full']}", champ_dir / f"{slug}_{key}.png")

    # Items
    wr_items = json.loads((ROOT / "data" / "items" / "items.json").read_text(encoding="utf-8"))["items"]
    dd_item_count = 0
    fb_item_count = 0
    for item in wr_items:
        dest = ASSETS_DIR / "items" / f"{item['id']}.png"
        key = norm(item["name"])
        key = ITEM_ALIASES.get(key, key)
        if key in item_lookup:
            ver, fname = item_lookup[key]
            if download_file(f"https://ddragon.leagueoflegends.com/cdn/{ver}/img/item/{fname}", dest):
                dd_item_count += 1
                continue
        make_hextech_badge(dest, item["name"], item["category"])
        fb_item_count += 1

    # Runes
    wr_runes = json.loads((ROOT / "data" / "runes" / "runes.json").read_text(encoding="utf-8"))["runes"]
    dd_rune_count = 0
    fb_rune_count = 0
    for rune in wr_runes:
        dest = ASSETS_DIR / "runes" / f"{rune['id']}.png"
        key = norm(rune["name"])
        key = RUNE_ALIASES.get(key, key)
        if key in rune_lookup:
            ver, icon_rel = rune_lookup[key]
            if download_file(f"https://ddragon.leagueoflegends.com/cdn/img/{icon_rel}", dest):
                dd_rune_count += 1
                continue
        make_hextech_badge(dest, rune["name"], rune["slot"])
        fb_rune_count += 1

    print(f"Items: {dd_item_count} DDragon + {fb_item_count} Hextech badges")
    print(f"Runes: {dd_rune_count} DDragon + {fb_rune_count} Hextech badges")


if __name__ == "__main__":
    main()
