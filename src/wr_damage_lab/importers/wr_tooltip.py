"""Clause-level parser for Tencent's Chinese Wild Rift ability tooltips.

A tooltip such as Ahri Q

    放出宝珠，沿途造成40魔法伤害（40+45%），随后回收宝珠，返程造成40真实伤害（40+45%）。

contains several *damage clauses*: a number, a damage type and usually a scaling
block in parentheses. The original importer kept one clause per ability and took
its damage type from keyword presence, which mislabelled mixed abilities. This
module finds every clause, keeps each clause's own type and numbers, and decides
conservatively whether it is dealt on every cast:

* the **primary** clause (the one the original importer selected: the first clause
  with a scaling block) is always summed, as before;
* an **extra** clause is summed only if it is in the same sentence and section as
  the primary and nothing in its context makes it situational;
* everything else is kept as a *conditional* component with a ``condition`` tag
  (see ``ComponentCondition``) and the exact source text, and is not summed.

Under-counting a situational clause is preferred to inventing damage. Promoting a
conditional clause to "always" is a manual, cited correction.

Pure functions only: no network, no file access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from wr_damage_lab.champions.generic_kit import ComponentCondition

_TYPE_BY_WORD = {"物理": "physical", "魔法": "magical", "真实": "true"}
_KEYWORD_RE = re.compile(r"(物理|魔法|真实)伤害")
# A damage number: not a percentage, duration or count ("每0.5秒", "3次", "20把", "5层").
_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)(?!\s*[%％\d.秒次层名个码级把枚支颗段倍发])")
_DAMAGE_VERB_RE = re.compile(r"造成|受到|承受|附带|附加")
_CLAUSE_BREAKS = "，,。；;：:！!？?·"
_PAREN_RE = re.compile(r"\s*[（(](?P<inner>[^（）()\n]{1,160})[)）]")
_SENTENCE_END_RE = re.compile(r"[。；;！!？?]")
_SECTION_RE = re.compile(r"(?:^|(?<=[\s。；;·]))(?P<label>[\u4e00-\u9fff&A-Za-z！!\-－—]{1,12})\s*[：:]")
# Section label prefixes ("主动-魔爆：", "松开施放-嘲讽：", "再次点击施放：").
_SECTION_PREFIX_KIND = (
    ("被动", "passive"),
    ("主动", "active"),
    ("松开", "active"),
    ("首次", "first_cast"),
    ("再次", "recast"),
)
_STAT_TOKENS = ("攻击力", "法术强度", "生命值", "护甲", "魔抗", "魔法抗性", "法力值", "+")
# Shield / damage-reduction wording just before a damage keyword (same rule as the kit audit).
_DEFENSIVE_WORDS = ("吸收", "所受", "受到的", "降低", "减少", "免疫", "抵挡", "抵御")
_DEFENSIVE_WINDOW = 10
_NON_CHAMPION_WORDS = ("小兵", "野怪", "防御塔", "建筑")
_UPPER_BOUND_PREFIX_RE = re.compile(r"(?:最多|最高|至多|上限|增至|提升至|增伤至|[~～至])\s*(?:可)?(?:造成)?\s*$")
_PER_TICK_RE = re.compile(r"每\s*(?:\d+(?:\.\d+)?\s*)?秒")
_CONDITIONAL_RE = re.compile(
    r"若|如果|假如|只要|当[^，。]{0,16}时|(?:低于|高于|超过|少于)[^，。]{0,10}时"
    r"|外围|边缘|中心"  # positional: "对位于攻击范围外围的敌人额外造成…真实伤害" (Lillia Q)
)
_ALTERNATE_FORM_RE = re.compile(r"超级|强化|转化为|变身|形态")


@dataclass(frozen=True)
class Clause:
    """One "<number> <type>伤害 (scaling)" clause found in a tooltip."""

    start: int
    end: int
    value: float
    is_percent: bool
    has_number: bool  # False when the clause states no number at all ("造成物理伤害")
    damage_type: str  # physical | magical | true
    paren: str | None  # contents of the scaling block right after the clause, if any
    section: str  # "" | passive | active | first_cast | recast | label:<text>
    sentence: int  # index of the sentence the clause is in
    context: str  # sentence text before the clause (used for condition detection)
    text: str  # the clause itself, including its scaling block

    @property
    def has_scaling_block(self) -> bool:
        return self.paren is not None and any(tok in self.paren for tok in _STAT_TOKENS)


def parse_slash_numbers(raw: str) -> list[float]:
    """'45/50/55/60' -> [45, 50, 55, 60]; ignores non-numeric parts and unit suffixes."""
    out: list[float] = []
    for part in raw.split("/"):
        part = part.strip().rstrip("%％s秒")
        try:
            out.append(float(part))
        except ValueError:
            continue
    return out


def _sections(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = [(0, "")]
    for m in _SECTION_RE.finditer(text):
        label = m.group("label")
        kind = next((k for prefix, k in _SECTION_PREFIX_KIND if label.startswith(prefix)), f"label:{label}")
        out.append((m.end(), kind))
    return out


def _clause_start(text: str, kw_start: int) -> int:
    """Start of the clause ending at ``kw_start``: just after the previous punctuation mark
    that is not inside parentheses (tooltips put numbers and scaling blocks before the
    damage word, e.g. "造成50（50+90%额外攻击力）外加9%目标最大生命值的物理伤害")."""
    depth = 0
    for i in range(kw_start - 1, -1, -1):
        ch = text[i]
        if ch in "）)":
            depth += 1
        elif ch in "（(":
            depth = max(0, depth - 1)
        elif depth == 0 and ch in _CLAUSE_BREAKS:
            return i + 1
    return 0


def _outside_parens(segment: str) -> str:
    out, depth = [], 0
    for ch in segment:
        if ch in "（(":
            depth += 1
            out.append(" ")
        elif ch in "）)":
            depth = max(0, depth - 1)
            out.append(" ")
        else:
            out.append(" " if depth else ch)
    return "".join(out)


def _is_numeric_block(inner: str) -> bool:
    """A scaling block ("40+45%", "130%攻击力"), not a remark ("在10秒内只能…", "随等级成长")."""
    return bool(re.match(r"^\s*\d", inner)) or any(tok in inner for tok in _STAT_TOKENS)


def find_damage_clauses(text: str) -> list[Clause]:
    """All outgoing damage clauses in ``text``, in order. Shield/reduction wording is skipped."""
    sections = _sections(text)
    sentence_starts = [0] + [m.end() for m in _SENTENCE_END_RE.finditer(text)]
    clauses: list[Clause] = []
    prev_end = 0  # a clause never reaches back into the previous one ("20魔法伤害（…）和58物理伤害")
    for m in _KEYWORD_RE.finditer(text):
        window = text[max(0, m.start() - _DEFENSIVE_WINDOW) : m.start()]
        if any(w in window for w in _DEFENSIVE_WORDS) or window.endswith("造成的"):
            prev_end = m.end()  # shield wording, or a reference to damage dealt elsewhere
            continue
        start = min(max(_clause_start(text, m.start()), prev_end), m.start())
        pre = text[start : m.start()]
        bare = _outside_parens(pre)
        # Prefer the number after the last damage verb: "获得额外350攻击距离并造成20额外魔法伤害" -> 20.
        verb_end = max((vm.end() for vm in _DAMAGE_VERB_RE.finditer(bare)), default=0)
        num_m = _NUMBER_RE.search(bare, verb_end) or _NUMBER_RE.search(bare)
        # "115%物理伤害" (percent of AD) only when the percentage directly precedes the keyword.
        pct_m = re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*$", bare)
        is_percent = bool(pct_m) and (num_m is None or num_m.start() >= pct_m.start())
        value = float(pct_m.group(1)) if is_percent else (float(num_m.group(1)) if num_m else 0.0)
        paren = None
        for pm in re.finditer(r"[（(]([^（）()\n]{1,160})[)）]", pre):
            if any(tok in pm.group(1) for tok in _STAT_TOKENS):
                paren = pm.group(1).strip()
                break
        end = m.end()
        if paren is None:
            # Scaling block right after the keyword, or later in the same sentence
            # ("造成魔法伤害，伤害等同于（25+20%额外攻击力+20%法术强度）").
            sent_end_m = _SENTENCE_END_RE.search(text, m.end())
            tail_end = sent_end_m.start() if sent_end_m else len(text)
            if next_kw := _KEYWORD_RE.search(text, m.end()):
                tail_end = min(tail_end, next_kw.start())  # never take the next clause's block
            after = _PAREN_RE.match(text, m.end())
            if after and _is_numeric_block(after.group("inner")):
                paren, end = after.group("inner").strip(), after.end()
            elif num_m is None:
                for pm in re.finditer(r"[（(]([^（）()\n]{1,160})[)）]", text[m.end() : tail_end]):
                    if any(tok in pm.group(1) for tok in _STAT_TOKENS):
                        paren, end = pm.group(1).strip(), m.end() + pm.end()
                        break
        section = [kind for pos, kind in sections if pos <= m.start()][-1]
        sentence = sum(1 for s in sentence_starts if s <= m.start()) - 1
        sent_start = max(sentence_starts[sentence], max(pos for pos, _ in sections if pos <= m.start()))
        prev_end = end
        clauses.append(
            Clause(
                start=start,
                end=end,
                value=value,
                is_percent=is_percent,
                has_number=bool(num_m or pct_m),
                damage_type=_TYPE_BY_WORD[m.group(1)],
                paren=paren,
                section=section,
                sentence=sentence,
                context=text[sent_start : start] + (pre[: num_m.start()] if num_m else ""),
                text=text[start:end].strip(),
            )
        )
    return clauses


def _primary_index(clauses: list[Clause], slot: str) -> int | None:
    """Clause the original importer would have used: the first one with a scaling block.

    For an active ability that has a "主动：" section, its "被动：" clauses are skipped
    (e.g. Blitzcrank R's passive mark must not be the R's main damage). If an active
    ability deals damage only through its passive part (Kalista W), there is no
    primary: casting it deals no damage, and the passive clause is kept as conditional.
    """
    candidates = list(range(len(clauses)))
    if slot != "passive":
        candidates = [i for i in candidates if clauses[i].section != "passive"]
        if not candidates:
            return None  # only the ability's "被动：" part deals damage
    for i in candidates:
        if clauses[i].has_scaling_block:
            return i
    return candidates[0]


def clause_condition(clause: Clause, primary: Clause, *, slot: str) -> str | None:
    """Why ``clause`` may not be dealt together with ``primary`` (None = always dealt)."""
    ctx = clause.context
    if any(w in ctx for w in _NON_CHAMPION_WORDS):
        return ComponentCondition.NON_CHAMPION
    if clause.section == "recast" and primary.section != "recast":
        return ComponentCondition.RECAST
    if slot != "passive" and clause.section == "passive" and primary.section != "passive":
        return ComponentCondition.PASSIVE_EFFECT
    if _UPPER_BOUND_PREFIX_RE.search(ctx[-8:]):
        return ComponentCondition.UPPER_BOUND
    if _PER_TICK_RE.search(ctx):
        return ComponentCondition.PER_TICK
    if _CONDITIONAL_RE.search(ctx):
        return ComponentCondition.CONDITIONAL
    if _ALTERNATE_FORM_RE.search(ctx):
        return ComponentCondition.ALTERNATE_FORM
    if (
        clause.section != primary.section
        or clause.sentence != primary.sentence
        or clause.damage_type == primary.damage_type
    ):
        # Described separately (Ekko Q's return, Darius Q's blade vs handle) or a second number
        # of the same type (Zed Q first target vs others, Nidalee Q min vs max): whether it adds
        # to the primary hit or replaces it cannot be decided from the text alone.
        return ComponentCondition.UNCLASSIFIED
    return None


# --------------------------------------------------------------------------- ratios


def _ratios_from(text: str) -> dict[str, float]:
    """Scaling ratios written as 'N%<stat>' in a scaling block (or a sentence)."""
    r: dict[str, float] = {}
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*额外\s*攻击力", text):
        r["bonus_ad_ratio"] = float(m.group(1)) / 100.0
    elif m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:总\s*)?攻击力", text):
        r["total_ad_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*法术强度", text):
        r["ap_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外|总)?\s*生命值", text):
        r["bonus_hp_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?护甲", text):
        r["armor_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外)?魔法抗性", text):
        r["magic_resist_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:最大)?法力值", text):
        r["mana_ratio"] = float(m.group(1)) / 100.0
    return r


def _paren_base(paren: str) -> tuple[float | None, tuple[float, float] | None]:
    """Leading flat number of a scaling block, and a 'lo-hi' level range if present."""
    m_range = re.match(r"^\s*(\d+(?:\.\d+)?)\s*[-~—至]\s*(\d+(?:\.\d+)?)", paren)
    m_lead = re.match(r"^\s*(\d+(?:\.\d+)?)(?!\s*[%％\d.])", paren)
    rng = (float(m_range.group(1)), float(m_range.group(2))) if m_range else None
    return (float(m_lead.group(1)) if m_lead else None), rng


def _clause_base(clause: Clause, *, slot: str) -> float | None:
    if clause.paren is not None:
        lead, rng = _paren_base(clause.paren)
        if slot == "passive" and rng:
            return rng[0]
        if lead is not None:
            return lead
        if any(tok in clause.paren for tok in _STAT_TOKENS):
            return None  # pure ratio block, e.g. "(130%攻击力)"
    return None if (clause.is_percent or not clause.has_number) else clause.value


def _component_dict(label: str, damage_type: str, base: list[float], ratios: dict[str, float]) -> dict[str, object]:
    return {
        "label": label,
        "damage_type": damage_type,
        "base_damage": base,
        "total_ad_ratio": round(ratios.get("total_ad_ratio", 0.0), 4),
        "bonus_ad_ratio": round(ratios.get("bonus_ad_ratio", 0.0), 4),
        "ap_ratio": round(ratios.get("ap_ratio", 0.0), 4),
        "target_max_hp_ratio": [],
        "target_current_hp_ratio": 0.0,
        "target_missing_hp_ratio": 0.0,
        "max_missing_hp_multiplier": 1.0,
        "bonus_hp_ratio": round(ratios.get("bonus_hp_ratio", 0.0), 4),
        "armor_ratio": round(ratios.get("armor_ratio", 0.0), 4),
        "magic_resist_ratio": round(ratios.get("magic_resist_ratio", 0.0), 4),
        "mana_ratio": round(ratios.get("mana_ratio", 0.0), 4),
        "can_crit": False,
        "applies_on_hit": False,
    }


def _has_numbers(comp: dict[str, object]) -> bool:
    keys = ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio", "bonus_hp_ratio", "armor_ratio", "magic_resist_ratio", "mana_ratio")
    # A component must carry real numbers; a zero placeholder would only hide the gap from the audit.
    return any(float(b) > 0 for b in comp["base_damage"]) or any(float(x) > 0 for x in comp["target_max_hp_ratio"]) or any(  # type: ignore[union-attr]
        float(comp[k]) != 0.0 for k in keys + ("target_current_hp_ratio", "target_missing_hp_ratio")  # type: ignore[arg-type]
    )


# --------------------------------------------------------------------------- main entry


def extract_damage_components(
    detail_ranks: list[str],
    slot: str,
    vari_map: dict[str, str] | None = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Parse per-rank tooltips into ``(components, conditional_components)`` kit dicts.

    ``components`` are dealt on every cast (summed by the calculator); the primary
    component keeps the original importer's numbers but takes the damage type of
    its own clause. Every dict carries ``source_text``; conditional ones carry
    ``condition``.
    """
    vari_map = vari_map or {}
    if not detail_ranks:
        return [], []
    first_text = detail_ranks[0]
    clauses0 = find_damage_clauses(first_text)
    if not clauses0:
        return [], []
    p = _primary_index(clauses0, slot)
    if p is None:
        conditional = []
        for i, c0 in enumerate(clauses0):
            comp = _extra_component(c0, i, slot, [None])
            if _has_numbers(comp):
                comp["condition"] = ComponentCondition.PASSIVE_EFFECT
                conditional.append(comp)
        return [], conditional
    primary0 = clauses0[p]
    per_rank = [find_damage_clauses(t) for t in detail_ranks]
    aligned = [cl if len(cl) == len(clauses0) else None for cl in per_rank]

    # ---- primary component (original importer semantics, clause-scoped type) ----
    base_by_rank: list[float] = []
    target_max_hp_by_rank: list[float] = []
    target_current_hp_ratio = 0.0
    target_missing_hp_ratio = 0.0
    if primary0.paren is not None and primary0.has_scaling_block:
        ratios = _ratios_from(primary0.paren)
    else:
        ratios = _ratios_from(primary0.text)  # the clause only, never unrelated parts of the sentence
        if primary0.is_percent and primary0.damage_type == "physical" and "total_ad_ratio" not in ratios:
            ratios["total_ad_ratio"] = primary0.value / 100.0  # "造成115%物理伤害" = 115% AD
    for r_idx, text in enumerate(detail_ranks):
        cl = aligned[r_idx]
        clause = cl[p] if cl else None
        if clause is not None:
            if slot == "passive" and clause.paren and len(detail_ranks) == 1:
                _, rng = _paren_base(clause.paren)
                if rng:
                    base_by_rank = [rng[0], rng[1]]
            if not (slot == "passive" and len(base_by_rank) == 2):
                b = _clause_base(clause, slot=slot)
                if b is not None:
                    base_by_rank.append(b)
        m_tmax = re.search(
            r"目标(?:最大)?生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?目标最大生命值", text
        )
        if m_tmax:
            target_max_hp_by_rank.append(float(m_tmax.group(1) or m_tmax.group(2)) / 100.0)
        elif r_idx == 0:
            if m := re.search(r"目标(?:当前)生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*目标当前生命值", text):
                target_current_hp_ratio = float(m.group(1) or m.group(2)) / 100.0
            if "~" not in text and "对应" not in text:
                if m := re.search(
                    r"目标已损失生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]|(\d+(?:\.\d+)?)\s*[%％]\s*目标已损失生命值", text
                ):
                    target_missing_hp_ratio = float(m.group(1) or m.group(2)) / 100.0
    if not base_by_rank:
        # Only plain damage fields: never monster caps ("对野怪最大伤害"), ratios or upper limits.
        for v_label, v_raw in vari_map.items():
            if (
                "伤害" in v_label
                and not any(w in v_label for w in _NON_CHAMPION_WORDS + ("最大", "上限", "比例", "最高"))
                and "/" in v_raw
                and "%" not in v_raw
                and "％" not in v_raw
            ):
                if nums := parse_slash_numbers(v_raw):
                    base_by_rank = nums
                    break

    # "基于目标已损失生命值，提升此技能0% ~ 50%的伤害" -> up to x1.5 at 100% missing HP (Kog'Maw R).
    amp_m = re.search(
        r"(?:基于|根据)(?:目标)?已损失生命值[^。；]{0,12}?(?:提升|提高|增加)[^。；]{0,8}?0\s*[%％]\s*[~～至]\s*(\d+(?:\.\d+)?)\s*[%％]\s*的?伤害",
        first_text,
    )
    hp0 = _hp_ratios(primary0.text)
    if not target_max_hp_by_rank and "target_max_hp" in hp0:
        target_max_hp_by_rank = [hp0["target_max_hp"]]
    if target_missing_hp_ratio == 0.0 and "target_missing_hp_ratio" in hp0 and "~" not in first_text:
        target_missing_hp_ratio = hp0["target_missing_hp_ratio"]
    if target_current_hp_ratio == 0.0 and "target_current_hp_ratio" in hp0:
        target_current_hp_ratio = hp0["target_current_hp_ratio"]
    primary = _component_dict(f"{slot}_primary", primary0.damage_type, base_by_rank, ratios)
    primary["target_max_hp_ratio"] = [round(x, 4) for x in target_max_hp_by_rank]
    primary["target_current_hp_ratio"] = round(target_current_hp_ratio, 4)
    primary["target_missing_hp_ratio"] = round(target_missing_hp_ratio, 4)
    primary["can_crit"] = any(k in first_text for k in ("暴击", "视为普通攻击", "可视为普攻"))
    primary["applies_on_hit"] = any(
        k in first_text for k in ("攻击特效", "施加普攻特效", "强化下一次普攻", "下一次普攻")
    )
    if amp_m:
        primary["max_missing_hp_multiplier"] = round(1.0 + float(amp_m.group(1)) / 100.0, 4)
        primary["target_missing_hp_ratio"] = 0.0  # the amplifier replaces a flat missing-HP ratio
    primary["source_text"] = primary0.text

    components: list[dict[str, object]] = [primary] if _has_numbers(primary) else []
    conditional: list[dict[str, object]] = []

    # ---- extra clauses ----
    for i, c0 in enumerate(clauses0):
        if i == p:
            continue
        comp = _extra_component(c0, i, slot, aligned)
        if not _has_numbers(comp):
            continue  # nothing quantitative to record (e.g. "转为受到物理伤害")
        cond = clause_condition(c0, primary0, slot=slot)
        if cond is None:
            components.append(comp)
        else:
            comp["condition"] = cond
            conditional.append(comp)
    return components, conditional


