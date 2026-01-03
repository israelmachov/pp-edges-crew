# crew.py
import os
import pandas as pd
from crewai import Agent, Task, Crew, Process
from dotenv import load_dotenv

load_dotenv()

ODDS_API_KEY = os.getenv("ODDS_API_KEY")

# ---------- Tools (plain functions used by agents) ----------
def fetch_odds_api_player_props() -> pd.DataFrame:
    """
    Return a dataframe with columns:
    player, market(PTS), book(dk/fd), line, over_odds, under_odds, game_id, commence_time
    """
    # TODO: call Odds API player props endpoint
    # normalize schema
    return pd.DataFrame()

def fetch_prizepicks_lines() -> pd.DataFrame:
    """
    Must return:
    player, market(PTS), pp_line
    """
    # TODO: your PP source (manual feed, scraper, or internal list)
    return pd.DataFrame()

def fetch_nba_team_defense_pace() -> pd.DataFrame:
    """
    Return:
    team, drtg_last15, pace_last15
    """
    # TODO: use nba_api (NBA.com stats)
    return pd.DataFrame()

def fetch_nba_player_minutes_recent() -> pd.DataFrame:
    """
    Return:
    player, minutes_last10_avg, minutes_last10_std, last_game_minutes
    """
    # TODO: use nba_api game logs
    return pd.DataFrame()

def build_edges_board() -> pd.DataFrame:
    books = fetch_odds_api_player_props()
    pp = fetch_prizepicks_lines()
    teams = fetch_nba_team_defense_pace()
    mins = fetch_nba_player_minutes_recent()

    # --- Fair line from DK/FD ---
    # Pivot book lines
    lines = (books.groupby(["player", "market", "book"])["line"]
                  .median()
                  .reset_index())

    pivot = lines.pivot_table(index=["player","market"], columns="book", values="line").reset_index()
    pivot["fair_line"] = pivot[["draftkings","fanduel"]].median(axis=1, skipna=True)

    # --- Join PP ---
    df = pivot.merge(pp, on=["player","market"], how="inner")
    df["pp_edge"] = df["fair_line"] - df["pp_line"]

    # --- Join minutes ---
    df = df.merge(mins, on="player", how="left")

    # --- Basic scoring ---
    def edge_points(e):
        if e >= 2.0: return 3
        if e >= 1.5: return 2
        if e >= 1.0: return 1
        return 0

    df["edge_score"] = df["pp_edge"].apply(edge_points)
    df["minutes_risk"] = (df["minutes_last10_std"].fillna(0) > 4).astype(int)  # tweak threshold
    df["final_score"] = df["edge_score"] - 2*df["minutes_risk"]

    return df.sort_values(["final_score","pp_edge"], ascending=[False, False])

# ---------- CrewAI Agents ----------
lines_agent = Agent(
    role="Lines Agent",
    goal="Collect and normalize DK/FD props and PrizePicks lines for points.",
    backstory="You are meticulous with naming, markets, and joins.",
    allow_delegation=False,
)

stats_agent = Agent(
    role="NBA Stats Agent",
    goal="Collect team defense/pace and player minutes stability from NBA.com stats.",
    backstory="You turn nba_api outputs into clean features.",
    allow_delegation=False,
)

analyst = Agent(
    role="Matchup & Edge Analyst",
    goal="Compute fair lines, edges, apply filters, and rank the best PrizePicks plays.",
    backstory="You combine market signal with matchup validation.",
    allow_delegation=False,
)

publisher = Agent(
    role="Publisher",
    goal="Export a clean edges board and a top-10 summary for quick decision-making.",
    backstory="You produce crisp outputs that are ready to post/use.",
    allow_delegation=False,
)

# ---------- Tasks ----------
t1 = Task(
    description="Pull player points props from Odds API (DK/FD) and PrizePicks lines; normalize player names.",
    expected_output="Normalized datasets ready to join on player+market.",
    agent=lines_agent,
)

t2 = Task(
    description="Pull NBA.com stats: team defensive rating (last 15) and pace (last 15); player minutes last 10 avg/std.",
    expected_output="Team defense/pace table + player minutes stability table.",
    agent=stats_agent,
)

t3 = Task(
    description="Build the edges board: compute fair line from DK/FD, compute pp_edge, add minutes risk, rank plays.",
    expected_output="Ranked dataframe with fair_line, pp_line, pp_edge, minutes risk, final_score.",
    agent=analyst,
)

t4 = Task(
    description="Export results to CSV and produce a top-10 summary list with edges and flags.",
    expected_output="CSV file + top-10 summary text.",
    agent=publisher,
)

crew = Crew(
    agents=[lines_agent, stats_agent, analyst, publisher],
    tasks=[t1, t2, t3, t4],
    process=Process.sequential,
)

if __name__ == "__main__":
    # You can either let agents narrate tasks OR just run the core pipeline directly:
    df = build_edges_board()
    df.to_csv("pp_edges_board.csv", index=False)
    print(df.head(10)[["player","market","pp_line","fair_line","pp_edge","final_score"]])
