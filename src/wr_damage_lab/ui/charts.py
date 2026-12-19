"""Interactive Plotly charts styled with a dark Hextech Wild Rift palette."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

_HEXTECH_BG = "rgba(9, 20, 40, 0.85)"
_HEXTECH_GRID = "rgba(200, 155, 60, 0.16)"
_HEXTECH_TEXT = "#F0E6D2"


def _apply_hextech_layout(fig: go.Figure, *, title: str = "", height: int = 360) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(color="#F0B941", size=15)),
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=_HEXTECH_BG,
        font=dict(color=_HEXTECH_TEXT, size=12),
        margin=dict(l=36, r=20, t=42, b=36),
        legend=dict(bgcolor="rgba(9, 20, 40, 0.6)", bordercolor="rgba(200, 155, 60, 0.35)", borderwidth=1),
        xaxis=dict(gridcolor=_HEXTECH_GRID, zerolinecolor=_HEXTECH_GRID),
        yaxis=dict(gridcolor=_HEXTECH_GRID, zerolinecolor=_HEXTECH_GRID),
    )
    return fig


def cumulative_damage_timeline_figure(timeline_df: pd.DataFrame) -> go.Figure:
    """Plot chronological per-event, cumulative damage, and target HP trajectory across combat time."""
    if timeline_df.empty:
        return _apply_hextech_layout(go.Figure(), title="Combat Timeline")

    df = timeline_df.copy()
    df["Cumulative"] = df["Total"].cumsum()
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["Time (s)"],
            y=df["Cumulative"],
            mode="lines+markers",
            name="Cumulative Damage",
            line=dict(color="#F0B941", width=3),
            marker=dict(size=7, color="#F0B941"),
            fill="tozeroy",
            fillcolor="rgba(240, 185, 65, 0.14)",
            text=df["Action"] + " — " + df["Event"],
            hovertemplate="<b>%{text}</b><br>t=%{x:.2f}s<br>Cumulative=%{y:,.1f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["Time (s)"],
            y=df["Total"],
            name="Hit Damage",
            marker_color="#4AA3E0",
            opacity=0.65,
            text=df["Action"],
            hovertemplate="<b>%{text}</b><br>t=%{x:.2f}s<br>Hit=%{y:,.1f}<extra></extra>",
        )
    )
    if "Target HP" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["Time (s)"],
                y=df["Target HP"],
                mode="lines",
                name="Target Remaining HP",
                line=dict(color="#E06C4A", width=2, dash="dash"),
                hovertemplate="t=%{x:.2f}s<br>Target HP=%{y:,.1f}<extra></extra>",
            )
        )
    fig.update_layout(xaxis_title="Combat Time (s)", yaxis_title="Damage / Target HP")
    return _apply_hextech_layout(fig, title="Combat Damage Timeline & Target HP Trajectory", height=360)


def damage_by_action_bar_figure(action_df: pd.DataFrame) -> go.Figure:
    """Stacked bar chart showing Physical / Magical / True damage contribution by ability/action."""
    if action_df.empty:
        return _apply_hextech_layout(go.Figure(), title="Damage Breakdown by Action")
    fig = go.Figure()
    for col, color in (("Physical", "#E06C4A"), ("Magical", "#4AA3E0"), ("True", "#F0E6D2")):
        if col in action_df.columns:
            fig.add_trace(
                go.Bar(
                    x=action_df["Action"],
                    y=action_df[col],
                    name=col,
                    marker_color=color,
                )
            )
    fig.update_layout(barmode="stack", xaxis_title="Action", yaxis_title="Damage")
    return _apply_hextech_layout(fig, title="Ability & Auto-Attack Contribution Breakdown", height=320)


def damage_type_donut_figure(phys: float, mag: float, true_dmg: float) -> go.Figure:
    """Interactive donut chart showing Physical / Magical / True damage split."""
    fig = go.Figure(
        data=[
            go.Pie(
                labels=["Physical", "Magical", "True"],
                values=[max(0.0, phys), max(0.0, mag), max(0.0, true_dmg)],
                hole=0.58,
                marker=dict(colors=["#E06C4A", "#4AA3E0", "#F0E6D2"]),
                textinfo="label+percent",
                hovertemplate="%{label}: %{value:,.1f} (%{percent})<extra></extra>",
            )
        ]
    )
    return _apply_hextech_layout(fig, title="Damage Type Distribution", height=320)


def pareto_frontier_figure(pareto_df: pd.DataFrame) -> go.Figure:
    """Plot candidate builds highlighting non-dominated Pareto-frontier builds."""
    if pareto_df.empty:
        return _apply_hextech_layout(go.Figure(), title="Pareto Frontier: Damage vs. Survivability")

    fig = go.Figure()
    if "Pareto Frontier" in pareto_df.columns:
        dominated = pareto_df[~pareto_df["Pareto Frontier"]]
        frontier = pareto_df[pareto_df["Pareto Frontier"]].sort_values("Average EHP")
    else:
        dominated = pareto_df
        frontier = pd.DataFrame()

    if not dominated.empty:
        fig.add_trace(
            go.Scatter(
                x=dominated["Average EHP"],
                y=dominated["Total Damage"],
                mode="markers",
                name="Evaluated Builds",
                marker=dict(size=9, color="#4AA3E0", opacity=0.55),
                text=dominated["Build"],
                customdata=dominated["Gold"],
                hovertemplate="<b>%{text}</b><br>Avg EHP=%{x:,.0f}<br>Damage=%{y:,.1f}<br>Cost=%{customdata:,}g<extra></extra>",
            )
        )
    if not frontier.empty:
        fig.add_trace(
            go.Scatter(
                x=frontier["Average EHP"],
                y=frontier["Total Damage"],
                mode="lines+markers",
                name="Non-Dominated Pareto Frontier",
                line=dict(color="#F0B941", width=2, dash="dot"),
                marker=dict(size=13, symbol="diamond", color="#F0B941", line=dict(width=1.5, color="#091428")),
                text=frontier["Build"],
                customdata=frontier["Gold"],
                hovertemplate="<b>PARETO OPTIMAL: %{text}</b><br>Avg EHP=%{x:,.0f}<br>Damage=%{y:,.1f}<br>Cost=%{customdata:,}g<extra></extra>",
            )
        )
    fig.update_layout(xaxis_title="Average Effective HP (EHP)", yaxis_title="Total Damage")
    return _apply_hextech_layout(fig, title="Pareto Frontier — Damage vs. Survivability Trade-offs", height=390)


def resistance_curve_figure(curve_df: pd.DataFrame) -> go.Figure:
    """Plot interactive Plotly resistance-scaling curves."""
    if curve_df.empty:
        return _apply_hextech_layout(go.Figure(), title="Resistance Curve")
    reset = curve_df.reset_index()
    melted = reset.melt(id_vars="Resistance", var_name="Metric", value_name="Damage")
    fig = px.line(
        melted,
        x="Resistance",
        y="Damage",
        color="Metric",
        color_discrete_sequence=["#E06C4A", "#4AA3E0", "#F0B941"],
    )
    return _apply_hextech_layout(fig, title="Post-Mitigation Damage vs. Target Resistance", height=370)


def build_comparison_figure(metrics_rows: list[dict[str, object]]) -> go.Figure:
    """Side-by-side grouped Plotly bar comparison for two builds."""
    df = pd.DataFrame(metrics_rows)
    if df.empty:
        return _apply_hextech_layout(go.Figure(), title="Build Comparison")
    fig = px.bar(
        df,
        x="Metric",
        y="Value",
        color="Build",
        barmode="group",
        color_discrete_sequence=["#4AA3E0", "#F0B941"],
    )
    return _apply_hextech_layout(fig, title="Build A vs. Build B Performance Comparison", height=350)


def leaderboard_bar_figure(lb_df: pd.DataFrame, *, metric: str = "Total Damage") -> go.Figure:
    """Horizontal Plotly comparison of top ranked champions."""
    if lb_df.empty or metric not in lb_df.columns:
        return _apply_hextech_layout(go.Figure(), title="Champion Power Ranking")
    top = lb_df.head(15).iloc[::-1]
    fig = go.Figure(
        go.Bar(
            x=top[metric],
            y=top["Champion"],
            orientation="h",
            marker_color="#C89B3C",
            text=top["Style"] if "Style" in top.columns else None,
            hovertemplate="<b>%{y}</b><br>" + metric + "=%{x:,.1f}<br>%{text}<extra></extra>",
        )
    )
    fig.update_layout(xaxis_title=metric, yaxis_title="")
    return _apply_hextech_layout(fig, title=f"Top 15 Champions by {metric}", height=440)


def monte_carlo_distribution_figure(
    samples: list[float],
    *,
    p10: float,
    p50: float,
    p90: float,
    deterministic: float,
) -> go.Figure:
    """Plot histogram of Monte Carlo simulated damage with P10/P50/P90/EV markers."""
    if not samples:
        return _apply_hextech_layout(go.Figure(), title="Monte Carlo Damage Distribution")
    fig = go.Figure(
        data=[
            go.Histogram(
                x=samples,
                nbinsx=min(28, max(8, len(samples) // 8)),
                marker_color="#4AA3E0",
                opacity=0.78,
                name="Simulated Trials",
            )
        ]
    )
    for label, val, col, dash in (
        ("P10", p10, "#E06C4A", "dot"),
        ("Median (P50)", p50, "#F0B941", "solid"),
        ("Deterministic EV", deterministic, "#36B37E", "dash"),
        ("P90", p90, "#C89B3C", "dot"),
    ):
        fig.add_vline(
            x=val,
            line_width=2,
            line_dash=dash,
            line_color=col,
            annotation_text=f"{label}: {val:,.0f}",
            annotation_position="top",
        )
    fig.update_layout(xaxis_title="Total Damage", yaxis_title="Trial Count")
    return _apply_hextech_layout(fig, title="Monte Carlo Stochastic Crit Distribution", height=340)


def multi_scenario_comparison_figure(df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart comparing build damage across Squishy / Bruiser / Tank / Anti-Heal scenarios."""
    if df.empty or "Scenario" not in df.columns:
        return _apply_hextech_layout(go.Figure(), title="Multi-Scenario Stress Test")
    fig = px.bar(
        df,
        x="Scenario",
        y="Total Damage",
        color="Build" if "Build" in df.columns else None,
        barmode="group",
        color_discrete_sequence=["#4AA3E0", "#F0B941"],
    )
    return _apply_hextech_layout(fig, title="Multi-Scenario Damage Benchmark", height=340)


