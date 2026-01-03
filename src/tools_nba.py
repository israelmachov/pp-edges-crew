import pandas as pd
from typing import Dict, Optional

from nba_api.stats.endpoints import leaguegamelog, leaguedashteamstats, playergamelog
from nba_api.stats.static import teams as nba_teams, players as nba_players

from .utils import normalize_player_name, coerce_float

def fetch_team_defense_pace_last15(season: str, aliases: Optional[Dict[str, str]] = None) -> pd.DataFrame:
    """
    Team stats last 15 games: Defensive Rating + Pace.
    Returns: team, team_id, drtg_last15, pace_last15
    """
    # MeasureType="Advanced" includes DEF_RATING and PACE
    resp = leaguedashteamstats.LeagueDashTeamStats(
        season=season,
        season_type_all_star="Regular Season",
        measure_type_detailed_defense="Advanced",
        last_n_games=15,
    )
    df = resp.get_data_frames()[0].copy()

    # Columns may vary slightly; these are typical:
    # TEAM_NAME, TEAM_ID, DEF_RATING, PACE
    out = pd.DataFrame({
        "team": df["TEAM_NAME"],
        "team_id": df["TEAM_ID"],
        "drtg_last15": df["DEF_RATING"],
        "pace_last15": df["PACE"],
    })

    out["drtg_last15"] = out["drtg_last15"].apply(coerce_float)
    out["pace_last15"] = out["pace_last15"].apply(coerce_float)
    return out.dropna().reset_index(drop=True)

def fetch_player_minutes_stability_last10(
    player_names_norm: pd.Series,
    season: str,
    aliases: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """
    Given a list/series of *normalized* player names you care about,
    fetch last 10 game logs minutes and compute avg/std.

    Returns: player_norm, minutes_last10_avg, minutes_last10_std, last_game_minutes
    """
    # Build a mapping from normalized name -> NBA player_id (best-effort)
    all_players = nba_players.get_players()
    name_to_id = {}
    for p in all_players:
        full = p.get("full_name", "")
        pn = normalize_player_name(full, aliases=aliases)
        if pn and pn not in name_to_id:
            name_to_id[pn] = p.get("id")

    rows = []
    for pn in sorted(set([x for x in player_names_norm.tolist() if isinstance(x, str) and x.strip()])):
        pid = name_to_id.get(pn)
        if not pid:
            continue

        try:
            gl = playergamelog.PlayerGameLog(player_id=pid, season=season, season_type_all_star="Regular Season")
            gdf = gl.get_data_frames()[0].copy()
            if gdf.empty:
                continue

            gdf = gdf.head(10)
            # MIN is usually a string like "34"
            mins = pd.to_numeric(gdf["MIN"], errors="coerce").dropna()
            if mins.empty:
                continue

            rows.append({
                "player_norm": pn,
                "minutes_last10_avg": float(mins.mean()),
                "minutes_last10_std": float(mins.std(ddof=0)),
                "last_game_minutes": float(mins.iloc[0]),
            })
        except Exception:
            # Keep pipeline moving; missing logs happen
            continue

    return pd.DataFrame(rows)


import time
from typing import List

from nba_api.stats.endpoints import commonplayerinfo
from nba_api.stats.static import players as nba_players
from nba_api.stats.static import teams as nba_teams


def normalize_team_name(name: str) -> str:
    if not name:
        return ""
    s = " ".join(name.lower().strip().split())

    aliases = {
        "la clippers": "los angeles clippers",
        "los angeles clippers": "los angeles clippers",
        "la lakers": "los angeles lakers",
        "los angeles lakers": "los angeles lakers",
        "ny knicks": "new york knicks",
        "new york knicks": "new york knicks",
        "oklahoma city thunder": "oklahoma city thunder",
        "golden state warriors": "golden state warriors",
        "phoenix suns": "phoenix suns",
        "san antonio spurs": "san antonio spurs",
        "new orleans pelicans": "new orleans pelicans",
        # add more only if needed; start minimal
    }

    return aliases.get(s, s)


def fetch_player_team_map(
    player_names_norm: pd.Series,
    aliases: Optional[Dict[str, str]] = None,
    sleep_s: float = 0.2,
) -> pd.DataFrame:
    """
    Best-effort map of player_norm -> TEAM_NAME using NBA.com CommonPlayerInfo.
    Returns: player_norm, team_name

    Notes:
    - This makes API calls per unique player; keep the list short (we only do this after filtering).
    - `sleep_s` reduces rate-limit risk.
    """
    # Build name -> player_id map (normalized)
    all_players = nba_players.get_players()
    name_to_id: Dict[str, int] = {}
    for p in all_players:
        full = p.get("full_name", "")
        pn = normalize_player_name(full, aliases=aliases)
        if pn and pn not in name_to_id:
            name_to_id[pn] = p.get("id")

    uniq = sorted({x for x in player_names_norm.tolist() if isinstance(x, str) and x.strip()})

    rows = []
    for pn in uniq:
        pid = name_to_id.get(pn)
        if not pid:
            continue
        try:
            info = commonplayerinfo.CommonPlayerInfo(player_id=pid)
            df = info.get_data_frames()[0]
            if df is None or df.empty:
                continue
            team_name = df.loc[0, "TEAM_NAME"] if "TEAM_NAME" in df.columns else None
            if team_name:
                rows.append({"player_norm": pn, "team_name": str(team_name)})
        except Exception:
            continue
        time.sleep(sleep_s)

    return pd.DataFrame(rows)


def fetch_team_defense_pace_last15_with_ranks(season: str) -> pd.DataFrame:
    """
    Wraps your last-15 DRtg/PACE pull and adds ranks + bottom5/top10 flags.
    Returns: team, team_id, drtg_last15, pace_last15, drtg_rank_worst, pace_rank_fast, opp_bottom5_drtg, opp_top10_pace
    """
    base = fetch_team_defense_pace_last15(season=season)
    if base is None or base.empty:
        return pd.DataFrame()

    df = base.copy()
    # Worst defense = higher DRtg
    df["drtg_rank_worst"] = df["drtg_last15"].rank(ascending=False, method="min")
    # Fastest pace = higher PACE
    df["pace_rank_fast"] = df["pace_last15"].rank(ascending=False, method="min")

    df["bottom5_drtg"] = (df["drtg_rank_worst"] <= 5).astype(int)
    df["top10_pace"] = (df["pace_rank_fast"] <= 10).astype(int)

    df["team_norm"] = df["team"].apply(normalize_team_name)
    return df.reset_index(drop=True)
