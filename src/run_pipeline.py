#!/usr/bin/env python3
"""
La Liga Player Analytics Automated Pipeline
1. Fetches (or loads cached) 2025-26 & 2026-27 La Liga stats from FotMob JSON links.
2. Cleans raw tables, computes per-90 rates & percentiles, and renders a comparison chart.
3. Merges Real Madrid match fixtures with Vinícius Júnior match logs and runs a
   Mann-Whitney U confounder test on With vs. Without PPG.
"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import time

import matplotlib
matplotlib.use("Agg")  # Headless mode for Linux servers & systemd services
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from mplsoccer import PyPizza
from scipy.stats import mannwhitneyu


RENAME_MAP = {
    "Top scorer": "goals",
    "Assists": "assists",
    "Goals + Assists": "ga",
    "FotMob rating": "rating",
    "Minutes played": "minutes_alt",
    "Expected goals (xG)": "xg",
    "Expected goals (xG) per 90": "xg_p90",
    "xG per 90": "xg_p90",
    "Expected goals on target (xGOT)": "xgot",
    "Expected assist (xA)": "xa",
    "Expected assists (xA)": "xa",
    "Expected assist (xA) per 90": "xa_p90",
    "xA per 90": "xa_p90",
    "xG + xA per 90": "xg_xa_p90",
    "Goals per 90": "goals_p90",
    "Shots per 90": "shots_p90",
    "Shots on target per 90": "sot_p90",
    "Accurate passes per 90": "acc_passes_p90",
    "Big chances created": "big_chances_created",
    "Chances created": "chances_created",
    "Accurate long balls per 90": "long_balls_p90",
    "Line-breaking passes per 90": "line_breaking_p90",
    "Successful dribbles per 90": "dribbles_p90",
    "Big chances missed": "big_chances_missed",
    "Penalties won": "penalties_won",
    "Penalties awarded": "penalties_won",
    "Defensive actions per 90": "def_actions_p90",
    "Defensive contributions per 90": "def_actions_p90",
    "Tackles per 90": "tackles_p90",
    "Interceptions per 90": "interceptions_p90",
    "Clearances per 90": "clearances_p90",
    "Blocks per 90": "blocks_p90",
    "Recoveries per 90": "recoveries_p90",
    "Possession won final 3rd per 90": "final_3rd_won_p90",
    "Fouls committed per 90": "fouls_p90",
}

COUNT_COLS = [
    "goals", "assists", "ga", "penalty_goals", "xg", "xa",
    "big_chances_created", "chances_created", "penalties_won", "big_chances_missed",
]


def fetch_fotmob_season(json_path: Path, season_id: int, save_csv: Path) -> pd.DataFrame:
    """Pull all La Liga stat tables for a given FotMob season ID and merge into one DataFrame."""
    with open(json_path, "r", encoding="utf-8") as f:
        league_data = json.load(f)

    player_stats = league_data["stats"]["players"]
    all_tables = []
    seen = set()
    pen_df = None

    for stat in player_stats:
        stat_name = stat.get("header")
        url = stat.get("fetchAllUrl")
        if not url or not stat_name or stat_name in seen:
            continue

        target_url = re.sub(r"(season[/=])\d+", rf"\g<1>{season_id}", url)
        res = requests.get(target_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)

        if res.status_code == 200:
            rows = res.json().get("TopLists", [{}])[0].get("StatList", [])
            if rows:
                temp = pd.DataFrame(rows)
                id_col = "ParticiantId" if "ParticiantId" in temp.columns else "ParticipantId"

                if ("scorer" in stat_name.lower() or stat_name.lower() == "goals") and "SubStatValue" in temp.columns:
                    pen_df = temp[[id_col, "SubStatValue"]].rename(
                        columns={id_col: "player_id", "SubStatValue": "penalty_goals"}
                    ).drop_duplicates(subset=["player_id"])

                keep = [c for c in [id_col, "ParticipantName", "TeamName", "MinutesPlayed", "MatchesPlayed", "StatValue"] if c in temp.columns]
                temp = temp[keep].rename(columns={
                    id_col: "player_id",
                    "ParticipantName": "player_name",
                    "TeamName": "team",
                    "MinutesPlayed": "minutes",
                    "MatchesPlayed": "matches",
                    "StatValue": stat_name,
                }).drop_duplicates(subset=["player_id"])

                all_tables.append(temp)
                seen.add(stat_name)
        time.sleep(0.15)

    if not all_tables:
        raise RuntimeError(f"Failed to fetch any FotMob stat tables for season {season_id}.")

    df = all_tables[0]
    for nxt in all_tables[1:]:
        new_col = nxt.columns[-1]
        cols = [c for c in ["player_id", "player_name", "team", "minutes", "matches", new_col] if c in nxt.columns]
        df = pd.merge(df, nxt[cols], on="player_id", how="outer", suffixes=("", "_dup"))
        for base in ["player_name", "team", "minutes", "matches"]:
            dup = f"{base}_dup"
            if dup in df.columns:
                df[base] = df[base].combine_first(df[dup])
                df = df.drop(columns=[dup])

    if pen_df is not None:
        df = pd.merge(df, pen_df, on="player_id", how="left")
    else:
        df["penalty_goals"] = 0.0

    df.to_csv(save_csv, index=False)
    return df


def clean_fotmob_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Apply deterministic cleaning, type conversion, and feature engineering."""
    df = raw_df.copy()

    if "player_id" in df.columns:
        df = df.drop_duplicates(subset=["player_id"]).reset_index(drop=True)

    df = df.rename(columns={k: v for k, v in RENAME_MAP.items() if k in df.columns})
    df = df.loc[:, ~df.columns.duplicated()]

    for text_col in ["player_name", "team"]:
        if text_col in df.columns:
            df[text_col] = df[text_col].astype(str).str.strip()

    skip_cols = {"player_id", "player_name", "team"}
    for col in df.columns:
        if col not in skip_cols:
            df[col] = (
                df[col].astype(str)
                .str.replace(",", "", regex=False)
                .str.replace("%", "", regex=False)
            )
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "minutes_alt" in df.columns:
        df["minutes"] = df["minutes"].combine_first(df["minutes_alt"])

    if "penalty_goals" not in df.columns:
        df["penalty_goals"] = 0.0

    for col in COUNT_COLS:
        if col in df.columns:
            df[col] = df[col].fillna(0.0)

    if {"goals", "penalty_goals"}.issubset(df.columns):
        df["np_goals"] = (df["goals"] - df["penalty_goals"]).clip(lower=0)
    if {"goals", "assists"}.issubset(df.columns):
        df["ga"] = df["goals"] + df["assists"]
    if {"np_goals", "assists"}.issubset(df.columns):
        df["np_ga"] = df["np_goals"] + df["assists"]

    mins = df["minutes"]
    for src_col, dst_col in [
        ("ga", "ga_p90"),
        ("np_ga", "np_ga_p90"),
        ("np_goals", "np_goals_p90"),
        ("assists", "assists_p90"),
        ("chances_created", "chances_created_p90"),
        ("big_chances_created", "big_chances_p90"),
    ]:
        if src_col in df.columns:
            df[dst_col] = np.where(mins > 0, (df[src_col] / mins) * 90.0, np.nan)

    if {"xa_p90", "chances_created_p90"}.issubset(df.columns):
        df["xa_per_chance"] = np.where(
            df["chances_created_p90"] > 0,
            df["xa_p90"] / df["chances_created_p90"],
            np.nan,
        )

    return df


