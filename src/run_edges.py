"""
Run market edges WITHOUT CrewAI/LLMs.

Event-safe:
- fair_line computed per (event_id, player_norm)
- adds matchup validation: opponent bottom-5 DRtg (last 15) + pace

Outputs:
- output/edges_board.csv
"""

from dotenv import load_dotenv
load_dotenv()

import pandas as pd
from pathlib import Path

from src.tools_odds import fetch_odds_api_player_points_props
from src.tools_nba import (
    fetch_player_minutes_stability_last10,
    fetch_player_team_map,
    fetch_team_defense_pace_last15_with_ranks,
    normalize_team_name,
)

# ---------------- CONFIG ----------------
SEASON = "2025-26"

BOOKS = ["draftkings", "fanduel", "betmgm"]

MIN_BOOKS_REQUIRED = 2          # props are often sparse; 3 can be too strict
OUTLIER_THRESHOLD = 1.0         # start at 1.0; tighten later
MIN_MINUTES_AVG = 18            # role-player friendly, but avoids deep bench
MIN_SCORE = 2                   # final threshold after matchup scoring

# Matchup scoring weights (tune later)
W_BOTTOM5_DRTG = 2
W_TOP10_PACE = 1

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
# ---------------------------------------


def build_edges_board() -> pd.DataFrame:
    odds = fetch_odds_api_player_points_props(books=BOOKS)
    if odds.empty:
        return pd.DataFrame()

    odds = odds[odds["market"].str.lower() == "points"].copy()

    # 1) Deduplicate within each event/book/player
    g = (
        odds.groupby(
            ["event_id", "commence_time", "home_team", "away_team", "player_norm", "book"],
            as_index=False
        )["line"]
        .median()
    )

    # 2) Require coverage per (event, player)
    coverage = (
        g.groupby(["event_id", "player_norm"])["book"]
        .nunique()
        .reset_index(name="book_count")
    )
    g = g.merge(coverage, on=["event_id", "player_norm"], how="left")
    g = g[g["book_count"] >= MIN_BOOKS_REQUIRED].copy()
    if g.empty:
        return pd.DataFrame()

    # 3) Fair line per (event, player)
    fair = (
        g.groupby(["event_id", "player_norm"], as_index=False)["line"]
        .median()
        .rename(columns={"line": "fair_line"})
    )
    df = g.merge(fair, on=["event_id", "player_norm"], how="left")

    # 4) Outlier deltas
    df["line_delta_vs_fair"] = df["line"] - df["fair_line"]
    df["abs_delta"] = df["line_delta_vs_fair"].abs()

    # 5) Threshold filter
    df = df[df["abs_delta"] >= float(OUTLIER_THRESHOLD)].copy()
    if df.empty:
        return pd.DataFrame()

    # 6) Minutes stability
    mins = fetch_player_minutes_stability_last10(df["player_norm"], season=SEASON)
    if mins is not None and not mins.empty:
        df = df.merge(mins, on="player_norm", how="left")
    else:
        df["minutes_last10_avg"] = None
        df["minutes_last10_std"] = None
        df["last_game_minutes"] = None

    df = df[df["minutes_last10_avg"].fillna(0) >= MIN_MINUTES_AVG].copy()
    if df.empty:
        return pd.DataFrame()

    df["minutes_risk"] = (df["minutes_last10_std"].fillna(0) > 4).astype(int)

    # ---------------- MATCHUP LAYER ----------------
    # 7) Player -> team mapping (best effort)
    pteam = fetch_player_team_map(df["player_norm"])
    if pteam is None or pteam.empty:
        # If this fails, still return market-only output
        df["player_team"] = None
        df["opponent_team"] = None
        df["opp_drtg_last15"] = None
        df["opp_pace_last15"] = None
        df["opp_bottom5_drtg"] = 0
        df["opp_top10_pace"] = 0
    else:
        df = df.merge(pteam, on="player_norm", how="left").rename(columns={"team_name": "player_team"})

        # Normalize team names to match NBA.com team names
        df["home_team_norm"] = df["home_team"].apply(normalize_team_name)
        df["away_team_norm"] = df["away_team"].apply(normalize_team_name)
        df["player_team_norm"] = df["player_team"].apply(normalize_team_name)

        # Determine opponent team based on player team matching home/away
        def opponent(row):
            if row["player_team_norm"] == row["home_team_norm"]:
                return row["away_team"]
            if row["player_team_norm"] == row["away_team_norm"]:
                return row["home_team"]
            return None

        df["opponent_team"] = df.apply(opponent, axis=1)
        df["opponent_team_norm"] = df["opponent_team"].apply(normalize_team_name)
        print("\n[DEBUG] Opponent mapping coverage:")
        print(df[["player_norm","player_team","away_team","home_team","opponent_team"]].head(15))

        print("\n[DEBUG] % opponent_team non-null:", round(df["opponent_team"].notna().mean() * 100, 1), "%")


        # 8) Team defense/pace last 15 with ranks/flags
        tdf = fetch_team_defense_pace_last15_with_ranks(season=SEASON)
        if tdf is None or tdf.empty:
            df["opp_drtg_last15"] = None
            df["opp_pace_last15"] = None
            df["opp_bottom5_drtg"] = 0
            df["opp_top10_pace"] = 0
        else:
            df = df.merge(
                tdf[["team_norm", "drtg_last15", "pace_last15", "bottom5_drtg", "top10_pace"]],
                left_on="opponent_team_norm",
                right_on="team_norm",
                how="left",
            )
            df = df.rename(columns={
                "drtg_last15": "opp_drtg_last15",
                "pace_last15": "opp_pace_last15",
                "bottom5_drtg": "opp_bottom5_drtg",
                "top10_pace": "opp_top10_pace",
            })
            df["opp_bottom5_drtg"] = df["opp_bottom5_drtg"].fillna(0).astype(int)
            df["opp_top10_pace"] = df["opp_top10_pace"].fillna(0).astype(int)

            # DEBUG: find opponent teams that failed to match team stats
            missing = df[
                df["opp_drtg_last15"].isna() & df["opponent_team"].notna()
            ]

            print("\n[DEBUG] Opponent teams not matching team stats (sample):")
            print(missing["opponent_team"].dropna().unique()[:20])


    # 9) Scoring (market + minutes + matchup)
    market_score = (df["abs_delta"] * 2) - (df["minutes_risk"] * 2)
    matchup_score = (df["opp_bottom5_drtg"] * W_BOTTOM5_DRTG) + (df["opp_top10_pace"] * W_TOP10_PACE)

    df["market_score"] = market_score
    df["matchup_score"] = matchup_score
    df["score"] = df["market_score"] + df["matchup_score"]

    # Filter final
    df = df[df["score"] >= MIN_SCORE].copy()
    if df.empty:
        return pd.DataFrame()

    df = df.sort_values(
        ["score", "abs_delta", "commence_time", "player_norm"],
        ascending=[False, False, True, True]
    ).reset_index(drop=True)

    return df[
        [
            "event_id", "commence_time", "away_team", "home_team",
            "player_norm", "player_team", "opponent_team",
            "book", "line", "fair_line",
            "line_delta_vs_fair", "abs_delta",
            "minutes_last10_avg", "minutes_last10_std", "minutes_risk",
            "opp_drtg_last15", "opp_pace_last15", "opp_bottom5_drtg", "opp_top10_pace",
            "market_score", "matchup_score", "score"
        ]
    ]


def main():
    df = build_edges_board()

    if df.empty:
        print("No actionable edges found (after matchup scoring).")
        return

    out_file = OUTPUT_DIR / "edges_board.csv"
    df.to_csv(out_file, index=False)

    print("\nTop Edges (market + matchup):\n")
    print(
        df.head(15)[
            [
                "commence_time", "away_team", "home_team",
                "player_norm", "book",
                "line", "fair_line", "line_delta_vs_fair",
                "opp_bottom5_drtg", "opp_top10_pace",
                "market_score", "matchup_score", "score"
            ]
        ]
    )

    print(f"\nSaved to {out_file.resolve()}")


if __name__ == "__main__":
    main()
