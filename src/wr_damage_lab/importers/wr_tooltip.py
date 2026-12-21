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


# "1.2%（1.2+0.4%法术强度）最大生命值": a percentage followed by a block that restates it and adds a tiny
# per-stat growth. The old parser read the block as the scaling (base 1.2, 0.4% AP): KNOWN_ISSUES D15.
_PCT_GROWTH_AFTER_PCT_RE = re.compile(r"(\d+(?:\.\d+)?\s*[%％])\s*[（(]\s*\d+(?:\.\d+)?\s*[%％]?\s*\+[^（）()]*[)）]")
# The same block written after the damage word ("造成55加上目标2%最大生命值的魔法伤害（2%+0.01%法术强度）"): dropped.
_PCT_GROWTH_AFTER_DAMAGE_RE = re.compile(r"(伤害)\s*[（(]\s*\d+(?:\.\d+)?\s*[%％]\s*\+[^（）()]*[)）]")
# Or standing in for the percentage ("造成（2.5%+2%法术强度）目标最大生命值的魔法伤害"): keeps its percentage.
_PCT_GROWTH_BLOCK_RE = re.compile(r"[（(]\s*(\d+(?:\.\d+)?\s*[%％])\s*\+[^（）()]*[)）]")


def _sub_mapped(pattern: re.Pattern[str], repl: str, text: str, pos: list[int]) -> tuple[str, list[int], int]:
    """``pattern.sub`` that also carries, for every output character, its index in the original text."""
    out: list[str] = []
    new_pos: list[int] = []
    last, n = 0, 0
    for m in pattern.finditer(text):
        out.append(text[last : m.start()])
        new_pos.extend(pos[last : m.start()])
        rep = m.expand(repl)
        out.append(rep)
        if m.re.groups and rep == m.group(1):
            new_pos.extend(pos[m.start(1) : m.end(1)])  # a kept group keeps its own positions
        else:
            new_pos.extend([pos[m.start()]] * (len(rep) - 1) + [pos[m.end() - 1]])  # whole match stands behind it
        last, n = m.end(), n + 1
    out.append(text[last:])
    new_pos.extend(pos[last:])
    return "".join(out), new_pos, n


def normalize_tooltip_mapped(text: str) -> tuple[str, list[int], list[str]]:
    """``normalize_tooltip`` plus, for each output character, its index in the official text (provenance)."""
    pos = list(range(len(text)))
    notes: list[str] = []
    out, pos, n1 = _sub_mapped(_PCT_GROWTH_AFTER_PCT_RE, r"\1", text, pos)
    out, pos, n2 = _sub_mapped(_PCT_GROWTH_AFTER_DAMAGE_RE, r"\1", out, pos)
    out, pos, n3 = _sub_mapped(_PCT_GROWTH_BLOCK_RE, r"\1", out, pos)
    if n1 or n2 or n3:
        notes.append("percent-of-health growth per stat point (e.g. +0.02% per bonus armour) is not modelled")
    out, pos, n4 = _sub_mapped(re.compile("armour_ratio"), "护甲", out, pos)
    if n4:
        notes.append("the official tooltip prints the placeholder 'armour_ratio'; read as armour")
    return out, pos, notes


def original_span(official: str, pos: list[int], start: int, end: int) -> str:
    """The official text behind normalized characters ``start:end`` (verbatim, for ``source_text``)."""
    if not pos or start >= end:
        return official[start:end]
    a = pos[min(start, len(pos) - 1)]
    b = pos[min(end, len(pos)) - 1] + 1
    return official[a:b].strip()