def item_marginal_attribution_figure(attr_df: pd.DataFrame) -> go.Figure:
    """Horizontal bar chart of leave-one-out item damage and EHP deltas."""
    if attr_df.empty or "Item" not in attr_df.columns:
        return _apply_hextech_layout(go.Figure(), title="Marginal Item Contribution")
    ordered = attr_df.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=ordered["Damage Delta"],
            y=ordered["Item"],
            orientation="h",
            name="Damage Delta",
            marker_color="#F0B941",
            hovertemplate="<b>%{y}</b><br>Damage Delta=%{x:+,.1f}<extra></extra>",
        )
    )
    if "EHP Delta" in ordered.columns and (ordered["EHP Delta"].abs() > 1.0).any():
        fig.add_trace(
            go.Bar(
                x=ordered["EHP Delta"],
                y=ordered["Item"],
                orientation="h",
                name="Avg EHP Delta",
                marker_color="#4AA3E0",
                opacity=0.80,
                hovertemplate="<b>%{y}</b><br>Avg EHP Delta=%{x:+,.0f}<extra></extra>",
            )
        )
    fig.update_layout(barmode="group", xaxis_title="Leave-One-Out Delta", yaxis_title="")
    return _apply_hextech_layout(fig, title="Marginal Item Contribution (Leave-One-Out)", height=340)