def filter_attackers(df: pd.DataFrame, min_minutes: int) -> pd.DataFrame:
    """Filter qualified players using a behavioral attacker threshold."""
    qualified = df[df["minutes"] >= min_minutes].copy()
    mask = pd.Series(False, index=qualified.index)
    if "shots_p90" in qualified.columns:
        mask |= qualified["shots_p90"] >= 1.5
    if "xg_p90" in qualified.columns:
        mask |= qualified["xg_p90"] >= 0.20
    return qualified[mask].copy()


def generate_comparison_pizza(atk_25: pd.DataFrame, atk_26: pd.DataFrame, player_pattern: str, out_chart: Path) -> None:
    """Render an overlaid 2025-26 vs 2026-27 percentile scouting wheel."""
    wheel_cols = [
        ("np_goals_p90", "Non-Penalty\nGoals / 90"),
        ("xg_p90", "Expected Goals\n(xG) / 90"),
        ("shots_p90", "Shots / 90"),
        ("xa_p90", "Expected Assists\n(xA) / 90"),
        ("xa_per_chance", "Chance Quality\n(xA / Chance)"),
        ("dribbles_p90", "Successful\nDribbles / 90"),
        ("final_3rd_won_p90", "Final 3rd\nWins / 90"),
        ("recoveries_p90", "Ball\nRecoveries / 90"),
        ("def_actions_p90", "Defensive\nActions / 90"),
    ]

    m25 = atk_25["player_name"].str.contains(player_pattern, case=False, regex=True, na=False)
    m26 = atk_26["player_name"].str.contains(player_pattern, case=False, regex=True, na=False)

    if not m25.any() or not m26.any():
        raise ValueError(f"Player matching '{player_pattern}' not found in both seasons.")

    labels, pct_25, pct_26 = [], [], []
    for col, label in wheel_cols:
        if col in atk_25.columns and col in atk_26.columns:
            p25 = (atk_25[col].rank(pct=True) * 100)[m25].iloc[0]
            p26 = (atk_26[col].rank(pct=True) * 100)[m26].iloc[0]
            if pd.notna(p25) and pd.notna(p26):
                labels.append(label)
                pct_25.append(int(round(p25)))
                pct_26.append(int(round(p26)))

    baker = PyPizza(
        params=labels,
        background_color="#ffffff",
        straight_line_color="#e5e7eb",
        straight_line_lw=1.2,
        last_circle_lw=1.2,
        other_circle_lw=0.8,
        inner_circle_size=18,
    )

    fig, _ = baker.make_pizza(
        pct_26,
        compare_values=pct_25,
        figsize=(8.8, 9.2),
        param_location=112,
        kwargs_slices=dict(facecolor="#f59e0b", edgecolor="#ffffff", zorder=2, linewidth=1.2),
        kwargs_compare=dict(facecolor="#475569", edgecolor="#ffffff", zorder=2, linewidth=1.2, alpha=0.65),
        kwargs_params=dict(color="#111827", fontsize=10, fontweight="bold", va="center"),
        kwargs_values=dict(
            color="#111827", fontsize=9.5, fontweight="bold", zorder=4,
            bbox=dict(edgecolor="#111827", facecolor="#fef3c7", boxstyle="round,pad=0.2", lw=1),
        ),
        kwargs_compare_values=dict(
            color="#ffffff", fontsize=9, fontweight="bold", zorder=3,
            bbox=dict(edgecolor="#ffffff", facecolor="#475569", boxstyle="round,pad=0.2", lw=1),
        ),
    )

    fig.text(0.5, 0.96, "Vinícius Júnior: Tactical Style Shift (2025–26 vs. 2026–27)",
             size=15, ha="center", fontweight="bold", color="#111827")
    fig.text(0.5, 0.925, "Gold = 2026–27 (450+ min)   |   Slate Gray = 2025–26 (900+ min)",
             size=10.5, ha="center", color="#374151", fontweight="bold")

    fig.savefig(out_chart, dpi=150, bbox_inches="tight")
    plt.close(fig)