def normalize_tooltip(text: str) -> tuple[str, list[str]]:
    """Rewrite official tooltip quirks the clause parser cannot read, and say what was rewritten.

    * a percent-of-health whose percentage grows with a stat ("8%（8%+0.02%额外护甲）目标最大生命值")
      keeps the percentage; the per-stat growth is dropped (not modelled, reported);
    * the literal placeholder ``armour_ratio`` that some official tooltips print is armour.
    """
    notes: list[str] = []
    out, n1 = _PCT_GROWTH_AFTER_PCT_RE.subn(r"\1", text)
    out, n2 = _PCT_GROWTH_AFTER_DAMAGE_RE.subn(r"\1", out)
    out, n3 = _PCT_GROWTH_BLOCK_RE.subn(r"\1", out)
    if n1 or n2 or n3:
        notes.append("percent-of-health growth per stat point (e.g. +0.02% per bonus armour) is not modelled")
    if "armour_ratio" in out:
        out = out.replace("armour_ratio", "护甲")
        notes.append("the official tooltip prints the placeholder 'armour_ratio'; read as armour")
    return out, notes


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


def _ratios_from(text: str, *, block: bool = True) -> dict[str, float]:
    """Scaling ratios written as 'N%<stat>' in a scaling block (``block``) or in a clause's own text."""
    r: dict[str, float] = {}
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*额外\s*攻击力", text):
        r["bonus_ad_ratio"] = float(m.group(1)) / 100.0
    elif m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:总\s*)?攻击力", text):
        r["total_ad_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*法术强度", text):
        r["ap_ratio"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:额外|总)?\s*生命值", text):
        r["bonus_hp_ratio"] = float(m.group(1)) / 100.0
    elif m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*额外\s*(?=[+＋)）]|$)", text):
        # A bare "额外" ("60+15%额外", Shen E): bonus health in these tooltips; Ryze's is bonus mana and is
        # remapped by the importer. Inferred, so the importer adds a kit note (D-025).
        r["bonus_hp_ratio"] = float(m.group(1)) / 100.0
        r["_bare_bonus"] = 1.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*自身最大生命值", text):
        r["max_hp_ratio"] = float(m.group(1)) / 100.0  # explicitly the caster's own ("6%自身最大生命值", Gnar E)
    elif block and "目标" not in text and "其" not in text and (
        m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*最大生命值", text)
    ):
        r["max_hp_ratio"] = float(m.group(1)) / 100.0  # inside a scaling block: the caster's (Vladimir E)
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
        "max_hp_ratio": round(ratios.get("max_hp_ratio", 0.0), 4),
        "armor_ratio": round(ratios.get("armor_ratio", 0.0), 4),
        "magic_resist_ratio": round(ratios.get("magic_resist_ratio", 0.0), 4),
        "mana_ratio": round(ratios.get("mana_ratio", 0.0), 4),
        "can_crit": False,
        "applies_on_hit": False,
    }


def _has_numbers(comp: dict[str, object]) -> bool:
    keys = ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio", "bonus_hp_ratio", "max_hp_ratio", "armor_ratio",
            "magic_resist_ratio", "mana_ratio")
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
    official0 = detail_ranks[0]
    norm = [normalize_tooltip_mapped(t) for t in detail_ranks]
    detail_ranks = [t for t, _, _ in norm]
    pos0 = norm[0][1]
    notes = sorted({n for _, _, ns in norm for n in ns})
    first_text = detail_ranks[0]

    def quote(c: Clause) -> str:
        return original_span(official0, pos0, c.start, c.end)

    clauses0 = find_damage_clauses(first_text)
    if not clauses0:
        return [], []
    p = _primary_index(clauses0, slot)
    if p is None:
        conditional = []
        for i, c0 in enumerate(clauses0):
            comp = _extra_component(c0, i, slot, [None])
            comp["source_text"] = quote(c0)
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
        ratios = _ratios_from(primary0.text, block=False)  # the clause only, never unrelated parts of the sentence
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
    hp0 = _hp_ratios(_target_hp_text(primary0))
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
    primary["source_text"] = quote(primary0)
    _add_rank_ratios(primary, [cl[p] if cl else None for cl in aligned], ratios)
    _mark_bare_ratio(primary, primary0, ratios)

    components: list[dict[str, object]] = [primary] if _has_numbers(primary) or "_bare_ratio" in primary else []
    conditional: list[dict[str, object]] = []

    # ---- extra clauses ----
    for i, c0 in enumerate(clauses0):
        if i == p:
            continue
        comp = _extra_component(c0, i, slot, aligned)
        comp["source_text"] = quote(c0)
        if not _has_numbers(comp):
            continue  # nothing quantitative to record (e.g. "转为受到物理伤害")
        cond = clause_condition(c0, primary0, slot=slot)
        if cond is None:
            components.append(comp)
        else:
            comp["condition"] = cond
            conditional.append(comp)
    components, conditional = _use_stated_total(components, conditional, primary0)
    if notes and (components or conditional):
        (components + conditional)[0].setdefault("_notes", []).extend(notes)  # type: ignore[union-attr]
    return components, conditional