def _hp_ratios(text: str) -> dict[str, float]:
    """Target-HP percentages written inside one clause ("目标16%最大生命值", "12%已损失生命值")."""
    r: dict[str, float] = {}
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?(?:目标)?最大生命值", text):
        r["target_max_hp"] = float(m.group(1)) / 100.0
    elif m := re.search(r"(?:目标|其)(?:的)?最大生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]", text):
        r["target_max_hp"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?(?:目标)?已损失生命值", text):
        r["target_missing_hp_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?(?:目标)?当前生命值", text):
        r["target_current_hp_ratio"] = float(m.group(1)) / 100.0
    return r


def _extra_component(c0: Clause, i: int, slot: str, aligned: list[list[Clause] | None]) -> dict[str, object]:
    base: list[float] = []
    for cl in aligned:
        if cl is None:
            continue
        b = _clause_base(cl[i], slot=slot)
        if b is not None:
            base.append(b)
    if not all(cl is not None for cl in aligned) and base:
        base = base[:1]  # rank texts disagree on clause layout: keep only the rank-1 value
    ratios = _ratios_from(c0.paren) if c0.paren else {}
    if c0.is_percent and c0.damage_type == "physical" and not ratios:
        ratios = {"total_ad_ratio": c0.value / 100.0}
    hp = _hp_ratios(c0.text)
    comp = _component_dict(f"{slot}_{c0.damage_type}_{i + 1}", c0.damage_type, base, ratios)
    if "target_max_hp" in hp:
        comp["target_max_hp_ratio"] = [round(hp["target_max_hp"], 4)]
    for key in ("target_missing_hp_ratio", "target_current_hp_ratio"):
        if key in hp:
            comp[key] = round(hp[key], 4)
    comp["source_text"] = c0.text
    return comp


def parse_mana_costs(spell: dict[str, object], max_rank: int) -> list[float] | None:
    """Per-rank mana costs from the API, or None when the ability does not cost mana.

    The lrlib API exposes ``costtype`` ('MP' for mana), ``costvalue`` (rank-1 cost) and
    usually a ``variType*='MP'`` entry with per-rank values such as '45/50/55/60'.
    """
    if str(spell.get("costtype") or "").strip().upper() != "MP":
        return None
    for i in range(1, 21):
        if str(spell.get(f"variType{i}") or "").strip().upper() == "MP":
            vals = parse_slash_numbers(str(spell.get(f"variValue{i}") or ""))
            if vals:
                return vals[:max_rank]
    try:
        return [float(str(spell.get("costvalue")))]
    except (TypeError, ValueError):
        return None
