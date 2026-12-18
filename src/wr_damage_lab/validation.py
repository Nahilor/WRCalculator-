"""Phase 5 Validation Laboratory: Level 1-4 verification suite, Relative Error tracking & confidence reporting."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from wr_damage_lab.champions import (
    GenericSkillRanks,
    HweiSkillRanks,
    TargetProfile,
    YoneSkillRanks,
    mechanic_for_champion,
)
from wr_damage_lab.data_loader import ChampionKit, GameDatabase
from wr_damage_lab.engine import (
    CritMode,
    DamageType,
    PenetrationProfile,
    calculate_damage,
    calculate_vamp_healing,
    combine_tenacity,
)
from wr_damage_lab.models import SimulationVerificationReport
from wr_damage_lab.simulator import (
    SimulationOptions,
    parse_combo_string,
    simulate_generic_combo,
    simulate_hwei_combo,
    simulate_yone_combo,
)
from wr_damage_lab.ui.helpers import compute_effective_stats_snapshot


BenchmarkLevel = Literal[
    "Level 1: Mechanics",
    "Level 2: Interactions",
    "Level 3: Simulations",
    "Level 4: Practice Tool",
]


class BenchmarkResult(BaseModel):
    """Single executed verification benchmark with exact Relative Error calculation."""

    id: str
    label: str
    level: BenchmarkLevel
    champion_id: str
    expected: float
    predicted: float
    relative_error_pct: float
    tolerance: float
    passed: bool
    status: Literal["PASS", "DRIFT"]
    verification_tier: str


class RosterVerificationSummary(BaseModel):
    """Summary of mechanical fidelity tiers across the full champion catalog."""

    total_champions: int
    dedicated_kits: list[str] = Field(default_factory=list)
    calibrated_plugins: list[str] = Field(default_factory=list)
    data_driven_fallback: list[str] = Field(default_factory=list)


class ValidationSuiteReport(BaseModel):
    """Aggregate report returned by the Validation Laboratory."""

    patch_version: str
    total_benchmarks: int
    passed_count: int
    failed_count: int
    max_relative_error_pct: float
    mean_relative_error_pct: float
    results: list[BenchmarkResult] = Field(default_factory=list)
    roster_summary: RosterVerificationSummary


def compute_relative_error_pct(predicted: float, observed: float) -> float:
    """Return ``|Predicted - Observed| / |Observed| * 100`` per Spec Section 17."""
    denom = abs(observed)
    if denom <= 1e-9:
        return 0.0 if abs(predicted - observed) <= 1e-9 else 100.0
    return (abs(predicted - observed) / denom) * 100.0


def summarize_roster_verification(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
) -> RosterVerificationSummary:
    """Classify every loaded champion into Dedicated Kit, Calibrated Plugin, or JSON Fallback."""
    dedicated: list[str] = []
    plugins: list[str] = []
    fallback: list[str] = []
    for cid in sorted(db.champions):
        if cid in ("yone", "hwei"):
            dedicated.append(cid)
            continue
        mech = mechanic_for_champion(cid)
        if type(mech).__name__ not in ("ChampionMechanic", "NoSpecialMechanic"):
            plugins.append(cid)
        else:
            fallback.append(cid)
    return RosterVerificationSummary(
        total_champions=len(db.champions),
        dedicated_kits=dedicated,
        calibrated_plugins=plugins,
        data_driven_fallback=fallback,
    )


def format_verification_rows(report: SimulationVerificationReport) -> list[dict[str, str]]:
    """Format a ``SimulationVerificationReport`` into tabular UI/CLI rows."""
    return [
        {
            "Component": c.component,
            "Status": c.status.value,
            "Confidence": c.confidence.value.upper(),
            "Details": c.details,
        }
        for c in report.components
    ]


def _default_benchmark_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "verification" / "practice_tool_benchmarks.json"


def run_validation_laboratory(
    db: GameDatabase,
    kits: dict[str, ChampionKit],
    *,
    benchmark_path: Path | None = None,
) -> ValidationSuiteReport:
    """Execute all Patch 7.3h Level 1-4 benchmarks and compute Relative Error (%) metrics."""
    path = benchmark_path or _default_benchmark_path()
    raw = json.loads(path.read_text(encoding="utf-8"))
    as_cap = db.metadata.system_constants.attack_speed_cap
    crit_mult = db.metadata.system_constants.base_crit_multiplier

    results: list[BenchmarkResult] = []
    for case in raw.get("benchmarks", []):
        cid = str(case["champion_id"])
        kind = str(case["kind"])
        tol = float(case.get("tolerance", 0.01))
        lvl: BenchmarkLevel = case.get("level_tier", "Level 1: Mechanics")  # type: ignore[assignment]
        predicted = 0.0
        observed = 0.0
        passed = False
        rel_err = 0.0

        if kind == "mitigation_physical":
            res = calculate_damage(
                raw_damage=float(case["raw_damage"]),
                damage_type=DamageType.PHYSICAL,
                target_resistance=float(case["armor"]),
            )
            predicted = round(res.final_damage, 4)
            observed = float(case["expected_damage"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "penetration_4step":
            raw_pct_red = case.get("pct_reduction", [])
            pct_red_list = (
                [float(x) for x in raw_pct_red]
                if isinstance(raw_pct_red, list)
                else ([float(raw_pct_red)] if raw_pct_red else [])
            )
            pen = PenetrationProfile(
                pct_reduction=pct_red_list,
                flat_reduction=float(case.get("flat_reduction", 0.0)),
                pct_penetration=list(case.get("pct_penetration", [])),
                flat_penetration=float(case.get("flat_penetration", 0.0)),
            )
            res = calculate_damage(
                raw_damage=float(case["raw_damage"]),
                damage_type=DamageType.PHYSICAL,
                target_resistance=float(case["armor"]),
                penetration=pen,
            )
            predicted = round(res.final_damage, 4)
            observed = float(case["expected_damage"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "yone_crit_cap":
            eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=db.get_items(list(case["items"])),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            predicted = round(eff.effective_crit_chance, 4)  # type: ignore[union-attr]
            observed = float(case["expected_crit_chance"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "yone_crit_overcap_ad":
            eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=db.get_items(list(case["items"])),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            predicted = round(eff.bonus_ad_from_excess_crit, 4)  # type: ignore[union-attr]
            observed = float(case["expected_excess_ad"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "hwei_qe":
            sim = simulate_hwei_combo(
                champion=db.get_champion(cid),
                kit=kits[cid],  # type: ignore[arg-type]
                steps=parse_combo_string("QE"),
                level=int(case["level"]),
                ranks=HweiSkillRanks(q=4, w=4, e=4, r=3),
                target=TargetProfile(max_hp=2500.0, armor=0.0, magic_resist=float(case.get("mr", 0.0))),
                options=SimulationOptions(hwei_qe_lava_seconds=2.5),
            )
            predicted = round(sim.totals.total, 4)
            observed = float(case["expected_damage"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "generic_crit_override":
            eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=db.get_items(list(case["items"])),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            predicted = round(eff.effective_crit_chance, 4)  # type: ignore[union-attr]
            observed = float(case["expected_crit_chance"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "zeri_cap":
            eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=db.get_items(list(case["items"])),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            predicted = round(eff.effective_attack_speed, 4)  # type: ignore[union-attr]
            observed = float(case["expected_max_as"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "tenacity_multiplicative":
            predicted = round(combine_tenacity([float(x) for x in case["values"]]), 4)
            observed = float(case["expected_tenacity"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "generic_combo_true":
            sim = simulate_generic_combo(
                champion=db.get_champion(cid),
                kit=kits[cid],  # type: ignore[arg-type]
                steps=parse_combo_string(str(case["combo"])),
                level=int(case["level"]),
                items=db.get_items(list(case.get("items", []))),
                runes=db.get_runes(list(case.get("runes", []))),
                ranks=GenericSkillRanks(),
                target=TargetProfile(max_hp=float(case.get("target_hp", 3000.0)), armor=100.0, magic_resist=80.0),
            )
            predicted = round(sim.totals.true, 4)
            observed = float(case["expected_true"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "vamp_grievous_wounds":
            predicted = round(
                calculate_vamp_healing(
                    physical_damage=float(case["physical_damage"]),
                    lifesteal=float(case["lifesteal"]),
                    grievous_wounds=float(case["grievous_wounds"]),
                    is_basic_attack=True,
                ),
                4,
            )
            observed = float(case["expected_heal"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "generic_true_min":
            sim = simulate_generic_combo(
                champion=db.get_champion(cid),
                kit=kits[cid],  # type: ignore[arg-type]
                steps=parse_combo_string(str(case["combo"])),
                level=int(case["level"]),
                items=db.get_items(list(case.get("items", []))),
                runes=db.get_runes(list(case.get("runes", []))),
                ranks=GenericSkillRanks(),
                target=TargetProfile(max_hp=float(case.get("target_hp", 3000.0)), armor=100.0, magic_resist=80.0),
            )
            predicted = round(sim.totals.true, 2)
            observed = float(case["expected_min_true"])
            passed = predicted + tol >= observed
            rel_err = 0.0 if passed else compute_relative_error_pct(predicted, observed)
        elif kind == "vladimir_conversion":
            base_eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=(),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            equip_eff = compute_effective_stats_snapshot(
                db.get_champion(cid),
                kits[cid],
                level=int(case["level"]),
                items=db.get_items(list(case["items"])),
                runes=(),
                attack_speed_cap=as_cap,
                base_crit_multiplier=crit_mult,
            )
            # Crimson Pact converts pre-multiplier item AP into +1.50 * AP bonus HP (non-recursive).
            raw_item_hp = sum(i.stats.health for i in db.get_items(list(case["items"])))
            hp_gain = (equip_eff.base_stats.bonus_health - base_eff.base_stats.bonus_health) - raw_item_hp  # type: ignore[union-attr]
            predicted = round(hp_gain, 4)
            observed = round(1.50 * (equip_eff.base_stats.ability_power - base_eff.base_stats.ability_power), 4)  # type: ignore[union-attr]
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "yone_combo_total":
            sim = simulate_yone_combo(
                champion=db.get_champion(cid),
                kit=kits[cid],  # type: ignore[arg-type]
                steps=parse_combo_string(str(case["combo"])),
                level=int(case["level"]),
                items=db.get_items(list(case.get("items", []))),
                runes=db.get_runes(list(case.get("runes", []))),
                ranks=YoneSkillRanks(q=4, w=4, e=4, r=3),
                target=TargetProfile(
                    max_hp=float(case.get("target_hp", 3000.0)),
                    armor=float(case.get("armor", 0.0)),
                    magic_resist=float(case.get("mr", 0.0)),
                ),
                options=SimulationOptions(
                    crit_mode=CritMode.NONE,
                    dynamic_stacking=bool(case.get("dynamic_stacking", False)),
                ),
            )
            predicted = round(sim.totals.total, 4)
            observed = float(case["expected_damage"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)
        elif kind == "generic_combo_total":
            sim = simulate_generic_combo(
                champion=db.get_champion(cid),
                kit=kits[cid],  # type: ignore[arg-type]
                steps=parse_combo_string(str(case["combo"])),
                level=int(case["level"]),
                items=db.get_items(list(case.get("items", []))),
                runes=db.get_runes(list(case.get("runes", []))),
                ranks=GenericSkillRanks(),
                target=TargetProfile(
                    max_hp=float(case.get("target_hp", 3000.0)),
                    armor=float(case.get("armor", 100.0)),
                    magic_resist=float(case.get("mr", 80.0)),
                ),
                options=SimulationOptions(crit_mode=CritMode.EXPECTED),
            )
            predicted = round(sim.totals.total, 2)
            observed = float(case["expected_damage"])
            passed = abs(predicted - observed) <= tol
            rel_err = compute_relative_error_pct(predicted, observed)

        results.append(
            BenchmarkResult(
                id=str(case["id"]),
                label=str(case["label"]),
                level=lvl,
                champion_id=cid,
                expected=observed,
                predicted=predicted,
                relative_error_pct=round(rel_err, 4),
                tolerance=tol,
                passed=passed,
                status="PASS" if passed else "DRIFT",
                verification_tier=str(case.get("status", "verified_formula")),
            )
        )

    passed_n = sum(1 for r in results if r.passed)
    errs = [r.relative_error_pct for r in results]
    return ValidationSuiteReport(
        patch_version=str(raw.get("patch_version", db.metadata.patch_version)),
        total_benchmarks=len(results),
        passed_count=passed_n,
        failed_count=len(results) - passed_n,
        max_relative_error_pct=round(max(errs), 4) if errs else 0.0,
        mean_relative_error_pct=round(sum(errs) / len(errs), 4) if errs else 0.0,
        results=results,
        roster_summary=summarize_roster_verification(db, kits),
    )