def combat_sequence_comparison_figure(seq_df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart comparing Total Damage vs. 1.5s Burst across candidate sequences."""
    if seq_df.empty or "Sequence" not in seq_df.columns:
        return _apply_hextech_layout(go.Figure(), title="Combat Sequence Comparison")
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=seq_df["Sequence"],
            y=seq_df["Total Damage"],
            name="Total Damage",
            marker_color="#F0B941",
        )
    )
    if "Burst 1.5s" in seq_df.columns:
        fig.add_trace(
            go.Bar(
                x=seq_df["Sequence"],
                y=seq_df["Burst 1.5s"],
                name="1.5s Burst",
                marker_color="#E06C4A",
            )
        )
    fig.update_layout(barmode="group", xaxis_title="Sequence Archetype", yaxis_title="Damage")
    return _apply_hextech_layout(fig, title="Legal Combat Sequence Comparison", height=340)


def draft_dimension_comparison_figure(points: pd.DataFrame) -> go.Figure:
    """Grouped bars of heuristic points per dimension (columns: Dimension, Draft, Points).

    Points are each dimension's weighted share of the 0-100 heuristic composition score.
    """
    if points.empty:
        return _apply_hextech_layout(go.Figure(), title="Heuristic points by dimension")
    fig = px.bar(points, x="Points", y="Dimension", color="Draft", orientation="h", barmode="group",
                 color_discrete_sequence=["#C89B3C", "#0AC8B9", "#7A8BA6", "#F0E6D2", "#CD5C5C", "#5B8DEF"])
    fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x:.2f} points<extra>%{fullData.name}</extra>")
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title="Points toward the heuristic composition score (not a probability)")
    return _apply_hextech_layout(fig, title="Heuristic points by dimension", height=420)
