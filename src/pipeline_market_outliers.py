import pandas as pd
from typing import List, Optional

from src.tools_odds import fetch_odds_api_player_points_props
from src.tools_nba import fetch_player_minutes_stability_last10


def build_market_outliers_board(
    season: str,
    books_list: Optional[List[str]] = None,
    min_books_required: int = 3,
    line_outlier_threshold: float = 1.0,
    market: str = "points",
) -> pd.DataFrame:
    """
    Event-safe outlier board:
      - Computes fair line per (event_id, player_norm)
      - Flags books whose line deviates from the per-event consensus

    Returns columns:
      event_id, commence_time, home_team, away_team,
      player_norm, book, line, fair_line,
      line_delta_vs_fair, abs_delta,
      minutes_last10_avg, minutes_last10_std, minutes_risk, score
    """

    odds = fetch_odds_api_player_points_props(books=books_list)
    if odds.empty:
        return pd.DataFrame()

    odds = odds[odds["market"].str.lower() == market].copy()

    # --- Deduplicate within each event/book/player ---
    # This prevents odd duplicates from creating drift.
    g = (
        odds.groupby(
            ["event_id", "commence_time", "home_team", "away_team", "player_norm", "book"],
            as_index=False
        )["line"]
        .median()
    )

    # --- Require enough books per (event, player) ---
    coverage = (
        g.groupby(["event_id", "player_norm"])["book"]
        .nunique()
        .reset_index(name="book_count")
    )
    g = g.merge(coverage, on=["event_id", "player_norm"], how="left")
    g = g[g["book_count"] >= min_books_required].copy()

    if g.empty:
        return pd.DataFrame()

    # --- Consensus fair line per (event, player) ---
    fair = (
        g.groupby(["event_id", "player_norm"], as_index=False)["line"]
        .median()
        .rename(columns={"line": "fair_line"})
    )
    df = g.merge(fair, on=["event_id", "player_norm"], how="left")

    # --- Outlier deltas ---
    df["line_delta_vs_fair"] = df["line"] - df["fair_line"]
    df["abs_delta"] = df["line_delta_vs_fair"].abs()

    # --- Threshold filter ---
    df = df[df["abs_delta"] >= float(line_outlier_threshold)].copy()
    if df.empty:
        return pd.DataFrame()

    # --- Minutes stability (player-level, season-wide; okay for now) ---
    mins = fetch_player_minutes_stability_last10(df["player_norm"], season=season)

    # If mins fetch returns empty (API hiccup), keep going
    if mins is None or mins.empty:
        df["minutes_last10_avg"] = None
        df["minutes_last10_std"] = None
    else:
        df = df.merge(mins, on="player_norm", how="left")

    # Risk flag: volatile minutes
    df["minutes_risk"] = (df["minutes_last10_std"].fillna(0) > 4).astype(int)

    # --- Score (simple, tunable) ---
    # Stronger disagreement => higher score
    # Minutes volatility => penalty
    df["score"] = (df["abs_delta"] * 2) - (df["minutes_risk"] * 2)

    # Sort: best first
    df = df.sort_values(
        ["score", "abs_delta", "event_id", "player_norm"],
        ascending=[False, False, True, True]
    ).reset_index(drop=True)

    return df[
        [
            "event_id", "commence_time", "home_team", "away_team",
            "player_norm", "book", "line", "fair_line",
            "line_delta_vs_fair", "abs_delta",
            "minutes_last10_avg", "minutes_last10_std",
            "minutes_risk", "score",
        ]
    ]