def run_match_analysis(rm_path: Path, vini_path: Path, out_csv: Path, ts: str) -> None:
    """LEFT JOIN Real Madrid fixtures with Vini match logs and run Mann-Whitney U test."""
    rm_raw = pd.read_csv(rm_path)
    if "Date" not in rm_raw.columns:
        rm_raw = pd.read_csv(rm_path, header=1)

    vini_raw = pd.read_csv(vini_path)
    if "Date" not in vini_raw.columns:
        vini_raw = pd.read_csv(vini_path, header=1)

    rm_raw["Date"] = pd.to_datetime(rm_raw["Date"], errors="coerce")
    vini_raw["Date"] = pd.to_datetime(vini_raw["Date"], errors="coerce")

    rm_df = rm_raw.dropna(subset=["Date", "Result"]).copy()
    rm_df = rm_df[rm_df["Comp"].str.contains("La Liga|Champions", case=False, na=False)].copy()
    for col in ["GF", "GA"]:
        rm_df[col] = rm_df[col].astype(str).str.extract(r"(\d+)").astype(float)

    vini_keep = [c for c in ["Date", "Min", "Gls", "Ast", "Sh"] if c in vini_raw.columns]
    vini_clean = vini_raw.dropna(subset=["Date"])[vini_keep].drop_duplicates(subset=["Date"]).copy()
    for col in ["Min", "Gls", "Ast", "Sh"]:
        if col in vini_clean.columns:
            vini_clean[col] = pd.to_numeric(vini_clean[col], errors="coerce").fillna(0)

    matches = pd.merge(
        rm_df[["Date", "Comp", "Round", "Venue", "Result", "GF", "GA", "Opponent"]],
        vini_clean.rename(columns={"Min": "vini_min", "Gls": "vini_goals", "Ast": "vini_assists", "Sh": "vini_shots"}),
        on="Date",
        how="left",
    )
    for col in ["vini_min", "vini_goals", "vini_assists", "vini_shots"]:
        if col in matches.columns:
            matches[col] = matches[col].fillna(0)

    matches["points"] = matches["Result"].map({"W": 3, "D": 1, "L": 0})
    matches["vini_clean_status"] = np.where(matches["vini_min"] >= 45, "With Vini (45+ min)", "Without / Cameo (<45 min)")

    pts_with = matches.loc[matches["vini_clean_status"] == "With Vini (45+ min)", "points"]
    pts_without = matches.loc[matches["vini_clean_status"] == "Without / Cameo (<45 min)", "points"]
    _, p_val = mannwhitneyu(pts_with, pts_without, alternative="two-sided")

    matches.to_csv(out_csv, index=False)
    print(
        f"[{ts}] Match Impact (n={len(matches)}): With Vini PPG={pts_with.mean():.2f} (n={len(pts_with)}) | "
        f"Without PPG={pts_without.mean():.2f} (n={len(pts_without)}) | Mann-Whitney p={p_val:.4f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run La Liga player cleaning & analytics pipeline.")
    parser.add_argument("--raw-dir", type=Path, required=True, help="Directory containing FotMob JSON and FBref CSVs")
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory to write cleaned CSVs and charts")
    parser.add_argument("--fetch", action="store_true", help="Force fresh API fetch from FotMob JSON links")
    parser.add_argument("--player", type=str, default=r"vin[íi]cius", help="Regex pattern for target player")
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    json_path = args.raw_dir / "fotmob_laliga_seasons.json"
    raw_25_path = args.raw_dir / "laliga_players_25_26_raw.csv"
    raw_26_path = args.raw_dir / "laliga_players_26_27_raw.csv"

    print(f"[{ts}] Starting La Liga analytics pipeline...")

    if args.fetch or not raw_25_path.exists():
        print(f"[{ts}] Fetching 2025-26 La Liga stats from FotMob (season 27233)...")
        raw_25_df = fetch_fotmob_season(json_path, 27233, raw_25_path)
    else:
        raw_25_df = pd.read_csv(raw_25_path)

    if args.fetch or not raw_26_path.exists():
        print(f"[{ts}] Fetching 2026-27 La Liga stats from FotMob (season 38843)...")
        raw_26_df = fetch_fotmob_season(json_path, 38843, raw_26_path)
    else:
        raw_26_df = pd.read_csv(raw_26_path)

    df_25_clean = clean_fotmob_df(raw_25_df)
    df_26_clean = clean_fotmob_df(raw_26_df)

    atk_25 = filter_attackers(df_25_clean, min_minutes=900)
    atk_26 = filter_attackers(df_26_clean, min_minutes=450)

    out_csv_25 = args.out_dir / f"laliga_25_26_clean_{ts}.csv"
    out_csv_26 = args.out_dir / f"laliga_26_27_clean_{ts}.csv"
    out_chart = args.out_dir / f"vini_style_shift_{ts}.png"

    df_25_clean.to_csv(out_csv_25, index=False)
    df_26_clean.to_csv(out_csv_26, index=False)
    generate_comparison_pizza(atk_25, atk_26, args.player, out_chart)

    print(f"[{ts}] Cleaned 2025-26: {len(df_25_clean)} players ({len(atk_25)} attackers) -> {out_csv_25.name}")
    print(f"[{ts}] Cleaned 2026-27: {len(df_26_clean)} players ({len(atk_26)} attackers) -> {out_csv_26.name}")
    print(f"[{ts}] Saved chart -> {out_chart.name}")

    rm_path = args.raw_dir / "rm_fixtures_25_26.csv"
    vini_path = args.raw_dir / "vini_matchlogs_25_26.csv"
    if rm_path.exists() and vini_path.exists():
        run_match_analysis(rm_path, vini_path, args.out_dir / f"rm_vini_matches_clean_{ts}.csv", ts)

    print(f"[{ts}] Pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