def _target_hp_text(clause: Clause) -> str:
    """Clause text for target-health percentages: a scaling block without "目标"/"其" is the caster's own
    stats ("（30+35%法术强度+3%最大生命值）" is Vladimir's health), so it is left out."""
    if clause.paren and clause.has_scaling_block and "目标" not in clause.paren and "其" not in clause.paren:
        return clause.text.replace(clause.paren, "")
    return clause.text


def _add_rank_ratios(comp: dict[str, object], rank_clauses: list[Clause | None], ratios: dict[str, float]) -> None:
    """``ratio_by_rank`` for ratios that differ between the official per-rank tooltips (D32, D-025)."""
    if len(rank_clauses) < 2 or any(c is None or not c.paren for c in rank_clauses):
        return
    per_rank = [_ratios_from(c.paren) for c in rank_clauses if c is not None and c.paren]
    by_rank: dict[str, list[float]] = {}
    for key in ratios:
        if key.startswith("_"):
            continue
        vals = [r.get(key) for r in per_rank]
        if all(v is not None for v in vals) and len({round(float(v), 4) for v in vals}) > 1:  # type: ignore[arg-type]
            by_rank[key] = [round(float(v), 4) for v in vals]  # type: ignore[arg-type]
    if by_rank:
        comp["ratio_by_rank"] = by_rank


_BARE_PCT_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*\+\s*(\d+(?:\.\d+)?)\s*[%％]\s*$")


def _mark_bare_ratio(comp: dict[str, object], clause: Clause, ratios: dict[str, float]) -> None:
    """A ratio written without a stat ("（40+45%）", Ahri Q). The stat is not stated, so the parser only
    records it; the importer resolves it from level-1 arithmetic or the kit's own ratios, or leaves it out
    (D-025)."""
    if ratios.get("_bare_bonus"):
        lead, _ = _paren_base(clause.paren or "")
        comp["_bare_bonus"] = {"base": lead if lead is not None else 0.0, "shown": clause.value,
                               "has_number": clause.has_number}
    if ratios or not clause.paren:
        return
    if m := _BARE_PCT_RE.match(clause.paren):
        comp["_bare_ratio"] = {"pct": float(m.group(2)) / 100.0, "base": float(m.group(1)), "shown": clause.value}


