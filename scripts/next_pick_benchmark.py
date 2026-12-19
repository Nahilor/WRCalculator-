"""Best-next-pick scenario benchmark (M4.3). Reproducible; writes docs/NEXT_PICK_BENCHMARK.md.

Each scenario is a realistic champion-select state. For each it records the top picks with their
perspective scores, confidence and coverage, plus checks: availability, response to one more revealed
enemy pick, gap recognition, lane-vs-team distinction, completion viability and explanations. The
"before" column is the M4.1 approach (fill every open position with the full-draft search and read
off the pick at the same position). Timings vary by machine and are reported, not asserted.

    uv run python scripts/next_pick_benchmark.py
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "NEXT_PICK_BENCHMARK.md"

SCENARIOS: list[dict] = [  # type: ignore[type-arg]
    {"id": "engage_enemy", "what": "Strong engage enemy against squishy allies; picking support",
     "allies": {"dragon": "jinx", "mid": "lux"},
     "enemies": [("malphite", "baron"), ("amumu", "jungle"), ("leona", "support"), ("galio", None)],
     "my_position": "support", "reveal": ("nautilus", None)},
    {"id": "dive_enemy", "what": "Heavy dive enemy (Camille, Lee Sin, Zed, Rakan); any open position",
     "allies": {"mid": "ahri", "dragon": "ezreal"},
     "enemies": [("camille", "baron"), ("lee_sin", "jungle"), ("zed", None), ("rakan", "support")],
     "my_position": None, "reveal": ("kalista", "dragon")},
    {"id": "poke_enemy", "what": "Poke enemy (Ezreal, Lux, Karma, Jayce) mostly revealed; we have one pick",
     "allies": {"jungle": "vi"},
     "enemies": [("ezreal", "dragon"), ("lux", "mid"), ("karma", "support"), ("jayce", "baron")],
     "my_position": None, "reveal": ("nidalee", "jungle")},
    {"id": "frontline_enemy", "what": "Heavy frontline enemy (Ornn, Maokai, Sion); picking dragon",
     "allies": {"support": "janna", "mid": "ahri"},
     "enemies": [("ornn", "baron"), ("maokai", "jungle"), ("sion", None)],
     "my_position": "dragon", "reveal": ("jinx", "dragon")},
    {"id": "mobile_enemy", "what": "High-mobility enemy (Fizz, Yasuo, Lee Sin, Kalista)",
     "allies": {"support": "nami"},
     "enemies": [("fizz", "mid"), ("yasuo", "baron"), ("lee_sin", "jungle"), ("kalista", "dragon")],
     "my_position": None, "reveal": ("rakan", "support")},
    {"id": "low_cc_allies", "what": "Our side has almost no crowd control (Fiora, Zed, Vayne)",
     "allies": {"baron": "fiora", "mid": "zed", "dragon": "vayne"},
     "enemies": [("ahri", None), ("jinx", None)],
     "my_position": None, "reveal": ("leona", "support")},
    {"id": "balanced_late", "what": "Last pick: balanced enemy fully revealed; picking support",
     "allies": {"baron": "garen", "jungle": "vi", "mid": "ahri", "dragon": "jinx"},
     "enemies": [("darius", "baron"), ("lee_sin", "jungle"), ("lux", "mid"), ("caitlyn", "dragon"), ("thresh", "support")],
     "my_position": "support", "reveal": None},
    {"id": "first_pick", "what": "Empty draft: first pick, nothing revealed",
     "allies": {}, "enemies": [], "my_position": None, "reveal": ("zed", "mid")},
    {"id": "small_pool_unknowns", "what": "Small pool (one banned), enemy positions all unknown; picking mid",
     "allies": {"support": "leona"}, "enemies": [("zed", None), ("garen", None), ("jinx", None)],
     "my_position": "mid", "pool": ["ahri", "lux", "galio", "yasuo"], "bans": ["yasuo"], "reveal": ("vi", None)},
    {"id": "known_mid_laner", "what": "Early pick with the enemy mid laner already shown (Zed)",
     "allies": {}, "enemies": [("zed", "mid")], "my_position": "mid", "reveal": ("leona", "support")},
]


def _state(sc: dict, extra: tuple[str, str | None] | None = None):  # type: ignore[no-untyped-def]
    from wr_damage_lab.draft.next_pick import DraftState, EnemyPick

    enemies = [*sc["enemies"], *([extra] if extra else [])]
    return DraftState(allies=sc["allies"], enemies=[EnemyPick(champion=c, position=p) for c, p in enemies],
                      bans=set(sc.get("bans", [])), my_position=sc.get("my_position"), pool=sc.get("pool"))


def _before(sc: dict, traits) -> str:  # type: ignore[no-untyped-def]
    """M4.1 approach: fill all open positions with exhaustive search, read the pick at the same position."""
    from wr_damage_lab.draft import DraftRequest, exhaustive_search
    from wr_damage_lab.draft.next_pick import enemy_members

    st = _state(sc)
    res = exhaustive_search(DraftRequest(enemy=enemy_members(st, traits), allies=sc["allies"],
                                         bans=set(sc.get("bans", [])), candidates_per_position=4, results=1), traits)
    picks = res.options[0].picks
    pos = sc.get("my_position") or next(iter(picks))
    return f"{traits[picks[pos]].display_name} ({pos}); tied {res.tied_at_top}"


def build() -> str:
    from wr_damage_lab.draft import load_draft_traits
    from wr_damage_lab.draft.next_pick import recommend_next_pick

    traits = load_draft_traits()
    name = lambda c: traits[c].display_name  # noqa: E731
    recommend_next_pick(_state(SCENARIOS[0]), traits)  # warm the simulator cache so timings compare
    lines: list[str] = []
    w = lines.append
    tops: Counter[str] = Counter()
    seconds, scores, coverages, stabilities, ties = [], [], [], [], []
    conf: Counter[str] = Counter()
    checks_failed: list[str] = []
    rows = []
    agree = 0
    details = []
    for sc in SCENARIOS:
        st = _state(sc)
        t0 = time.perf_counter()
        r = recommend_next_pick(st, traits, results=5)
        secs = time.perf_counter() - t0
        seconds.append(secs)
        ties.append(r.tied_at_top)
        top = r.candidates
        tops[top[0].champion] += 1
        scores += [c.score for c in top]
        coverages += [c.coverage.coverage for c in top]
        conf.update(c.confidence.level for c in top)
        unavailable = st.taken() | st.bans
        ok_avail = all(c.champion not in unavailable and (st.pool is None or c.champion in st.pool) for c in [*top, *r.others])
        if not ok_avail:
            checks_failed.append(f"{sc['id']}: unavailable champion recommended")
        changed, overlap = "n/a", None
        if sc.get("reveal"):
            r2 = recommend_next_pick(_state(sc, sc["reveal"]), traits, results=5)
            a, b = [c.champion for c in top], [c.champion for c in r2.candidates]
            overlap = len(set(a) & set(b)) / 5
            stabilities.append(overlap)
            changed = f"+{name(sc['reveal'][0])}: top {name(a[0])} -> {name(b[0])}, top-5 overlap {overlap:.0%}"
        lane_best = max(top, key=lambda c: c.perspective("lane").score or -1)
        team_best = max(top, key=lambda c: c.perspective("team").score or -1)
        distinct = "yes" if lane_best.champion != team_best.champion or top[0].perspective("lane").score is None else "no"
        expl = all(len(c.explanation) >= 8 and all(c.explanation.values()) for c in top)
        if not expl:
            checks_failed.append(f"{sc['id']}: explanation section empty")
        before = _before(sc, traits)
        agree += before.startswith(f"{name(top[0].champion)} (")
        rows.append((sc, r, secs, changed, distinct, ok_avail, before))
        details.append((sc, r))
    w("# Best next pick: scenario benchmark (generated)")
    w("")
    w("Generated by `scripts/next_pick_benchmark.py`; heuristic next-pick assessments, never win probabilities. "
      "Timings depend on the machine (simulator cache warm).")
    w("")
    w("## Summary")
    w("")
    w(f"- Scenarios: {len(SCENARIOS)}; failed checks: {len(checks_failed)}" + (f" ({'; '.join(checks_failed)})" if checks_failed else ""))
    w(f"- Distinct top picks across scenarios: {len(tops)} of {len(SCENARIOS)} ({', '.join(f'{name(c)} {n}' for c, n in tops.most_common())})")
    w(f"- Top-5 scores: min {min(scores):.1f}, median {statistics.median(scores):.1f}, max {max(scores):.1f}")
    w(f"- Ties at the top: {sum(t > 1 for t in ties)} of {len(SCENARIOS)} scenarios")
    w(f"- Stability when one more enemy pick is revealed: median top-5 overlap {statistics.median(stabilities):.0%} "
      f"(min {min(stabilities):.0%}, max {max(stabilities):.0%})")
    w(f"- Coverage of the top 5: median {statistics.median(coverages):.0%}; confidence {dict(conf)}")
    w(f"- Top pick equals the M4.1 exhaustive full-draft search's pick at the same position: {agree} of {len(SCENARIOS)} "
      "(that search fills every open position and ignores draft order, so disagreement is expected)")
    w(f"- Time per recommendation: median {statistics.median(seconds):.2f} s, max {max(seconds):.2f} s")
    w("")
    w("## Scenarios")
    w("")
    w("| Scenario | Phase | Top 3 (score, team / lane / strategic) | Confidence, coverage | After one more enemy pick | Lane vs team distinct | Before (M4.1 full-draft search) |")
    w("|---|---|---|---|---|---|---|")
    for sc, r, secs, changed, distinct, _, before in rows:
        top3 = "; ".join(
            f"{name(c.champion)} {c.position} {c.score:.1f} ({_f(c.perspective('team').score)} / {_f(c.perspective('lane').score)} / "
            f"{_f(c.perspective('strategic').score)})" for c in r.candidates[:3])
        c0 = r.candidates[0]
        w(f"| {sc['id']}: {sc['what']} | {r.phase} | {top3} | {c0.confidence.level}, {c0.coverage.coverage:.0%} | {changed} | {distinct} | {before} |")
    w("")
    w("## Top recommendation per scenario: why")
    w("")
    for sc, r in details:
        c = r.candidates[0]
        w(f"### {sc['id']}: {name(c.champion)} ({c.position}), {c.score:.1f}")
        w("")
        for key in ("Why this pick", "Remaining draft"):
            for x in c.explanation[key][:3]:
                w(f"- {x}")
        lane_key = next(k for k in c.explanation if k.startswith("Lane"))
        w(f"- {c.explanation[lane_key][0]}")
        w("")
    w("## Limitations of this benchmark")
    w("")
    w("- The scenarios and their expected behaviour were written by the same project that wrote the rules. There is no "
      "match-outcome data to say whether a recommendation wins games.")
    w("- \"Makes sense\" is checked only structurally (availability, gaps named, lane vs team distinct, explanations "
      "present). Judging whether a pick is *good* needs a human Wild Rift player.")
    w("- Stability is measured against one added enemy pick per scenario; a low overlap is expected when the new pick "
      "reveals the laner or triggers a response rule.")
    w("- The weights were not tuned on these scenarios.")
    lead, n = tops.most_common(1)[0]
    if n > len(SCENARIOS) // 2:
        w(f"- {name(lead)} tops {n} of {len(SCENARIOS)} scenarios. Reported, not tuned away.")
    w("- D-024 (disengage is not self-escape; kill threat counts each ability once) moved Maokai from 7 of 10 top "
      "picks to the counts above; see DECISIONS.md D-024 for the attribution. No weight was changed.")
    return "\n".join(lines) + "\n"


def _f(x: float | None) -> str:
    return "?" if x is None else f"{x:.0f}"


def main() -> int:
    text = build()
    OUT.write_bytes(text.encode("utf-8"))
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
