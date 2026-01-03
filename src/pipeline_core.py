# src/pipeline_core.py (optional helper)
import pandas as pd

from .tools_odds import fetch_odds_api_player_points_props
from .tools_pp import fetch_prizepicks_lines_csv
from .tools_nba import fetch_team_defense_pace_last15, fetch_player_minutes_stability_last10

def build_edges_board(season: str) -> pd.DataFrame:
    books = fetch_odds_api_player_points_props()
    pp = fetch_prizepicks_lines_csv()

    if books.empty or pp.empty:
        return pd.DataFrame()

    # Only keep DK/FD
    books = books[books["book"].isin(["draftkings", "fanduel"])].copy()

    # Build book lines pivot
    lines = (books.groupby(["player_norm", "market", "book"])["line"]
                  .median()
                  .reset_index())
    pivot = lines.pivot_table(index=["player_norm","market"], columns="book", values="line").reset_index()
    pivot["fair_line"] = pivot[["draftkings","fanduel"]].median(axis=1, skipna=True)

    # Join PP
    df = pivot.merge(pp[["player_norm","market","pp_line"]], on=["player_norm","market"], how="inner")
    df["pp_edge"] = df["fair_line"] - df["pp_line"]

    # Minutes stability
    mins = fetch_player_minutes_stability_last10(df["player_norm"], season=season)
    df = df.merge(mins, on="player_norm", how="left")

    # Simple score
    def edge_score(e):
        if e >= 2.0: return 3
        if e >= 1.5: return 2
        if e >= 1.0: return 1
        return 0

    df["edge_score"] = df["pp_edge"].apply(edge_score)
    df["minutes_risk"] = (df["minutes_last10_std"].fillna(0) > 4).astype(int)
    df["final_score"] = df["edge_score"] - 2*df["minutes_risk"]

    return df.sort_values(["final_score","pp_edge"], ascending=[False, False]).reset_index(drop=True)