def _use_stated_total(
    components: list[dict[str, object]], conditional: list[dict[str, object]], primary0: Clause
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """A per-tick hit followed by its stated total ("每0.25秒造成30（30+10%法术强度），最多造成600"):
    the total is what the ability deals over its full duration, with the tick's ratios scaled by
    total / tick. The tick is kept as a ``per_tick`` conditional for provenance (D-025)."""
    if not components or components[0].get("label", "").endswith("_primary") is False:  # type: ignore[union-attr]
        return components, conditional
    tick = components[0]
    if not _PER_TICK_RE.search(primary0.context + primary0.text):
        return components, conditional
    total = next((c for c in conditional if c.get("condition") == ComponentCondition.UPPER_BOUND
                  and c["damage_type"] == tick["damage_type"] and c["base_damage"]), None)
    t_base, s_base = list(tick["base_damage"]), list(total["base_damage"]) if total else []  # type: ignore[arg-type]
    if total is None or not t_base or not s_base or any(float(b) <= 0 for b in t_base):
        return components, conditional
    if any(float(total.get(k, 0.0) or 0.0) for k in ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio")):
        return components, conditional  # the total states its own scaling: not a plain sum of ticks
    n = min(len(t_base), len(s_base))
    scales = [float(s_base[i]) / float(t_base[i]) for i in range(n)]
    new = dict(tick)
    new["base_damage"] = s_base
    # source_text stays the tick's official clause (with its scaling); the total is named in the note.
    by_rank: dict[str, list[float]] = {}
    for key in ("total_ad_ratio", "bonus_ad_ratio", "ap_ratio", "bonus_hp_ratio", "max_hp_ratio", "armor_ratio",
                "magic_resist_ratio", "mana_ratio"):
        if not tick.get(key):
            continue
        base_vals = tick.get("ratio_by_rank", {}).get(key) or [float(tick[key])] * n  # type: ignore[union-attr]
        vals = [round(float(base_vals[min(i, len(base_vals) - 1)]) * scales[i], 4) for i in range(n)]
        new[key] = vals[0]
        if len(set(vals)) > 1:
            by_rank[key] = vals
    new.pop("ratio_by_rank", None)
    if by_rank:
        new["ratio_by_rank"] = by_rank
    new.setdefault("_notes", []).append(  # type: ignore[union-attr]
        "per-tick damage replaced by the tooltip's stated total (full duration assumed), ratios scaled by "
        f"total/tick = {scales[0]:g}; total clause: {total.get('source_text', '')}"
    )
    tick_c = dict(tick)
    tick_c["label"] = f"{tick['label']}_tick"
    tick_c["condition"] = ComponentCondition.PER_TICK
    return [new, *components[1:]], [tick_c, *[c for c in conditional if c is not total]]


def _hp_ratios(text: str) -> dict[str, float]:
    """Target-HP percentages written inside one clause ("目标16%最大生命值", "12%已损失生命值")."""
    r: dict[str, float] = {}
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?(?:目标)?最大生命值", text):
        r["target_max_hp"] = float(m.group(1)) / 100.0
    elif m := re.search(r"(?:目标|其)(?:的)?最大生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]", text):
        r["target_max_hp"] = float(m.group(1)) / 100.0
    if m := re.search(r"(\d+(?:\.\d+)?)\s*[%％]\s*(?:的)?(?:目标)?已损失生命值", text):
        r["target_missing_hp_ratio"] = float(m.group(1)) / 100.0
    elif m := re.search(r"已损失生命值(?:的)?\s*(\d+(?:\.\d+)?)\s*[%％]", text):
        r["target_missing_hp_ratio"] = float(m.group(1)) / 100.0  # "相当于已损失生命值3%的魔法伤害" (Ekko W)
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
    hp = _hp_ratios(_target_hp_text(c0))
    comp = _component_dict(f"{slot}_{c0.damage_type}_{i + 1}", c0.damage_type, base, ratios)
    _add_rank_ratios(comp, [cl[i] if cl is not None else None for cl in aligned], ratios)
    _mark_bare_ratio(comp, c0, ratios)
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


# ---- heals and shields (D-026) ------------------------------------------------------------------------
_SCALE_BLOCK = r"\s*[（(](?P<block>[^（）()]{1,120})[)）]"
_UTILITY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # "对一名我方英雄进行50生命值（50+55%法术强度）的治疗" (Soraka W); "回复35生命值（35+20%法术强度）" (Sona W)
    ("heal", re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*(?:点)?生命值" + _SCALE_BLOCK)),
    # "给自身回复13（7+10%攻击力+40%法术强度）生命值" (Xin Zhao passive)
    ("heal", re.compile(r"(?:回复|治疗|恢复)\s*(?P<n>\d+(?:\.\d+)?)" + _SCALE_BLOCK + r"\s*(?:点)?(?:的)?生命")),
    # "可吸收80伤害（80+50%法术强度）的护盾" (Janna E); "可以免受50伤害（50+30%法术强度）的护盾" (Seraphine W)
    ("shield", re.compile(r"(?:吸收|免受)\s*(?:额外)?\s*(?P<n>\d+(?:\.\d+)?)\s*(?:点)?伤害" + _SCALE_BLOCK)),
    # "获得可吸收80伤害的护盾（80+40%法术强度）" (Yuumi E)
    ("shield", re.compile(r"吸收\s*(?P<n>\d+(?:\.\d+)?)\s*(?:点)?伤害的护盾" + _SCALE_BLOCK)),
    # "为一名我方英雄提供60护盾（60+65%法术强度）" (Karma E)
    ("shield", re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*(?:点)?护盾(?:值)?" + _SCALE_BLOCK)),
    # "可吸收105（35+15%损失生命值）伤害的护盾" (Olaf E)
    ("shield", re.compile(r"吸收\s*(?P<n>\d+(?:\.\d+)?)" + _SCALE_BLOCK + r"\s*(?:点)?(?:的)?伤害")),
    # "护盾值最大为50(50+55%法术强度)" (Soraka W overflow)
    ("shield", re.compile(r"护盾值(?:最大)?为\s*(?P<n>\d+(?:\.\d+)?)" + _SCALE_BLOCK)),
)
_HEAL_WORD_RE = re.compile(r"治疗|回复|恢复")
_ALLY_RE = re.compile(r"我方|友方|友军|队友|盟友")
_SELF_RE = re.compile(r"自身|自己")
_UTIL_CONDITIONAL_RE = re.compile(r"溢出|最多|最高|至多|最大为|上限|提升至|增至")
_UTIL_FORM_RE = re.compile(r"梵咒")  # Karma's Mantra-empowered cast: needs R first
_BARE_TRAILING_PCT_RE = re.compile(r"[+＋]\s*(\d+(?:\.\d+)?)\s*[%％]\s*(?=[+＋]|$)")  # "75+40%法术强度+10%"
_BARE_MAX_RE = re.compile(r"^\s*\d+(?:\.\d+)?\s*\+\s*(\d+(?:\.\d+)?)\s*[%％]\s*最大\s*$")
_STAT_PCT_RE = re.compile(r"\d+(?:\.\d+)?\s*[%％]\s*([\u4e00-\u9fff]*)")


def _sentence_around(text: str, start: int, end: int) -> str:
    a = max((m.end() for m in _SENTENCE_END_RE.finditer(text, 0, start)), default=0)
    m = _SENTENCE_END_RE.search(text, end)
    return text[a : m.start() if m else len(text)]


def _utility_matches(text: str) -> list[tuple[str, re.Match[str]]]:
    """Heal/shield amounts with a scaling block, in text order, each span claimed once."""
    found: list[tuple[str, re.Match[str]]] = []
    for kind, pat in _UTILITY_PATTERNS:
        for m in pat.finditer(text):
            if any(m.start() < o.end() and o.start() < m.end() for _, o in found):
                continue
            sentence = _sentence_around(text, m.start(), m.end())
            if kind == "heal" and (not _HEAL_WORD_RE.search(sentence) or "伤害" in m.group(0)):
                continue  # a health stat or a damage number, not a heal
            if kind == "shield" and "护盾" not in sentence:
                continue
            found.append((kind, m))
    return sorted(found, key=lambda km: km[1].start())


def extract_utility(detail_ranks: list[str], slot: str) -> tuple[list[dict[str, object]], list[str]]:
    """Heals and shields in an ability's rank tooltips: (utility dicts, kit notes).

    Ratios come from the scaling block, base amounts from each rank's block. A block stat the
    ratio parser does not know (e.g. missing health) is left out and noted, never guessed.
    """
    if not detail_ranks:
        return [], []
    official0 = detail_ranks[0]
    norm = [normalize_tooltip_mapped(t) for t in detail_ranks]
    texts = [t for t, _, _ in norm]
    pos0 = norm[0][1]
    per_rank = [_utility_matches(t) for t in texts]
    out: list[dict[str, object]] = []
    notes: list[str] = []
    for i, (kind, m) in enumerate(per_rank[0]):
        block = m.group("block")
        lead, _ = _paren_base(block)
        ratios = _ratios_from(block)
        bare: dict[str, float] = {}
        if ratios.pop("_bare_bonus", None):
            bare["_bare_bonus"] = ratios["bonus_hp_ratio"]
        if mb := _BARE_MAX_RE.match(block):
            bare["_bare_max"] = float(mb.group(1)) / 100.0  # "70+11%最大" (Nautilus W): resolved by the importer
        elif not ratios and (mb := _BARE_PCT_RE.match(block)):
            bare["_bare_pct"] = float(mb.group(2)) / 100.0  # "45+45%" (Zilean W): resolved by the importer
        elif mb := _BARE_TRAILING_PCT_RE.search(block):
            bare["_bare_pct"] = float(mb.group(1)) / 100.0  # "75+40%法术强度+10%" (Sion W): resolved by the importer
        if lead is None and not ratios and not bare:
            continue  # "（随等级成长）": scales with level only, no per-rank number to read
        base: list[float] = []
        for rank_matches in per_rank:
            if len(rank_matches) == len(per_rank[0]) and rank_matches[i][0] == kind:
                b, _ = _paren_base(rank_matches[i][1].group("block"))
                base.append(b if b is not None else 0.0)
        if len(base) != len(per_rank):
            base = [lead or 0.0]
            notes.append(f"{slot.upper()} {kind}: rank tooltips do not align; rank-1 amount used for every rank")
        sentence = _sentence_around(texts[0], m.start(), m.end())
        ally, own = bool(_ALLY_RE.search(sentence)), bool(_SELF_RE.search(sentence))
        target = "self_and_ally" if ally and own else ("ally" if ally else "self")
        before = texts[0][max(0, m.start() - 12) : m.start()]
        conditional = bool(
            _UTIL_CONDITIONAL_RE.search(before) or _CONDITIONAL_RE.search(sentence) or _ALTERNATE_FORM_RE.search(sentence)
            or _UTIL_FORM_RE.search(sentence)
        )
        known = {"法术强度", "攻击力", "额外攻击力", "生命值", "额外生命值", "最大生命值", "自身最大生命值", "额外", "最大"}
        unknown = [s for s in _STAT_PCT_RE.findall(block) if s and s not in known]
        if unknown:
            notes.append(f"[unknown] {slot.upper()} {kind}: scaling with {'、'.join(sorted(set(unknown)))} not modelled "
                         f"('{block}'); only the parsed part is used (D-026)")
        bare["_shown"] = float(m.group("n"))  # level-1 amount, for the importer's arithmetic checks
        dup = next((u for u in out if u["kind"] == kind and u["base"] == base
                    and all(u.get(k) == v for k, v in ratios.items())), None)
        if dup is not None:  # the same amount written for two cast modes (Milio W: self cast / ally cast)
            dup["target"] = "self_and_ally" if dup["target"] != target else target
            continue
        out.append({
            "kind": kind,
            "target": target,
            "base": base,
            **ratios,
            **bare,
            "conditional": conditional,
            "source": "tencent_7.3",
            "source_text": original_span(official0, pos0, m.start(), m.end()),
        })
    return out, notes
