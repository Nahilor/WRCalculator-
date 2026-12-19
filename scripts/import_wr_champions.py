"""Import all Wild Rift champions from Tencent official lrlib API + Riot Data Dragon EN.

Known limitations (see docs/KNOWN_ISSUES.md and docs/KIT_DATA_QUALITY.md):
- At most one damage component is extracted per ability.
- Mana costs are not parsed (written as 0); cast times are a constant placeholder.
- Base attack speed comes from PC Data Dragon, not Wild Rift data.

Before overwriting any existing champion/kit file whose content changes, the
previous version is preserved under ``data/history/<patch>/<UTC timestamp>/``.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wr_damage_lab.data_quality.kit_audit import damage_types_in_text  # noqa: E402
DATA_DIR = ROOT / "data"
CHAMP_DIR = DATA_DIR / "champions"
KIT_DIR = DATA_DIR / "kits"
ICON_DIR = ROOT / "assets" / "icons" / "champions"

PATCH_VERSION = "7.3h"
PRESERVED_IDS = {"yone", "hwei"}

ROLE_MAP = {
    "战士": "fighter",
    "刺客": "assassin",
    "射手": "marksman",
    "法师": "mage",
    "坦克": "tank",
    "辅助": "support",
}


def _to_snake(name: str) -> str:
    if name.lower() == "monkeyking":
        return "wukong"
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _parse_slash_nums(raw: str) -> list[float]:
    parts = [p.strip().rstrip("%％s秒") for p in raw.split("/") if p.strip()]
    out: list[float] = []
    for p in parts:
        try:
            out.append(float(p))
        except ValueError:
            pass
    return out


def _detect_damage_type(text: str) -> str:
    """Damage type of the *first* damage the tooltip says the ability deals.

    The previous implementation returned "true" whenever true damage was mentioned
    anywhere (e.g. Ahri Q's return pass), mislabelling the primary component.
    Mixed-type abilities are reported by the kit audit instead of being guessed.
    """
    types = damage_types_in_text(text)
    return types[0] if types else "physical"


def _preserve_previous(path: Path, new_text: str, history_root: Path) -> bool:
    """Copy an existing file into ``history_root`` if it is about to change. Returns True if preserved."""
    if not path.exists():
        return False
    old_text = path.read_text(encoding="utf-8")
    if old_text == new_text:
        return False
    dest = history_root / path.parent.name / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return True


def _is_hand_verified_kit(path: Path) -> bool:
    """Never overwrite a kit that a human has marked verified (manual corrections win)."""
    if not path.exists():
        return False
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("verification_status") == "verified"
    except (OSError, json.JSONDecodeError):
        return False


def _audit_notes_for_kit(kit_json: dict[str, object]) -> list[str]:
    """Run the kit data-quality audit on a freshly parsed kit and return error/warning notes."""
    from wr_damage_lab.champions.generic_kit import GenericChampionKitDefinition
    from wr_damage_lab.data_quality import IssueSeverity, audit_kit

    kit = GenericChampionKitDefinition.model_validate(kit_json)
    audit = audit_kit(kit)
    return [
        f"[audit:{i.code.value}] {i.slot.upper()}: {i.message}"
        for i in audit.issues
        if i.severity in (IssueSeverity.ERROR, IssueSeverity.WARNING)
    ]


def _extract_spell_component(detail_ranks: list[str], cd_vals: list[float], spell_slot: str, vari_map: dict[str, str]) -> list[dict[str, object]]:
    """Extract primary damage component across all rank tooltips without inventing numbers."""
    if not detail_ranks:
        return []

    first_text = detail_ranks[0]
    has_damage = any(k in first_text for k in ("物理伤害", "魔法伤害", "真实伤害"))
    if not has_damage:
        return []

    dmg_type = _detect_damage_type(first_text)

    # Check paren scaling blocks first: (base + X%攻击力 + Y%法术强度 ...)
    paren_pattern = re.compile(r"[（(]([^（）()\n]{2,120})[)）]")
    base_by_rank: list[float] = []
    total_ad_ratio = 0.0
    bonus_ad_ratio = 0.0
    ap_ratio = 0.0
    target_max_hp_by_rank: list[float] = []
    target_current_hp_ratio = 0.0
    target_missing_hp_ratio = 0.0
    bonus_hp_ratio = 0.0
    armor_ratio = 0.0
    mr_ratio = 0.0
    mana_ratio = 0.0
    can_crit = any(k in first_text for k in ("暴击", "视为普通攻击", "可视为普攻"))
    applies_on_hit = any(k in first_text for k in ("攻击特效", "施加普攻特效", "强化下一次普攻", "下一次普攻"))

    for r_idx, text in enumerate(detail_ranks):
        matched_paren = None
        for m in paren_pattern.finditer(text):
            inner = m.group(1)
            if any(tok in inner for tok in ("攻击力", "法术强度", "生命值", "护甲", "魔抗", "魔法抗性", "法力值", "+")):
                # Avoid shield/heal parens unless no damage phrase nearby
                ctx_before = text[max(0, m.start() - 20) : m.start()]
                if any(w in ctx_before for w in ("护盾", "治疗", "回复")) and "伤害" not in ctx_before:
                    continue
                matched_paren = inner
                break

        base_val: float | None = None
        if matched_paren is not None:
            # Parse leading flat base or level range like "9-128随等级成长"
            m_range = re.match(r"^\s*(\d+(?:\.\d+)?)\s*[-~—至]\s*(\d+(?:\.\d+)?)", matched_paren)
            m_lead = re.match(r"^\s*(\d+(?:\.\d+)?)(?!\s*[%％])", matched_paren)
            if spell_slot == "passive" and m_range:
                base_val = float(m_range.group(1))
                if len(detail_ranks) == 1:
                    base_by_rank = [float(m_range.group(1)), float(m_range.group(2))]
            elif m_lead:
                base_val = float(m_lead.group(1))

            if r_idx == 0:
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*额外\s*攻击力", matched_paren):
                    bonus_ad_ratio = float(m.group(1)) / 100.0
                elif m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:总\s*)?攻击力", matched_paren):
                    total_ad_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*法术强度", matched_paren):
                    ap_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外|总)?\s*生命值", matched_paren):
                    bonus_hp_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?护甲", matched_paren):
                    armor_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?魔法抗性", matched_paren):
                    mr_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:最大)?法力值", matched_paren):
                    mana_ratio = float(m.group(1)) / 100.0
        else:
            # Look for inline flat damage before Physical/Magical/True damage word
            m_flat = re.search(r"(?:造成(?:额外)?|承受(?:额外)?)\s*(\d+(?:\.\d+)?)\s*(?:点)?(?:物理|魔法|真实)伤害", text)
            if m_flat:
                base_val = float(m_flat.group(1))
            if r_idx == 0:
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外\s*)?攻击力", text):
                    val = float(m.group(1)) / 100.0
                    if "额外" in m.group(0):
                        bonus_ad_ratio = val
                    else:
                        total_ad_ratio = val
                elif m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*物理伤害", text):
                    total_ad_ratio = float(m.group(1)) / 100.0
                if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*法术强度", text):
                    ap_ratio = float(m.group(1)) / 100.0

        # Percentage HP on target (per-rank)
        m_tmax = re.search(r"目标(?:最大)?生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?目标最大生命值", text)
        if m_tmax:
            pct = float(m_tmax.group(1) or m_tmax.group(2)) / 100.0
            target_max_hp_by_rank.append(pct)
        elif r_idx == 0:
            if m := re.search(r"目标(?:当前)生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*目标当前生命值", text):
                target_current_hp_ratio = float(m.group(1) or m.group(2)) / 100.0
            if "~" not in text and "对应" not in text:
                if m := re.search(r"目标已损失生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*目标已损失生命值", text):
                    target_missing_hp_ratio = float(m.group(1) or m.group(2)) / 100.0

        if base_val is not None and not (spell_slot == "passive" and len(base_by_rank) == 2):
            base_by_rank.append(base_val)

    # Fallback: check variType/variValue for base damage if tooltip parsing missed it
    if not base_by_rank:
        for v_label, v_raw in vari_map.items():
            if "伤害" in v_label and "/" in v_raw and "%" not in v_raw and "％" not in v_raw:
                nums = _parse_slash_nums(v_raw)
                if nums:
                    base_by_rank = nums
                    break

    if (
        not base_by_rank
        and total_ad_ratio == 0.0
        and bonus_ad_ratio == 0.0
        and ap_ratio == 0.0
        and not target_max_hp_by_rank
        and target_current_hp_ratio == 0.0
        and target_missing_hp_ratio == 0.0
        and bonus_hp_ratio == 0.0
        and armor_ratio == 0.0
        and mr_ratio == 0.0
        and mana_ratio == 0.0
    ):
        return []

    return [
        {
            "label": f"{spell_slot}_primary",
            "damage_type": dmg_type,
            "base_damage": base_by_rank,
            "total_ad_ratio": round(total_ad_ratio, 4),
            "bonus_ad_ratio": round(bonus_ad_ratio, 4),
            "ap_ratio": round(ap_ratio, 4),
            "target_max_hp_ratio": [round(x, 4) for x in target_max_hp_by_rank],
            "target_current_hp_ratio": round(target_current_hp_ratio, 4),
            "target_missing_hp_ratio": round(target_missing_hp_ratio, 4),
            "max_missing_hp_multiplier": 1.0,
            "bonus_hp_ratio": round(bonus_hp_ratio, 4),
            "armor_ratio": round(armor_ratio, 4),
            "magic_resist_ratio": round(mr_ratio, 4),
            "mana_ratio": round(mana_ratio, 4),
            "can_crit": can_crit,
            "applies_on_hit": applies_on_hit,
        }
    ]


def _parse_spell(spell: dict[str, object], slot: str, slug: str) -> dict[str, object]:
    details = list(spell.get("detail") or [])  # type: ignore[arg-type]
    vari_map: dict[str, str] = {}
    for i in range(1, 21):
        vt = str(spell.get(f"variType{i}") or "").strip()
        vv = str(spell.get(f"variValue{i}") or "").strip()
        if vt and vv and vt != "None":
            vari_map[vt] = vv

    cd_raw = vari_map.get("cd", "") or str(spell.get("cdtime") or "0")
    cds = _parse_slash_nums(cd_raw)
    if not cds:
        try:
            cds = [float(str(spell.get("cdtime") or 0.0))]
        except ValueError:
            cds = [0.0]

    max_rank = 1 if slot == "passive" else (3 if slot == "r" else 4)
    first = details[0] if details else str(spell.get("description") or "")

    as_buffs: list[float] = []
    ad_pct_buffs: list[float] = []
    for txt in details:
        if m := re.search(r"(?:攻击速度|攻速)(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)\s*[%％]|提升(?:自身)?\s*(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?攻击速度", txt):
            as_buffs.append(float(m.group(1) or m.group(2)) / 100.0)
        if m := re.search(r"(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?攻击力", txt):
            ad_pct_buffs.append(float(m.group(1)) / 100.0)

    return {
        "id": f"{slug}_{slot}",
        "name": str(spell.get("name") or slot.upper()),
        "slot": slot,
        "max_rank": max_rank,
        "cooldown": cds[:max_rank] if len(cds) >= max_rank else cds,
        "mana_cost": [0.0],
        "cast_time": 0.0 if slot == "passive" else 0.25,
        "components": _extract_spell_component(details, cds, slot, vari_map),
        "buff_attack_speed": as_buffs[:max_rank],
        "buff_ad_pct": ad_pct_buffs[:max_rank],
        "buff_ap_pct": [],
        "aa_reset": bool(re.search(r"重置.*(?:普通攻击|普攻)", first)),
        "applies_cc": bool(re.search(r"晕眩|眩晕|击飞|禁锢|恐惧|嘲讽|魅惑|压制|束缚|石化", first)),
        "is_dash": bool(re.search(r"突进|冲刺|闪烁|位移|跃向", first)),
        "cooldown_scales_with_as": bool(slot == "q" and re.search(r"(?:攻击速度|攻速).*(?:缩短|减少).*(?:冷却)", first)),
        "description": str(spell.get("description") or "").strip(),
    }


def main() -> None:
    import requests  # imported lazily so the parsing helpers are testable offline

    history_root = DATA_DIR / "history" / PATCH_VERSION / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    preserved = 0
    sess = requests.Session()
    versions = sess.get("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15).json()
    dd_ver = versions[0]
    dd_champs = sess.get(
        f"https://ddragon.leagueoflegends.com/cdn/{dd_ver}/data/en_US/champion.json",
        timeout=15,
    ).json()["data"]
    dd_by_lower = {k.lower(): v for k, v in dd_champs.items()}

    hl = sess.get(
        "https://game.gtimg.cn/images/lgamem/act/lrlib/js/heroList/hero_list.js",
        timeout=15,
    ).json()["heroList"]

    def _fetch_detail(hid: str) -> tuple[str, dict[str, object]]:
        for attempt in range(4):
            try:
                r = sess.get(f"https://game.gtimg.cn/images/lgamem/act/lrlib/js/hero/{hid}.js", timeout=20)
                r.raise_for_status()
                return hid, r.json()
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Unreachable retry failure for {hid}")

    details = dict(ThreadPoolExecutor(max_workers=8).map(_fetch_detail, hl.keys()))

    CHAMP_DIR.mkdir(parents=True, exist_ok=True)
    KIT_DIR.mkdir(parents=True, exist_ok=True)
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    imported = 0
    icons_to_fetch: list[tuple[str, Path]] = []

    for hid, raw_detail in details.items():
        hero = raw_detail["hero"]  # type: ignore[index]
        poster_key = str(hero.get("poster", "")).split("/")[-1].split("_")[0]  # type: ignore[attr-defined]
        dd_entry = dd_by_lower.get(poster_key.lower())

        slug = _to_snake(dd_entry["id"]) if dd_entry else _to_snake(poster_key or hid)
        if slug in PRESERVED_IDS or _is_hand_verified_kit(KIT_DIR / f"{slug}.json"):
            continue

        en_name = dd_entry["name"] if dd_entry else (poster_key or str(hero["name"]))
        en_title = dd_entry["title"] if dd_entry else str(hero.get("title", ""))
        dd_stats = dd_entry["stats"] if dd_entry else {}

        atk_range = float(dd_stats.get("attackrange", 175.0))
        range_type = "ranged" if atk_range >= 300.0 else "melee"
        base_as = float(dd_stats.get("attackspeed", 0.625))

        roles_cn = hero.get("roles", [])  # type: ignore[attr-defined]
        archetype = "fighter"
        for rc in roles_cn:
            if rc in ROLE_MAP:
                archetype = ROLE_MAP[rc]
                break

        hp_l1 = int(hero.get("hp", 6000000)) / 10000.0  # type: ignore[arg-type]
        hp_pl = int(hero.get("hpperlevel", 1000000)) / 10000.0  # type: ignore[arg-type]
        mp_l1 = int(hero.get("mp", 0)) / 10000.0  # type: ignore[arg-type]
        mp_pl = int(hero.get("mpperlevel", 0)) / 10000.0  # type: ignore[arg-type]
        ad_l1 = int(hero.get("attack", 550000)) / 10000.0  # type: ignore[arg-type]
        ad_pl = int(hero.get("attackperlevel", 35000)) / 10000.0  # type: ignore[arg-type]
        arm_l1 = int(hero.get("armor", 350000)) / 10000.0  # type: ignore[arg-type]
        arm_pl = int(hero.get("armorperlevel", 40000)) / 10000.0  # type: ignore[arg-type]
        mr_l1 = int(hero.get("spellblock", 350000)) / 10000.0  # type: ignore[arg-type]
        mr_pl = int(hero.get("spellblockperlevel", 15000)) / 10000.0  # type: ignore[arg-type]
        ms_l1 = int(hero.get("movespeed", 34500)) / 100.0  # type: ignore[arg-type]
        as_l1_bonus = max(0.0, int(hero.get("attackspeed", 0)) / 10000.0)  # type: ignore[arg-type]
        as_pl = max(0.0, int(hero.get("attackspeedperlevel", 200)) / 10000.0)  # type: ignore[arg-type]
        src_ver = str(raw_detail.get("version", "7.3"))  # type: ignore[attr-defined]

        champ_json = {
            "id": slug,
            "name": en_name,
            "title": en_title,
            "patch_version": PATCH_VERSION,
            "range_type": range_type,
            "resource_type": "mana" if mp_l1 > 0 else "none",
            "base_stats": {
                "level_1": {
                    "health": round(hp_l1, 2),
                    "mana": round(mp_l1, 2),
                    "attack_damage": round(ad_l1, 2),
                    "armor": round(arm_l1, 2),
                    "magic_resist": round(mr_l1, 2),
                    "move_speed": round(ms_l1, 2),
                    "base_attack_speed": round(base_as, 4),
                    "attack_speed_ratio": round(base_as, 4),
                    "base_bonus_attack_speed": round(as_l1_bonus, 4),
                },
                "per_level": {
                    "health": round(hp_pl, 2),
                    "mana": round(mp_pl, 2),
                    "attack_damage": round(ad_pl, 2),
                    "armor": round(arm_pl, 2),
                    "magic_resist": round(mr_pl, 2),
                    "attack_speed": round(as_pl, 4),
                },
            },
            "sources": [
                f"Tencent Official Wild Rift API hero/{hid}.js (version {src_ver})",
                f"Riot Data Dragon {dd_ver} EN metadata & Base Attack Speed",
            ],
            "unverified_notes": [
                f"Auto-imported from Tencent Wild Rift API v{src_ver}; verify any Patch {PATCH_VERSION} micro-adjustments and exact base AS ratio in Practice Tool."
            ],
        }
        champ_text = json.dumps(champ_json, ensure_ascii=False, indent=2)
        preserved += _preserve_previous(CHAMP_DIR / f"{slug}.json", champ_text, history_root)
        (CHAMP_DIR / f"{slug}.json").write_text(champ_text, encoding="utf-8")

        spells = list(raw_detail.get("spells", []))  # type: ignore[arg-type]
        slots = ("passive", "q", "w", "e", "r")
        parsed_spells: dict[str, dict[str, object]] = {}
        for idx, slot in enumerate(slots):
            sp = spells[idx] if idx < len(spells) else {"name": slot.upper(), "detail": []}
            parsed_spells[slot] = _parse_spell(sp, slot, slug)

        kit_json = {
            "champion_id": slug,
            "patch_version": PATCH_VERSION,
            "archetype": archetype,
            **parsed_spells,
            "sources": [f"Tencent Official Wild Rift API hero/{hid}.js (version {src_ver})"],
            "unverified_notes": [
                "Spell ratios & cooldowns extracted automatically from official Wild Rift rank tooltips; complex multi-hit, form-swap, or stack mechanics require bespoke champion modeling and Practice Tool verification."
            ],
        }
        kit_json["unverified_notes"].extend(_audit_notes_for_kit(kit_json))  # type: ignore[union-attr]
        kit_text = json.dumps(kit_json, ensure_ascii=False, indent=2)
        preserved += _preserve_previous(KIT_DIR / f"{slug}.json", kit_text, history_root)
        (KIT_DIR / f"{slug}.json").write_text(kit_text, encoding="utf-8")

        icon_path = ICON_DIR / f"{slug}.png"
        if not icon_path.exists():
            if dd_entry:
                url = f"https://ddragon.leagueoflegends.com/cdn/{dd_ver}/img/champion/{dd_entry['image']['full']}"
            else:
                url = str(hero.get("avatar") or "")
            if url:
                icons_to_fetch.append((url, icon_path))

        imported += 1

    def _dl_icon(pair: tuple[str, Path]) -> None:
        url, dest = pair
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code == 200:
                dest.write_bytes(resp.content)
        except requests.RequestException:
            pass

    if icons_to_fetch:
        list(ThreadPoolExecutor(max_workers=16).map(_dl_icon, icons_to_fetch))

    print(f"Imported {imported} champions (+2 hand-verified = {imported + 2}), downloaded {len(icons_to_fetch)} icons.")
    if preserved:
        print(f"Preserved {preserved} previous file version(s) under {history_root.relative_to(ROOT)}")
    print("Re-run `python scripts/audit_kit_data.py` to refresh the data-quality report.")


if __name__ == "__main__":
    t0 = time.perf_counter()
    main()
    print(f"Done in {time.perf_counter() - t0:.1f}s")
